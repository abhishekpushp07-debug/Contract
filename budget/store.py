"""Local persistent accounting shared by independent worker processes."""
from contextlib import closing, contextmanager
from datetime import UTC, datetime
import json
import os
from pathlib import Path
import secrets
import sqlite3
import stat

from policy.model import require
from . import overrides
from .model import DAY, MINUTE, SECOND, bind, code, digest, encode, number, validate

_APPLICATION = 0x42554431
_SCHEMA = (
    overrides.TABLE,
    "CREATE INDEX versions ON changes(host,version)",
    "CREATE UNIQUE INDEX predecessor ON changes(previous)",
    "CREATE TABLE settings (plan TEXT, fingerprint TEXT, last_us INTEGER, suppressed INTEGER DEFAULT 0)",
    """CREATE TABLE requests (
        id TEXT PRIMARY KEY NOT NULL, job TEXT NOT NULL, source TEXT NOT NULL,
        scope TEXT NOT NULL, host TEXT NOT NULL, kind TEXT NOT NULL,
        state TEXT NOT NULL CHECK(state IN ('pending','held','active','finished')),
        worker TEXT NOT NULL, token_hash TEXT UNIQUE, started INTEGER, deadline INTEGER,
        path TEXT NOT NULL, previous TEXT UNIQUE REFERENCES requests(id), outcome TEXT,
        due INTEGER NOT NULL, reason TEXT, max_bytes INTEGER, actual INTEGER, ended INTEGER
    )""",
    "CREATE INDEX waits ON requests(kind,due) WHERE state='pending'",
    "CREATE INDEX expiry ON requests(deadline) WHERE state='held'",
    "CREATE INDEX by_host ON requests(host,state,started)",
    "CREATE INDEX bytes_used ON requests(host,state,ended)",
    "CREATE INDEX by_source ON requests(source,state,started)",
    "CREATE INDEX by_scope ON requests(scope,state,started)",
    "CREATE TABLE cooling (host TEXT PRIMARY KEY, until_us INTEGER NOT NULL)",
    "CREATE TABLE events (sequence INTEGER PRIMARY KEY, entry TEXT NOT NULL)",
)


def _private(path, create):
    path = Path(path).absolute()
    if create:
        path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    parent = path.parent.stat()
    require(parent.st_uid == os.getuid() and not parent.st_mode & 0o022, "Use a trusted directory")
    if create:
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            pass
        else:
            os.close(fd)
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_uid == os.getuid()
            and not info.st_mode & 0o077, "Use a private regular database")
    return info.st_dev, info.st_ino


def _now():
    return datetime.now(UTC)


def _timestamp(dt):
    require(isinstance(dt, datetime) and dt.utcoffset() is not None, "Use an aware clock")
    us = (dt.astimezone(UTC) - datetime(1970, 1, 1, tzinfo=UTC)) // datetime.resolution
    require(us >= 0, "Invalid clock")
    return us


def _event(db, now, op, **details):
    entry = dict(at_us=now, op=op, **details)
    seq = db.execute("INSERT INTO events(entry) VALUES (?)", (encode(entry),)).lastrowid
    return dict(sequence=seq, **entry)


def _expire(db, now):
    for row in db.execute("""SELECT id,worker FROM requests WHERE state='held'
                              AND deadline<=? ORDER BY deadline,id""", (now,)):
        _event(db, now, "expire", id=row["id"], worker=row["worker"])
    db.execute("""UPDATE requests SET state='pending', reason='expired', token_hash=NULL,
                  started=NULL, deadline=NULL WHERE state='held' AND deadline<=?""", (now,))


def _owned(db, state, worker, token):
    row = db.execute("""SELECT * FROM requests WHERE state=? AND worker=? AND token_hash=?""",
                     (state, code(worker), digest(code(token)))).fetchone()
    require(row is not None, "No matching live grant")
    return row


def _check(db, plan, now, job, scope):
    host = scope["host"]
    limits = plan["hosts"][host]
    kind = job["kind"]
    source = plan["sources"][job["source_id"]]
    tenant = source["tenants"][job["tenant"]]
    usage = db.execute("""SELECT count(*) AS total,
                count(*) FILTER(WHERE kind=?) AS in_class,
                count(*) FILTER(WHERE kind!='amendment') AS ordinary,
                count(*) FILTER(WHERE state='held' OR started>?) AS burst
            FROM requests WHERE host=? AND state IN ('held','active','finished') AND started>?""",
                       (kind, now - SECOND, host, now - MINUTE)).fetchone()
    ceiling = overrides.latest(db, host)["per_minute"]
    left = max(0, ceiling - usage["total"])
    if db.execute("SELECT 1 FROM cooling WHERE host=? AND until_us>?", (host, now)).fetchone():
        return "retry_after", left
    block = limits.get("maintenance")
    if block and (now // MINUTE - block["utc_minute"]) % 1440 < block["duration_minutes"]:
        return "maintenance", left
    active, reserved = db.execute("""SELECT count(*),coalesce(sum(max_bytes),0)
        FROM requests WHERE state IN ('held','active') AND host=?""", (host,)).fetchone()
    if active >= limits["concurrent"]:
        return "concurrent", left
    if not left:
        return "host_minute", left
    if "per_day" in limits:
        daily = db.execute("""SELECT count(*) FROM requests WHERE host=? AND
            (state='held' OR (state IN ('active','finished') AND started>=?))""",
                           (host, now - now % DAY)).fetchone()[0]
        if daily >= limits["per_day"]:
            return "host_day", left
    for column, key, limit in (("source", job["source_id"], source), ("scope", scope["source_key"], tenant)):
        count = db.execute(f"""SELECT count(*) FROM requests
            WHERE {column}=? AND state IN ('held','active','finished') AND started>?""", (key, now - MINUTE)).fetchone()[0]
        if count >= limit["per_minute"]:
            return ("source_minute" if column == "source" else "tenant_minute"), left
    if "bytes_per_day" in limits:
        spent = db.execute("""SELECT coalesce(sum(actual),0) FROM requests WHERE
            host=? AND state='finished' AND ended>=?""", (host, now - now % DAY)).fetchone()[0]
        if spent + reserved + job["max_bytes"] > limits["bytes_per_day"]:
            return "bytes_day", left
    if "classes" in limits and usage["in_class"] >= limits["classes"][kind]:
        return "class_minute", left
    if kind != "amendment" and usage["ordinary"] >= ceiling - limits.get("amendment_reserve", 0):
        return "amendment_reserve", left
    if "burst" in limits and usage["burst"] >= limits["burst"]:
        return "burst", left
    path = scope["path"].lower()
    for prefix, limit in limits.get("paths", {}).items():
        if path == prefix or path.startswith(prefix + "/"):
            count = db.execute("""SELECT count(*) FROM requests
                WHERE host=? AND state IN ('held','active','finished') AND started>?
                AND (path=? OR instr(path, ? || '/')=1)""", (host, now - MINUTE, prefix, prefix)).fetchone()[0]
            if count >= limit:
                return "path_minute", left
    return None, left - 1


class Budget:
    """One immutable plan per file. Pass plan only when initializing."""

    def __init__(self, path, *, plan=None, clock=_now, stage_grant=None):
        if plan is not None:
            plan = json.loads(encode(plan))
            validate(plan)
        self.path = Path(path).absolute()
        self._clock = clock
        self._stage_grant = stage_grant
        self._identity = _private(self.path, plan is not None)
        if plan is not None:
            with self._write(plan):
                pass

    @contextmanager
    def _write(self, initialize=None):
        require(_private(self.path, False) == self._identity, "Database replaced")
        uri = self.path.as_uri() + "?mode=rw"
        with closing(sqlite3.connect(uri, uri=True, isolation_level=None, timeout=15)) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("PRAGMA synchronous=FULL")
            db.execute("BEGIN IMMEDIATE")
            # Only the lock holder samples the clock and reads the allowances.
            now = _timestamp(self._clock())
            app = db.execute("PRAGMA application_id").fetchone()[0]
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if initialize is not None:
                require(not app and not version and not db.execute("SELECT 1 FROM sqlite_master").fetchone(),
                        "Refusing to replace a plan")
                db.execute(f"PRAGMA application_id={_APPLICATION}")
                db.execute("PRAGMA user_version=1")
                for sql in _SCHEMA:
                    db.execute(sql)
                db.execute("INSERT INTO settings(plan,fingerprint,last_us) VALUES (?,?,?)",
                           (encode(initialize), digest(initialize), now))
                overrides.install(db, initialize, now)
                _event(db, now, "init", plan_sha256=digest(initialize))
            else:
                require(app == _APPLICATION and version == 1, "Invalid budget database")
            row, = db.execute("SELECT * FROM settings")
            plan = json.loads(row["plan"])
            require(digest(plan) == row["fingerprint"] and now >= row["last_us"],
                    "Budget or clock changed")
            db.execute("UPDATE settings SET last_us=?", (now,))
            _expire(db, now)
            for change in overrides.expire(db, now):
                _event(db, now, "restore", change=change)
            yield db, plan, now
            db.commit()

    def summary(self):
        with self._write() as (db, plan, now):
            waits = db.execute("""SELECT kind,count(*),min(due) FROM requests WHERE state='pending'
                                  GROUP BY kind ORDER BY kind""")
            pending = {kind: dict(count=count, oldest_us=now - since) for kind, count, since in waits}
            suppressed = db.execute("SELECT suppressed FROM settings").fetchone()[0]
            return dict(at_us=now, pending=pending, suppressed=suppressed)

    def ledger(self, after=0):
        number(after, 2**63 - 1, minimum=0)
        with self._write() as (db, plan, now):
            rows = db.execute("SELECT * FROM events WHERE sequence>? ORDER BY sequence LIMIT 100", (after,))
            return [dict(sequence=seq, **json.loads(entry)) for seq, entry in rows]

    def override(self, host, per_minute, seconds, actor, reason):
        with self._write() as (db, plan, now):
            require(isinstance(host, str) and host in plan["hosts"], "Unknown host")
            change = overrides.reduce_limit(db, host, now, per_minute, actor, reason, seconds)
            return _event(db, now, "override", change=change)

    def rollback(self, host, version, actor, reason):
        with self._write() as (db, plan, now):
            require(isinstance(host, str) and host in plan["hosts"], "Unknown host")
            change = overrides.rollback(db, host, now, version, actor, reason)
            return _event(db, now, "restore", change=change)

    def history(self, host, after=0):
        with self._write() as (db, plan, now):
            require(isinstance(host, str) and host in plan["hosts"], "Unknown host")
            return overrides.history(db, host, after)

    def recover(self, worker, token):
        """Check a staged credential without creating or reissuing a grant."""
        with self._write() as (db, plan, now):
            row = db.execute("""SELECT id,state,host,deadline FROM requests
                              WHERE worker=? AND token_hash=? AND state IN ('active','held')""",
                             (code(worker), digest(code(token)))).fetchone()
            require(row is not None, "No matching live grant")
            return dict(id=row["id"], worker=worker, host=row["host"], state=row["state"],
                        deadline_us=row["deadline"], dispatch=False)

    def _stage(self, receipt):
        # A durable private copy must exist *before* committing a CLI grant.
        # A failed write rolls the entire debit back, including hold conversion.
        if self._stage_grant is not None and "token" in receipt:
            self._stage_grant(receipt)
        return receipt

    def admit(self, worker, job):
        return self._request(worker, job, None)

    def reserve(self, worker, job, seconds=10):
        # Holds are strictly shorter than a minute so each one occupies the
        # rolling request window right up to consumption or expiry.
        return self._request(worker, job, number(seconds, 30))

    def _request(self, worker, job, seconds):
        code(worker)
        job = json.loads(encode(job))
        with self._write() as (db, plan, now):
            scope = bind(plan, job)
            key = job["id"]
            prior = db.execute("SELECT * FROM requests WHERE id=?", (key,)).fetchone()
            if prior is None:
                due = job.get("due_us", now)
                require(due <= now, "Request is not due")
                if "previous" in job:
                    _check_parent(db, scope, job)
                db.execute("""INSERT INTO requests
                    (id,job,source,scope,host,kind,state,worker,max_bytes,path,previous,due)
                    VALUES (?,?,?,?,?,?,'pending',?,?,?,?,?)""", (key, encode(job), job["source_id"],
                    scope["source_key"], scope["host"], job["kind"], worker, job.get("max_bytes"),
                    scope["path"].lower(), job.get("previous"), due))
            else:
                require(prior["job"] == encode(job) and prior["state"] == "pending",
                        "Conflicting or spent attempt")
            receipt = _allocate(db, plan, now, job, scope, worker, "reserve" if seconds else "admit", seconds)
            return self._stage(receipt)

    def start(self, worker, token):
        with self._write() as (db, plan, now):
            row = _owned(db, "held", worker, token)
            job = json.loads(row["job"])
            # Exclude only this hold, then re-check at dispatch time. A new
            # restriction may block a transfer between reserve and start.
            db.execute("""UPDATE requests SET state='pending', token_hash=NULL,
                          started=NULL, deadline=NULL WHERE id=?""", (row["id"],))
            receipt = _allocate(db, plan, now, job, bind(plan, job), worker, "start")
            return self._stage(receipt)

    def finish(self, worker, token, actual_bytes, outcome="ok", retry_after=None):
        number(actual_bytes, 10**12, minimum=0)
        require(outcome in ("ok", "redirect", "transient", "failed"), "Invalid outcome")
        if retry_after is not None:
            number(retry_after, 31_536_000)
        with self._write() as (db, plan, now):
            row = _owned(db, "active", worker, token)
            until = None
            if retry_after is not None:
                db.execute("""INSERT INTO cooling VALUES (?,?) ON CONFLICT(host) DO UPDATE
                              SET until_us=max(until_us,excluded.until_us)""",
                           (row["host"], now + retry_after * SECOND))
                until = db.execute("SELECT until_us FROM cooling WHERE host=?", (row["host"],)).fetchone()[0]
            db.execute("""UPDATE requests SET state='finished', ended=?, actual=?, token_hash=NULL,
                          outcome=? WHERE id=?""", (now, actual_bytes, outcome, row["id"]))
            return _event(db, now, "finish", id=row["id"], worker=worker, host=row["host"],
                          outcome=outcome, cooling_until_us=until, actual_bytes=actual_bytes, state="finished",
                          exceeded=row["max_bytes"] is not None and actual_bytes > row["max_bytes"])


def _check_parent(db, scope, job):
    row = db.execute("SELECT * FROM requests WHERE id=?", (job["previous"],)).fetchone()
    require(row and row["state"] == "finished" and row["scope"] == scope["source_key"]
            and row["kind"] == job["kind"], "Invalid request chain")
    if job["via"] == "redirect":
        require(row["outcome"] == "redirect", "No redirect to follow")
    else:
        require(row["outcome"] == "transient" and json.loads(row["job"])["url"] == job["url"],
                "No retryable attempt")


def _allocate(db, plan, now, job, scope, worker, op, seconds=None):
    reason, remaining = _check(db, plan, now, job, scope)
    token = deadline = None
    state = "pending"
    if reason:
        db.execute("UPDATE settings SET suppressed=suppressed+1")
        db.execute("UPDATE requests SET reason=?,worker=? WHERE id=?", (reason, worker, job["id"]))
    else:
        token = secrets.token_hex(32)
        state = "active" if seconds is None else "held"
        if seconds:
            deadline = now + seconds * SECOND
        db.execute("""UPDATE requests SET state=?,worker=?,token_hash=?,started=?,reason=NULL,
                      deadline=? WHERE id=?""", (state, worker, digest(token), now, deadline, job["id"]))
    entry = _event(db, now, op, worker=worker, job=job, **scope, state=state,
                   reason=reason, remaining=remaining, deadline_us=deadline)
    return dict(entry, token=token) if token else entry
