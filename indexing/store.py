"""SQLite source of truth, coalescing transactional outbox and rebuildable copies."""
from contextlib import contextmanager
import json
import sqlite3

from identity.model import encode
from policy.model import require
from revisions.ledger import _private_path
from validators.metadata import utc
from .model import digest, REMOVED

_APP_ID = 0x49583031
_SCHEMA = (
    "CREATE TABLE current (key TEXT PRIMARY KEY, revision INTEGER, shard INTEGER, data TEXT NOT NULL)",
    "CREATE INDEX partition ON current(shard)",
    "CREATE TABLE outbox (key TEXT PRIMARY KEY REFERENCES current(key), event TEXT UNIQUE,"
    " attempts INTEGER NOT NULL, pending INTEGER NOT NULL)",
    "CREATE TABLE copies (alias TEXT, key TEXT, revision INTEGER, shard INTEGER, data TEXT NOT NULL,"
    " PRIMARY KEY(alias, key))",
    "CREATE INDEX by_partition ON copies(alias, shard)",
    "CREATE TABLE serving (alias TEXT PRIMARY KEY)",
    "INSERT INTO serving VALUES ('initial')",
)


class Interrupted(Exception):
    """Exercise the same rollback path as a real exception."""


@contextmanager
def transaction(db):
    db.execute("BEGIN IMMEDIATE")
    try:
        yield
        db.commit()
    except BaseException:
        db.rollback()
        raise


@contextmanager
def open_store(database):
    path = ":memory:" if database is None else _private_path(database)
    db = sqlite3.connect(path, isolation_level=None, timeout=10)
    db.row_factory = sqlite3.Row
    try:
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA synchronous=FULL")
        with transaction(db):
            app = db.execute("PRAGMA application_id").fetchone()[0]
            if not app:
                require(not db.execute("SELECT 1 FROM sqlite_master").fetchone(), "Unrecognized store")
                for sql in _SCHEMA:
                    db.execute(sql)
                db.execute(f"PRAGMA application_id={_APP_ID}")
            else:
                require(app == _APP_ID, "Unrecognized store")
        yield db
    finally:
        db.close()


def alias(db):
    return db.execute("SELECT alias FROM serving").fetchone()[0]


def _prepare(db, doc, fail):
    key, seq = doc["key"], doc["revision"]
    event = digest([key, seq])
    receipt = dict(key=key, revision=seq, event=event, fingerprint=doc["fingerprint"])
    try:
        with transaction(db):
            prev = db.execute("SELECT * FROM current WHERE key=?", (key,)).fetchone()
            if prev and prev["revision"] > seq:
                return dict(receipt, status="stale", retained=prev["revision"])
            if prev and prev["revision"] == seq:
                require(json.loads(prev["data"])["fingerprint"] == doc["fingerprint"],
                        "Same revision, different content")
                return dict(receipt, status="retry")
            db.execute("INSERT INTO current VALUES (?,?,?,?) ON CONFLICT(key) DO UPDATE SET"
                       " revision=excluded.revision, data=excluded.data",
                       (key, seq, doc["shard"], encode(doc)))
            count, size = db.execute(
                "SELECT COUNT(*), SUM(length(CAST(data AS BLOB))) FROM current").fetchone()
            require(count <= 2048 and size <= 8 << 20, "Local archive limit")
            if fail:
                raise Interrupted
            db.execute("INSERT INTO outbox VALUES (?,?,0,1) ON CONFLICT(key) DO UPDATE SET"
                       " event=excluded.event, attempts=0, pending=1", (key, event))
    except Interrupted:
        return dict(receipt, status="rolled_back")
    return dict(receipt, status="pending")


def deliver(db, event, temporary=False):
    # A worker can arrive after a superseding commit, repair or alias swap.
    # Select and update under the same writer lock, fenced by exact event ID.
    with transaction(db):
        task = db.execute("SELECT * FROM outbox JOIN current USING(key) WHERE event=?",
                          (event,)).fetchone()
        if task is None:
            return dict(event=event, status="superseded")
        receipt = dict(event=event, revision=task["revision"], key=task["key"])
        if not task["pending"]:
            return dict(receipt, status="retry", attempts=task["attempts"])
        count = task["attempts"] + 1
        db.execute("UPDATE outbox SET attempts=? WHERE event=?", (count, event))
        db.execute("SAVEPOINT writer")
        try:
            db.execute("INSERT INTO copies VALUES (?,?,?,?,?) ON CONFLICT(alias,key) DO UPDATE SET"
                       " revision=excluded.revision, data=excluded.data"
                       " WHERE excluded.revision>=copies.revision",
                       (alias(db), task["key"], task["revision"], task["shard"], task["data"]))
            require(db.execute("SELECT changes()").fetchone()[0] == 1, "Index ahead of database")
            if temporary:
                raise Interrupted
        except Interrupted:
            db.execute("ROLLBACK TO writer")
            return dict(receipt, status="pending", attempts=count, reason="temporary_write_failure")
        db.execute("RELEASE writer")
        db.execute("UPDATE outbox SET pending=0 WHERE event=?", (event,))
        return dict(receipt, status="indexed", attempts=count)


def submit(db, doc, fault=None):
    receipt = _prepare(db, doc, fault == "before_outbox")
    if receipt["status"] in ("stale", "rolled_back") or fault == "defer":
        return receipt
    return {**receipt, **deliver(db, receipt["event"], fault == "temporary")}


def drain(db):
    events = db.execute("SELECT event FROM outbox WHERE pending ORDER BY key").fetchall()
    return [deliver(db, row[0]) for row in events]


def _versions(db, name, shard):
    return {key: rev for key, rev in db.execute(
        "SELECT key,revision FROM copies WHERE alias=? AND shard=? ORDER BY key", (name, shard))}


def rebuild(db, shard):
    with transaction(db):
        name = alias(db)
        before = _versions(db, name, shard)
        removed = db.execute("DELETE FROM copies WHERE alias=? AND shard=?", (name, shard)).rowcount
        inserted = db.execute("INSERT INTO copies SELECT ?, key, revision, shard, data"
                              " FROM current WHERE shard=?", (name, shard)).rowcount
        db.execute("UPDATE outbox SET pending=0 WHERE key IN (SELECT key FROM current WHERE shard=?)",
                   (shard,))
        return dict(touched=[shard] if removed or inserted else [], before=before,
                    after=_versions(db, name, shard), removed=removed, inserted=inserted,
                    source="local_database")


def swap(db, name, rows):
    """Stage a separate generation, compare every version and byte, then switch."""
    with transaction(db):
        old = alias(db)
        require(old != name, "Alias already serving")
        db.executemany("INSERT INTO copies VALUES (?,?,?,?,?)",
                       [(name, d["key"], d["revision"], d["shard"], encode(d)) for d in rows])
        missing = db.execute("SELECT COUNT(*) FROM current c LEFT JOIN copies i"
                             " ON i.alias=? AND i.key=c.key AND i.data=c.data"
                             " WHERE i.key IS NULL", (name,)).fetchone()[0]
        extra = db.execute("SELECT COUNT(*) FROM copies i LEFT JOIN current c USING(key)"
                           " WHERE i.alias=? AND c.key IS NULL", (name,)).fetchone()[0]
        approved = not (missing or extra)
        if approved:
            db.execute("UPDATE serving SET alias=?", (name,))
            db.execute("UPDATE outbox SET pending=0")
        db.execute("DELETE FROM copies WHERE alias=?", (old if approved else name,))
        return dict(previous=old, candidate=name, switched=approved, missing_or_changed=missing,
                    extra=extra, serving=alias(db))


def snapshot(db, as_of):
    """Withhold missing or outdated copies, including pending cancellations."""
    docs, tombstones, lags = [], [], {}
    with transaction(db):
        name = alias(db)
        result = db.execute("SELECT c.data AS expected,i.data AS indexed,o.pending"
                            " FROM current c JOIN outbox o USING(key)"
                            " LEFT JOIN copies i ON i.alias=? AND i.key=c.key ORDER BY c.key", (name,))
        for row in result:
            doc = json.loads(row["expected"])
            source = (doc["source_key"], doc["tenant"], doc["selector"], doc["source_id"])
            if as_of:
                lag = int((utc(as_of) - utc(doc["observed_at"])).total_seconds())
                require(lag >= 0, "Observation beyond audit clock")
                lags[source] = max(lags.get(source, 0), lag if row["pending"] else 0)
            if not row["pending"] and row["expected"] == row["indexed"]:
                (tombstones if doc["lifecycle"] in REMOVED else docs).append(doc)
        count = db.execute("SELECT COUNT(*) FROM current").fetchone()[0]
        total = db.execute("SELECT COUNT(*) FROM copies WHERE alias=?", (name,)).fetchone()[0]
        queue, pending = db.execute("SELECT COUNT(*), COALESCE(SUM(pending),0) FROM outbox").fetchone()
    order = lambda d: (d["source_key"], d["tenant"], d["selector"], d["tender_id"], d["lot"])
    return dict(alias=name, documents=sorted(docs, key=order), tombstones=sorted(tombstones, key=order),
                counts=dict(database=count, index=total, gap=count-total, outbox=queue, pending=pending,
                            withheld=count-len(docs)-len(tombstones)),
                lag=[dict(source_key=k, tenant=t, selector=s, source_id=issuer, seconds=v)
                     for (k, t, s, issuer), v in sorted(lags.items())])
