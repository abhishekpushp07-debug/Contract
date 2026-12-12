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
_VERSION = 3
MAX_MATERIAL_BYTES = 8 * 1024 * 1024


def _extend_v2(db):
    require(len(db.execute("SELECT last_us FROM clock").fetchall()) == 1, "Invalid frontier clock")
    require(db.execute("PRAGMA foreign_key_check").fetchone() is None, "Invalid frontier history")
    # Derive source scope from the immutable definition, including on old jobs.
    # A missing or malformed scope must stop migration, never bypass a pause.
    db.execute("""ALTER TABLE jobs ADD COLUMN source_key TEXT
                  GENERATED ALWAYS AS (json_extract(definition, '$.source_key')) VIRTUAL NOT NULL""")
    db.execute("CREATE INDEX by_source ON jobs(source_key)")
    db.execute("""CREATE TABLE pauses (
        source_key TEXT PRIMARY KEY NOT NULL,
        since INTEGER NOT NULL
    )""")
    db.execute("""CREATE TABLE replays (
        approval TEXT PRIMARY KEY NOT NULL,
        key TEXT NOT NULL,
        predecessor INTEGER NOT NULL CHECK(predecessor > 0),
        created INTEGER NOT NULL,
        UNIQUE(key, predecessor),
        FOREIGN KEY(key, predecessor) REFERENCES attempts(key, attempt)
    )""")
    db.execute(f"""CREATE TABLE staged (
        key TEXT PRIMARY KEY NOT NULL,
        attempt INTEGER NOT NULL,
        digest TEXT NOT NULL CHECK(length(digest)=64),
        content BLOB NOT NULL CHECK(typeof(content)='blob' AND length(content) BETWEEN 1 AND {MAX_MATERIAL_BYTES}),
        UNIQUE(key, digest),
        FOREIGN KEY(key, attempt) REFERENCES attempts(key, attempt)
    )""")
    db.execute("""CREATE TABLE revisions (
        key TEXT PRIMARY KEY NOT NULL,
        attempt INTEGER NOT NULL,
        source_key TEXT NOT NULL,
        pool TEXT NOT NULL,
        target TEXT NOT NULL,
        digest TEXT NOT NULL,
        published INTEGER NOT NULL,
        UNIQUE(source_key, pool, target, digest),
        FOREIGN KEY(key, attempt) REFERENCES attempts(key, attempt),
        FOREIGN KEY(key, digest) REFERENCES staged(key, digest)
    )""")
    db.execute(f"PRAGMA user_version={_VERSION}")


def _install(db, *, upgrade):
    # SQLite cannot widen the two CHECK constraints in place. Keep foreign
    # keys enabled and perform the whole replacement inside the writer lock.
    if upgrade:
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
    _extend_v2(db)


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


def _intent(row):
    return dict(approval=row["approval"], key=row["key"], predecessor=row["predecessor"],
                created=stamp(row["created"]))


def _known_source(db, source_key):
    identifier(source_key)
    require(db.execute("SELECT 1 FROM jobs WHERE source_key=? LIMIT 1",
                       (source_key,)).fetchone(), "Unknown source")


def _scope(db, source_key):
    if source_key is None:
        return "", ()
    _known_source(db, source_key)
    return " AND source_key=?", (source_key,)


def _complete(db, now, lease, result):
    db.execute("UPDATE jobs SET state='completed', result=? WHERE key=?",
               (json.dumps(result), lease["key"]))
    db.execute("""UPDATE attempts SET outcome='completed', ended=?
                  WHERE key=? AND attempt=?""", (now, lease["key"], lease["attempt"]))


def _staged(db, key):
    row = db.execute("""SELECT attempt, digest, length(content) AS size FROM staged
                        WHERE key=?""", (key,)).fetchone()
    return dict(row) if row else None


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
            elif initialize and application == _APPLICATION and version == 2:
                _extend_v2(db)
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

    def replay(self, key, attempt, approval):
        """Bind a distinct approval to the next retry without duplicating scheduled work."""
        identifier(key)
        identifier(approval)
        require(type(attempt) is int and 0 < attempt < 2**63, "Invalid predecessor")
        with self._transaction() as (db, now):
            prior = db.execute("SELECT * FROM replays WHERE approval=?", (approval,)).fetchone()
            if prior:
                require((prior["key"], prior["predecessor"]) == (key, attempt),
                        "Approval already bound to another attempt")
                return dict(inserted=False, intent=_intent(prior))
            last = db.execute("""SELECT attempt, outcome, state FROM attempts JOIN jobs USING(key)
                                 WHERE key=? ORDER BY attempt DESC LIMIT 1""", (key,)).fetchone()
            require(last and last["attempt"] == attempt and last["outcome"] == "failed"
                    and last["state"] == "pending", "Expected the latest retryable failure")
            inserted = db.execute("""INSERT INTO replays(approval, key, predecessor, created)
                                     VALUES (?, ?, ?, ?) ON CONFLICT(key, predecessor) DO NOTHING""",
                                  (approval, key, attempt, now))
            require(inserted.rowcount == 1, "Attempt already approved")
            row = db.execute("SELECT * FROM replays WHERE approval=?", (approval,)).fetchone()
            return dict(inserted=True, intent=_intent(row))

    def replays(self, key):
        """Include pending approvals, even before a worker claims the retry."""
        identifier(key)
        with self._transaction() as (db, _):
            require(db.execute("SELECT 1 FROM jobs WHERE key=?", (key,)).fetchone(), "Unknown job")
            return [_intent(r) for r in db.execute(
                "SELECT * FROM replays WHERE key=? ORDER BY predecessor", (key,))]

    def pause(self, source_key):
        """Hold new grants for all pools and windows of this onboarded tenant."""
        with self._transaction() as (db, now):
            _known_source(db, source_key)
            db.execute("""INSERT INTO pauses(source_key, since) VALUES (?, ?)
                          ON CONFLICT(source_key) DO NOTHING""", (source_key, now))
            since, = db.execute("SELECT since FROM pauses WHERE source_key=?", (source_key,)).fetchone()
            return dict(source_key=source_key, since=stamp(since))

    def pauses(self):
        with self._transaction() as (db, _):
            return [dict(source_key=r["source_key"], since=stamp(r["since"]))
                    for r in db.execute("SELECT * FROM pauses ORDER BY source_key")]

    def resume(self, source_key):
        identifier(source_key)
        with self._transaction() as (db, _):
            removed = db.execute("DELETE FROM pauses WHERE source_key=?", (source_key,))
            require(removed.rowcount == 1, "Source is not paused")
            return dict(source_key=source_key, resumed=True)

    def depth(self, source_key=None):
        """Count all pending work, including paused and future jobs."""
        counts = {pool.value: 0 for pool in JobClass}
        with self._transaction() as (db, _):
            clause, params = _scope(db, source_key)
            rows = db.execute("SELECT pool, count(*) FROM jobs WHERE state='pending' "
                              + clause + " GROUP BY pool", params)
            counts.update(rows)
            return counts

    def drain(self, source_key=None):
        """Inspect a consistent snapshot without discarding or cancelling work."""
        counts = dict(pending=0, leased=0, completed=0, expired=0, terminal=0)
        with self._transaction() as (db, now):
            clause, params = _scope(db, source_key)
            rows = db.execute("SELECT state, count(*) FROM jobs WHERE 1 "
                              + clause + " GROUP BY state", params)
            counts.update(rows)
            return dict(source_key=source_key, checked=stamp(now), **counts,
                        drained=counts["pending"] == counts["leased"] == 0)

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
                                      WHERE pool=? AND state='pending' AND earliest <= ?
                                      AND source_key NOT IN (SELECT source_key FROM pauses)""",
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
                                  AND source_key NOT IN (SELECT source_key FROM pauses)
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
                if previous:
                    replay = db.execute("SELECT * FROM replays WHERE key=? AND predecessor=?",
                                        (key, previous)).fetchone()
                    if replay:
                        claims[-1]["replay"] = _intent(replay)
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
            require(_staged(db, key) is None, "Publish staged material to complete this job")
            _complete(db, now, lease, result)
            return result

    def stage(self, key, worker, token, content):
        """Commit immutable local bytes without publishing or closing the reservation."""
        require(isinstance(content, bytes) and 0 < len(content) <= MAX_MATERIAL_BYTES,
                "Invalid material size or type")
        digest = sha256(content).hexdigest()
        with self._lease(key, worker, token) as (db, _, lease):
            db.execute("""INSERT INTO staged(key, attempt, digest, content) VALUES (?, ?, ?, ?)
                          ON CONFLICT(key) DO NOTHING""", (key, lease["attempt"], digest, content))
            material = _staged(db, key)
            require(material["digest"] == digest, "Conflicting material for this job")
            return material

    def staged(self, key):
        """Discover the digest on restart without disclosing the underlying bytes."""
        identifier(key)
        with self._transaction() as (db, _):
            require(db.execute("SELECT 1 FROM jobs WHERE key=?", (key,)).fetchone(), "Unknown job")
            return _staged(db, key)

    def publish(self, key, worker, token, digest):
        """Register a material revision locally and complete the job in one commit."""
        identifier(digest)
        with self._lease(key, worker, token) as (db, now, lease):
            row = db.execute("SELECT content FROM staged WHERE key=? AND digest=?", (key, digest)).fetchone()
            require(row and sha256(row["content"]).hexdigest() == digest, "Missing or damaged material")
            job = json.loads(lease["definition"])
            inserted = db.execute("""INSERT INTO revisions
                (key, attempt, source_key, pool, target, digest, published)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(source_key, pool, target, digest) DO NOTHING""",
                (key, lease["attempt"], job["source_key"], job["kind"], job["target"], digest, now))
            result = validate_result(job, dict(kind=job["request"], entry=job["entry"],
                                               reference=f"sha256-{digest}"))
            _complete(db, now, lease, result)
            return dict(inserted=bool(inserted.rowcount), evidence=result)

    def revisions(self):
        with self._transaction() as (db, _):
            rows = db.execute("""SELECT r.*, s.attempt AS staged_attempt, length(s.content) AS size
                                 FROM revisions r JOIN staged s USING(key, digest)
                                 ORDER BY r.rowid""")
            return [dict(row, published=stamp(row["published"])) for row in rows]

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
            rows = db.execute("""SELECT a.*, r.approval, r.predecessor, r.created FROM attempts a
                                 LEFT JOIN replays r ON a.key=r.key AND a.previous=r.predecessor
                                 WHERE a.key=? ORDER BY a.attempt""", (key,))
            return [dict(attempt=r["attempt"], previous=r["previous"], worker=r["worker"],
                         started=stamp(r["started"]), deadline=stamp(r["deadline"]),
                         renewals=json.loads(r["renewals"]), outcome=r["outcome"], reason=r["reason"],
                         ended=stamp(r["ended"]) if r["ended"] is not None else None,
                         **({"replay": _intent(r)} if r["approval"] else {})) for r in rows]
