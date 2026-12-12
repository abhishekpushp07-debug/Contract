"""One local SQLite database. Each operation gets an independent writer transaction."""
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from hashlib import sha256
import json
import os
from pathlib import Path
import secrets
import sqlite3
import stat

from policy.model import require
from .model import PRIORITY, JobClass, identifier, micros, parse_time, prepare, stamp, validate_result


_TABLES = (
    """CREATE TABLE jobs (
        key TEXT PRIMARY KEY NOT NULL,
        definition TEXT NOT NULL,
        pool TEXT NOT NULL,
        created INTEGER NOT NULL,
        priority INTEGER NOT NULL,
        earliest INTEGER NOT NULL,
        expires INTEGER NOT NULL CHECK (expires > earliest),
        state TEXT NOT NULL CHECK (state IN ('pending', 'leased', 'expired', 'completed', 'terminal')),
        result TEXT,
        reason TEXT,
        CHECK ((state='terminal' AND reason IS 'unavailable' AND result IS NULL)
               OR (state!='terminal' AND reason IS NULL))
    )""",
    """CREATE TABLE attempts (
        key TEXT NOT NULL REFERENCES jobs(key),
        attempt INTEGER NOT NULL,
        previous INTEGER,
        worker TEXT NOT NULL,
        token_hash TEXT NOT NULL UNIQUE,
        started INTEGER NOT NULL,
        deadline INTEGER NOT NULL CHECK(deadline > started),
        renewals TEXT NOT NULL DEFAULT '[]',
        outcome TEXT NOT NULL CHECK(outcome IN ('leased', 'lost', 'expired', 'completed', 'failed', 'terminal')),
        ended INTEGER,
        reason TEXT,
        CHECK (outcome!='terminal' OR (reason IS 'unavailable' AND ended IS NOT NULL)),
        PRIMARY KEY(key, attempt),
        FOREIGN KEY(key, previous) REFERENCES attempts(key, attempt)
    )""",
)
_INDEXES = (
    "CREATE INDEX ready ON jobs(pool, state, earliest)",
    "CREATE INDEX reserved ON jobs(key) WHERE state='leased'",
    "CREATE INDEX expiry ON jobs(expires) WHERE state IN ('pending', 'leased')",
    "CREATE UNIQUE INDEX one_owner ON attempts(key) WHERE outcome='leased'",
    "CREATE INDEX reservations ON attempts(worker) WHERE outcome='leased'",
    "CREATE INDEX timeouts ON attempts(deadline) WHERE outcome='leased'",
)
RESERVATION_CAP = 10
AGING_INTERVAL_US = 3_600_000_000
_APPLICATION = 0x54465231
_VERSION = 2


def _install(db, *, upgrade):
    # SQLite cannot widen the two CHECK constraints in place. Keep foreign
    # keys enabled and perform the whole replacement inside the writer lock.
    if upgrade:
        require(len(db.execute("SELECT last_us FROM clock").fetchall()) == 1, "Invalid frontier clock")
        db.execute("ALTER TABLE jobs RENAME TO jobs_v1")
        db.execute("ALTER TABLE attempts RENAME TO attempts_v1")
    else:
        db.execute("CREATE TABLE clock (last_us INTEGER)")
        db.execute("INSERT INTO clock VALUES (NULL)")
    for statement in _TABLES:
        db.execute(statement)
    if upgrade:
        # rowid breaks ties in claim and orders snapshots.
        db.execute("""INSERT INTO jobs(rowid, key, definition, pool, created, priority, earliest,
                                       expires, state, result)
                      SELECT rowid, key, definition, pool, created, priority, earliest,
                             expires, state, result FROM jobs_v1""")
        db.execute("""INSERT INTO attempts
                      SELECT key, attempt, previous, worker, token_hash, started, deadline,
                             renewals, outcome, ended, reason FROM attempts_v1""")
        db.execute("DROP TABLE attempts_v1")
        db.execute("DROP TABLE jobs_v1")
    for statement in _INDEXES:
        db.execute(statement)
    db.execute(f"PRAGMA application_id={_APPLICATION}")
    db.execute(f"PRAGMA user_version={_VERSION}")


def _private_path(path):
    path = Path(path).absolute()
    # Use a trusted local directory. SQLite creates journal files beside the DB.
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    directory = path.parent.stat()
    require(directory.st_uid == os.getuid() and not directory.st_mode & 0o022,
            "Use a trusted directory")
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        pass
    else:
        os.close(fd)
    return path


def _file_id(path):
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_uid == os.getuid()
            and not info.st_mode & 0o077, "Use a private database file")
    return info.st_dev, info.st_ino


def _now():
    return datetime.now(UTC)


def _describe(row):
    job = dict(json.loads(row["definition"]), state=row["state"], created=stamp(row["created"]),
               result=json.loads(row["result"]) if row["result"] else None)
    if row["reason"] is not None:
        job["reason"] = row["reason"]
    return job


class LeaseLost(ValueError):
    """A cancelled, replaced, unknown or unauthorized lease cannot write."""


def _duration(seconds):
    require(type(seconds) is int and 1 <= seconds <= 3600, "Expected a lease of 1–3600 seconds")
    return seconds * 1_000_000


def _digest(token):
    return sha256(identifier(token).encode("ascii")).hexdigest()


class Frontier:
    """Thread-safe by construction. Supply an aware clock only in controlled tests."""

    def __init__(self, path, *, clock=_now):
        self._path = _private_path(path)
        self._file = _file_id(self._path)
        self._uri = self._path.as_uri() + "?mode=rw"
        self._clock = clock
        with self._writer(initialize=True):
            pass

    @contextmanager
    def _writer(self, initialize=False):
        require(_file_id(self._path) == self._file, "Frontier database replaced")
        with closing(sqlite3.connect(self._uri, uri=True, isolation_level=None, timeout=15)) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("PRAGMA synchronous=FULL")
            db.execute("BEGIN IMMEDIATE")
            # Closing the connection rolls back any exception before the commit.
            application = db.execute("PRAGMA application_id").fetchone()[0]
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if (initialize and not application and not version
                    and not db.execute("SELECT 1 FROM sqlite_master").fetchone()):
                _install(db, upgrade=False)
            elif initialize and application == _APPLICATION and version == 1:
                _install(db, upgrade=True)
            else:
                require(application == _APPLICATION and version == _VERSION, "Unrecognized frontier schema")
            yield db
            db.commit()

    @contextmanager
    def _transaction(self):
        with self._writer() as db:
            # Sample *after* taking the lock. An operation waiting for a writer
            # cannot use the time it joined the queue to revive an old lease.
            now = micros(self._clock())
            last = db.execute("SELECT last_us FROM clock").fetchone()[0]
            require(last is None or now >= last, "Frontier clock moved backwards")
            db.execute("UPDATE clock SET last_us=?", (now,))
            db.execute("""UPDATE jobs SET state='expired'
                          WHERE state IN ('pending', 'leased') AND expires <= ?""", (now,))
            db.execute("""UPDATE attempts SET ended=deadline,
                          outcome=CASE WHEN deadline=(SELECT expires FROM jobs WHERE jobs.key=attempts.key)
                                       THEN 'expired' ELSE 'lost' END
                          WHERE outcome='leased' AND deadline <= ?""", (now,))
            db.execute("""UPDATE jobs SET state='pending' WHERE state='leased' AND NOT EXISTS
                          (SELECT 1 FROM attempts WHERE attempts.key=jobs.key AND outcome='leased')""")
            yield db, now

    def enqueue(self, job):
        item = prepare(job)
        definition = json.dumps(item, sort_keys=True)
        with self._transaction() as (db, now):
            end = parse_time(item["expires"])
            state = "expired" if now >= end else "pending"
            inserted = db.execute("""INSERT INTO jobs
                (key, definition, pool, created, priority, earliest, expires, state)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT(key) DO NOTHING""",
                (item["key"], definition, item["kind"], now, PRIORITY[item["urgency"]],
                 parse_time(item["earliest"]), end, state))
            row = db.execute("SELECT * FROM jobs WHERE key=?", (item["key"],)).fetchone()
            require(definition == row["definition"], "Conflicting job for the same work key")
            return dict(inserted=bool(inserted.rowcount), job=_describe(row))

    def snapshot(self):
        with self._transaction() as (db, _):
            return [_describe(row) for row in db.execute("SELECT * FROM jobs ORDER BY rowid")]

    def starvation_alerts(self, bound_seconds):
        """Report each queue whose oldest claimable job has waited beyond the bound."""
        require(type(bound_seconds) is int and 0 < bound_seconds <= (2**63 - 1) // 1_000_000,
                "Expected positive whole seconds representable in SQLite microseconds")
        bound_us = bound_seconds * 1_000_000
        with self._transaction() as (db, now):
            alerts = []
            # Use the ready index and the same age origin as claim. Only one
            # aggregate per known class crosses the SQLite boundary.
            for pool in sorted(JobClass):
                wait, = db.execute("""SELECT ? - MIN(max(created, earliest)) FROM jobs
                                      WHERE pool=? AND state='pending' AND earliest <= ?""",
                                   (now, pool.value, now)).fetchone()
                if wait is not None and wait > bound_us:
                    alerts.append(dict(queue_class=pool.value, oldest_wait_us=wait))
            return alerts

    def claim(self, worker, pool, limit=1, seconds=60):
        identifier(worker)
        pool = JobClass(identifier(pool)).value
        require(type(limit) is int and limit > 0, "Expected positive reservation count")
        with self._transaction() as (db, now):
            duration = _duration(seconds)
            held, = db.execute("SELECT count(*) FROM attempts WHERE worker=? AND outcome='leased'",
                               (worker,)).fetchone()
            capacity = min(limit, max(0, RESERVATION_CAP - held))
            # Both operands of SQLite division are integers. Count only full
            # hours since this job could first have been claimed.
            ready = db.execute("""SELECT *, priority + (? - max(created, earliest)) / ? AS score
                                  FROM jobs WHERE pool=? AND state='pending' AND earliest <= ?
                                  ORDER BY score DESC, max(created, earliest), rowid LIMIT ?""",
                               (now, AGING_INTERVAL_US, pool, now, capacity)).fetchall()
            claims = []
            for row in ready:
                key = row["key"]
                deadline = min(now + duration, row["expires"])
                token = secrets.token_hex(32)
                previous, = db.execute("SELECT MAX(attempt) FROM attempts WHERE key=?", (key,)).fetchone()
                attempt = (previous or 0) + 1
                db.execute("""INSERT INTO attempts
                              (key, attempt, previous, worker, token_hash, started, deadline, outcome)
                              VALUES (?, ?, ?, ?, ?, ?, ?, 'leased')""",
                           (key, attempt, previous, worker, _digest(token), now, deadline))
                db.execute("UPDATE jobs SET state='leased' WHERE key=?", (key,))
                claims.append(dict(job=dict(_describe(row), state="leased"), attempt=attempt,
                                   worker=worker, token=token, deadline=stamp(deadline),
                                   base_priority=row["priority"], effective_priority=row["score"]))
            return claims

    @contextmanager
    def _lease(self, key, worker, token):
        identifier(key)
        identifier(worker)
        digest = _digest(token)
        with self._transaction() as (db, now):
            lease = db.execute("""SELECT a.*, j.definition, j.expires FROM attempts a JOIN jobs j USING(key)
                                  WHERE a.key=? AND a.worker=? AND a.outcome='leased'
                                  AND j.state='leased' AND a.deadline>? AND j.expires>?""",
                               (key, worker, now, now)).fetchone()
            if lease and secrets.compare_digest(lease["token_hash"], digest):
                yield db, now, lease
                return
        # Commit any expiry sweep even when rejecting a late acknowledgement.
        raise LeaseLost("No matching live reservation")

    def renew(self, key, worker, token, seconds=60):
        with self._lease(key, worker, token) as (db, now, lease):
            deadline = min(now + _duration(seconds), lease["expires"])
            require(deadline > lease["deadline"], "Heartbeat must extend the lease")
            renewals = json.loads(lease["renewals"])
            renewals.append(dict(at=stamp(now), deadline=stamp(deadline)))
            db.execute("UPDATE attempts SET deadline=?, renewals=? WHERE key=? AND attempt=?",
                       (deadline, json.dumps(renewals), key, lease["attempt"]))
            return renewals[-1]

    def finish(self, key, worker, token, evidence):
        with self._lease(key, worker, token) as (db, now, lease):
            result = validate_result(json.loads(lease["definition"]), evidence)
            db.execute("UPDATE jobs SET state='completed', result=? WHERE key=?", (json.dumps(result), key))
            db.execute("""UPDATE attempts SET outcome='completed', ended=?
                          WHERE key=? AND attempt=?""", (now, key, lease["attempt"]))
            return result

    def fail(self, key, worker, token, reason):
        """Record a reason code and release the reservation for a later attempt."""
        reason = identifier(reason)
        with self._lease(key, worker, token) as (db, now, lease):
            db.execute("""UPDATE attempts SET outcome='failed', reason=?, ended=?
                          WHERE key=? AND attempt=?""", (reason, now, key, lease["attempt"]))
            db.execute("UPDATE jobs SET state='pending' WHERE key=?", (key,))
            return dict(attempt=lease["attempt"], reason=reason, state="pending")

    def terminate(self, key, worker, token, reason):
        """End this window without evidence or retry after explicit permanent unavailability."""
        require(identifier(reason) == "unavailable", "Invalid terminal reason")
        with self._lease(key, worker, token) as (db, now, lease):
            db.execute("""UPDATE attempts SET outcome='terminal', reason=?, ended=?
                          WHERE key=? AND attempt=?""", (reason, now, key, lease["attempt"]))
            db.execute("UPDATE jobs SET state='terminal', reason=? WHERE key=?", (reason, key))
            return dict(attempt=lease["attempt"], reason=reason, state="terminal")

    def history(self, key):
        identifier(key)
        with self._transaction() as (db, _):
            require(db.execute("SELECT 1 FROM jobs WHERE key=?", (key,)).fetchone(), "Unknown job")
            rows = db.execute("SELECT * FROM attempts WHERE key=? ORDER BY attempt", (key,))
            return [dict(attempt=r["attempt"], previous=r["previous"], worker=r["worker"],
                         started=stamp(r["started"]), deadline=stamp(r["deadline"]),
                         renewals=json.loads(r["renewals"]), outcome=r["outcome"], reason=r["reason"],
                         ended=stamp(r["ended"]) if r["ended"] is not None else None) for r in rows]
