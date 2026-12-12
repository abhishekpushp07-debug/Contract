"""Scoped append-only ledger and transactional, local watch intents."""
from contextlib import contextmanager
from datetime import timedelta
import json
import os
from pathlib import Path
import sqlite3
import stat

from amendment.extract import day
from identity.model import encode
from network.rules import identifier
from policy.model import require
from validators.metadata import utc, stamp
from .model import digest, prepare, project, stream, watch_id


SCHEMA = """
CREATE TABLE history (
  scope TEXT NOT NULL, number INTEGER NOT NULL, request TEXT NOT NULL,
  event TEXT NOT NULL, observation TEXT NOT NULL, projection TEXT NOT NULL,
  PRIMARY KEY(scope, number), UNIQUE(scope, request), UNIQUE(scope, event)
);
CREATE TABLE outbox (
  scope TEXT NOT NULL, event TEXT NOT NULL, watcher TEXT NOT NULL, channel TEXT NOT NULL,
  state TEXT NOT NULL, changed_at TEXT NOT NULL, worker TEXT, expires TEXT,
  fence INTEGER NOT NULL DEFAULT 0, attempt TEXT,
  PRIMARY KEY(scope, event, watcher, channel),
  FOREIGN KEY(scope, event) REFERENCES history(scope, event)
);
"""
APP_ID = 0x52563031
BY_WATCH = " WHERE scope=? AND event=? AND watcher=? AND channel=?"


def _private_path(database):
    path = Path(database).absolute()
    for folder in path.parents:
        require(not folder.is_symlink(), "Untrusted database directory")
    fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    try:
        info = os.fstat(fd)
        require(stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid()
                and info.st_nlink == 1 and not info.st_mode & 0o077, "Use a private database")
    finally:
        os.close(fd)
    return str(path)


class Ledger:
    """One connection per caller. Enter as a context manager to close on exit."""

    def __init__(self, database=None):
        path = _private_path(database) if database is not None else ":memory:"
        self.db = sqlite3.connect(path, isolation_level=None, timeout=10)
        self.db.row_factory = sqlite3.Row
        try:
            self.db.execute("PRAGMA foreign_keys=ON")
            self.db.execute("PRAGMA trusted_schema=OFF")
            self.db.execute("PRAGMA synchronous=FULL")
            with self._transaction():
                version = self.db.execute("PRAGMA application_id").fetchone()[0]
                if not version:
                    require(not self.db.execute("SELECT 1 FROM sqlite_master").fetchone(),
                            "Unrecognized database")
                    for statement in SCHEMA.strip().split(";"):
                        if statement.strip():
                            self.db.execute(statement)
                    self.db.execute(f"PRAGMA application_id={APP_ID}")
                else:
                    require(version == APP_ID, "Unrecognized database")
        except BaseException:
            self.db.close()
            raise

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.db.close()

    @contextmanager
    def _transaction(self, *, write=True):
        self.db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        try:
            yield
            self.db.commit()
        except BaseException:
            self.db.rollback()
            raise

    def _rebuild(self, scope):
        current = None
        events = []
        for row in self.db.execute("SELECT * FROM history WHERE scope=? ORDER BY number",
                                   (stream(scope),)):
            stored = json.loads(row["projection"])
            require(stored.get("predecessor") == (current["event_id"] if current else None)
                    and stored.get("prior") == len(events), "Broken revision predecessor")
            current = project(json.loads(row["observation"]), current)
            require(current["scope"] == scope and current["event_id"] == row["event"]
                    and current["id"] == row["request"] and current["revision"] == row["number"]
                    and encode(current) == row["projection"], "Damaged revision")
            events.append(current)
        return events

    def timeline(self, scope):
        """Rebuild from observations, checking the complete recorded history."""
        with self._transaction(write=False):
            return self._rebuild(scope)

    def as_of(self, scope, effective_on, known_at):
        day(effective_on)
        utc(known_at)
        candidates = [e for e in self.timeline(scope) if e["effective_on"] <= effective_on
                      and e["known_at"] <= known_at]
        return dict(effective_on=effective_on, known_at=known_at,
                    revision=candidates[-1] if candidates else None)

    def _check_intents(self, scope, events):
        expected = {(ev["event_id"], m["watcher"], m["channel"])
                    for ev in events for m in ev["eligible"]}
        actual = self.db.execute("SELECT event,watcher,channel FROM outbox WHERE scope=?",
                                 (stream(scope),))
        require(expected == set(map(tuple, actual)), "Incomplete outbox")
        return len(expected)

    def publish(self, request):
        item = prepare(request)
        scope = item["scope"]
        sid = stream(scope)
        with self._transaction():
            events = self._rebuild(scope)
            self._check_intents(scope, events)
            for event in events:
                if event["id"] == item["id"]:
                    require(event["request_sha256"] == item["request_sha256"], "Conflicting replay")
                    return event
            if item["kind"] == "official_correction":
                receipt = next(iter(item["citations"].values()))["receipt"]
                for previous in events:
                    source = next(iter(previous["citations"].values()))["receipt"]
                    require(previous["source_event"] != item["source_event"] and
                            source["sha256"] != receipt["sha256"] and
                            (source["url"], source["observed_at"]) != (receipt["url"], receipt["observed_at"]),
                            "Conflicting issuer replacement")
            event = project(item, events[-1] if events else None)
            self.db.execute("INSERT INTO history VALUES (?,?,?,?,?,?)",
                            (sid, event["revision"], item["id"], event["event_id"],
                             encode(item), encode(event)))
            self.db.executemany(
                "INSERT INTO outbox(scope,event,watcher,channel,state,changed_at) "
                "VALUES (?,?,?,?,'pending',?)",
                [(sid, event["event_id"], m["watcher"], m["channel"], item["known_at"])
                 for m in event["eligible"]])
            self._check_intents(scope, [*events, event])
            return event

    def _target(self, scope, event, watcher, channel, at):
        utc(at)
        identifier(event)
        address = stream(scope), event, *watch_id(watcher, channel)
        row = self.db.execute("SELECT * FROM outbox" + BY_WATCH, address).fetchone()
        require(row and row["changed_at"] <= at, "Unknown watch or reversed clock")
        return address, row

    def claim(self, scope, event, watcher, channel, *, worker, at, seconds=60):
        identifier(worker)
        require(type(seconds) is int and 1 <= seconds <= 3600, "Invalid lease duration")
        with self._transaction():
            address, row = self._target(scope, event, watcher, channel, at)
            if row["state"] != "pending" and not (
                    row["state"] == "leased" and at >= row["expires"]):
                return None
            expires = stamp(utc(at) + timedelta(seconds=seconds))
            fence = row["fence"] + 1
            self.db.execute("UPDATE outbox SET state='leased', changed_at=?, worker=?, expires=?, fence=?"
                            + BY_WATCH, (at, worker, expires, fence, *address))
            return dict(worker=worker, fence=fence, expires=expires)

    def record(self, scope, event, watcher, channel, *, worker, fence, at, outcome):
        """Record caller-reviewed receipts only. Ambiguous attempts stay quarantined."""
        identifier(worker)
        require(outcome in ("confirmed", "ambiguous"), "Unsupported receipt")
        with self._transaction():
            address, row = self._target(scope, event, watcher, channel, at)
            require(row["state"] == "leased" and row["worker"] == worker
                    and type(fence) is int and row["fence"] == fence and at < row["expires"],
                    "Lease not current")
            attempt = dict(worker=worker, fence=fence, at=at, outcome=outcome)
            self.db.execute("UPDATE outbox SET state=?, changed_at=?, attempt=?, worker=NULL, expires=NULL"
                            + BY_WATCH, (outcome, at, encode(attempt), *address))
            return attempt

    def cancel(self, scope, event, watcher, channel, *, at):
        """Suppress one effective watch for this event, including an outstanding lease."""
        with self._transaction():
            address, row = self._target(scope, event, watcher, channel, at)
            require(row["state"] in ("pending", "leased", "suppressed"), "Already attempted")
            self.db.execute("UPDATE outbox SET state='suppressed', changed_at=?, worker=NULL, expires=NULL"
                            + BY_WATCH, (at, *address))

    def audit(self, scope):
        with self._transaction(write=False):
            events = self._rebuild(scope)
            deliveries = []
            for row in self.db.execute(
                    "SELECT event,watcher,channel,state,changed_at,worker,expires,fence,attempt "
                    "FROM outbox WHERE scope=? ORDER BY event,watcher,channel", (stream(scope),)):
                entry = dict(row)
                if entry["attempt"]:
                    entry["attempt"] = json.loads(entry["attempt"])
                deliveries.append(entry)
            eligible = self._check_intents(scope, events)
            unresolved = [d for d in deliveries if d["state"] not in ("confirmed", "suppressed")]
            material = [dict(event=e["event_id"], changes=e["material"]) for e in events if e["material"]]
            return dict(scope=scope, revisions=len(events), material_sha256=digest(material),
                        deliveries=deliveries, unresolved=unresolved, eligible=eligible,
                        notifications_sent=0, publication_allowed=False, download_allowed=False)


def publish(request, *, database=None):
    with Ledger(database) as ledger:
        event = ledger.publish(request)
        return dict(event=event, audit=ledger.audit(event["scope"]))
