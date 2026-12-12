"""Durable, source-scoped holds between a Frontier job and the outbound client."""
import asyncio
from contextlib import closing, contextmanager
import json
import os
from pathlib import Path
import sqlite3
import stat

from policy.model import require
from .boundary import resolve
from .client import _retrieve
from .policy import Blocked, parse, select
from .rules import identifier, quarantine, review


def _bindings(policy, routes):
    selected = []
    for url in routes:
        target = parse(url, policy["limits"]["url_bytes"])
        if target.port != 443 or target.query:
            raise Blocked("permission")
        selected.append(select(policy["grants"], target)["id"])
    return selected


def _current(db):
    row = db.execute("SELECT policy FROM revisions ORDER BY rowid DESC LIMIT 1").fetchone()
    return review(json.loads(row[0]))


def _job(db, key):
    identifier(key)
    row = db.execute("SELECT * FROM outbound WHERE id=?", (key,)).fetchone()
    require(row is not None, "Unknown outbound job")
    return row


class DispatchQueue:
    """One private SQLite file per source. No automatic release after withdrawal."""

    def __init__(self, path, *, initial=None):
        self.path = Path(path).absolute()
        if initial is not None:
            policy = review(initial)
            self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            os.close(os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
            with self._transaction() as db:
                db.execute("CREATE TABLE revisions (revision TEXT PRIMARY KEY, policy TEXT NOT NULL)")
                db.execute("INSERT INTO revisions VALUES (?,?)", (policy["revision"], json.dumps(policy)))
                db.execute("""CREATE TABLE outbound (
                    id TEXT PRIMARY KEY, routes TEXT NOT NULL, bindings TEXT NOT NULL,
                    state TEXT NOT NULL CHECK(state IN ('pending','held','running','completed')),
                    attempt INTEGER NOT NULL DEFAULT 0)""")
        with self._transaction() as db:
            _current(db)

    @contextmanager
    def _transaction(self):
        directory = self.path.parent.stat()
        require(directory.st_uid == os.getuid() and not directory.st_mode & 0o022,
                "Use a trusted private directory")
        info = self.path.lstat()
        require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and not info.st_mode & 0o077
                and info.st_uid == os.getuid(), "Use a private queue file")
        with closing(sqlite3.connect(self.path.as_uri() + "?mode=rw", uri=True)) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA synchronous=FULL")
            db.execute("BEGIN IMMEDIATE")
            yield db
            db.commit()

    def stage(self, job, redirects=()):
        """Stage a public Frontier job plus the exact static redirect dependencies."""
        key = job["key"]
        identifier(key)
        routes = [job["entry"], *redirects]
        with self._transaction() as db:
            policy = _current(db)
            require(job["source_key"] == policy["source"], "Wrong source")
            try:
                bindings = _bindings(policy, routes)
            except Blocked:
                raise ValueError("Missing static route grant") from None
            db.execute("""INSERT INTO outbound(id,routes,bindings,state) VALUES (?,?,?,'pending')
                          ON CONFLICT(id) DO NOTHING""", (key, json.dumps(routes), json.dumps(bindings)))
            record = _job(db, key)
            require(json.loads(record["routes"]) == routes, "Conflicting routes")
            return record["state"]

    def snapshot(self):
        with self._transaction() as db:
            return dict(revision=_current(db)["revision"],
                        jobs=dict(db.execute("SELECT id,state FROM outbound ORDER BY rowid")))

    def replace(self, revision, policy):
        """Compare-and-swap policy, hold withdrawn dependencies and fence running attempts."""
        policy = review(policy)
        with self._transaction() as db:
            previous = _current(db)
            require(previous["revision"] == revision, "Stale policy change")
            records = db.execute("""SELECT * FROM outbound
                WHERE state IN ('pending','running') ORDER BY rowid""").fetchall()
            queued = [dict(id=row["id"], grants=json.loads(row["bindings"])) for row in records]
            change = quarantine(previous, policy, queued)
            held = set(change["quarantine"])
            for row in records:
                try:
                    if _bindings(policy, json.loads(row["routes"])) != json.loads(row["bindings"]):
                        held.add(row["id"])
                except Blocked:
                    held.add(row["id"])
            db.execute("INSERT INTO revisions VALUES (?,?)", (policy["revision"], json.dumps(policy)))
            db.executemany("UPDATE outbound SET state='held' WHERE id=?", [(key,) for key in held])
            change["quarantine"] = sorted(held)
            return change

    def release(self, key, revision):
        """Explicit reapproval after a hold or interrupted attempt."""
        with self._transaction() as db:
            policy = _current(db)
            record = _job(db, key)
            require(policy["revision"] == revision and record["state"] in {"held", "running"},
                    "Expected a current review of held or interrupted work")
            try:
                bindings = _bindings(policy, json.loads(record["routes"]))
            except Blocked:
                raise ValueError("Missing static route grant") from None
            require(bindings == json.loads(record["bindings"]), "Original grant identities required")
            db.execute("UPDATE outbound SET state='pending' WHERE id=?", (key,))

    async def dispatch(self, key, panel, *, credential=None, resolver=resolve, connect=asyncio.open_connection):
        """Start once. A failed or interrupted dispatch requires manual review."""
        with self._transaction() as db:
            policy = _current(db)
            record = _job(db, key)
            require(record["state"] == "pending", "Job unavailable")
            routes = json.loads(record["routes"])
            targets = {parse(url, policy["limits"]["url_bytes"]) for url in routes}
            attempt = record["attempt"] + 1
            db.execute("UPDATE outbound SET state='running', attempt=? WHERE id=?", (attempt, key))

        @contextmanager
        def guard(target):
            with self._transaction() as db:
                row = _job(db, key)
                active = _current(db)
                # A withdrawal invalidates affected attempts during replace().
                # Other jobs may continue under identical limits and agent.
                if (row["state"] != "running" or row["attempt"] != attempt
                        or active["limits"] != policy["limits"] or active["agent"] != policy["agent"]):
                    raise Blocked("stale_dispatch")
                if target not in targets:
                    raise Blocked("unstaged_route")
                yield

        complete = False
        try:
            audit, body = await _retrieve(routes[0], policy, panel, credential, resolver, connect, guard)
            complete = audit["complete"]
        finally:
            with self._transaction() as db:
                closed = db.execute("""UPDATE outbound SET state=?
                    WHERE id=? AND state='running' AND attempt=?""",
                    ("completed" if complete else "held", key, attempt)).rowcount
        if not closed:
            audit.update(reason="stale_dispatch", complete=False)
            audit.pop("size", None)
            audit.pop("sha256", None)
            body = None
        return audit, body
