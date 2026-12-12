from contextlib import closing
from datetime import timedelta
from hashlib import sha256
import json
import sqlite3

from frontier.model import micros, parse_time, prepare
from frontier.tests.test_model import JOB
from frontier.tests.test_store import LocalQueue


# Frozen v1 layout, independent of the current installer.
V1 = """
PRAGMA application_id=0x54465231;
PRAGMA user_version=1;
CREATE TABLE clock (last_us INTEGER);
CREATE TABLE jobs (
    key TEXT PRIMARY KEY NOT NULL, definition TEXT NOT NULL, pool TEXT NOT NULL,
    created INTEGER NOT NULL, priority INTEGER NOT NULL, earliest INTEGER NOT NULL,
    expires INTEGER NOT NULL CHECK (expires > earliest),
    state TEXT NOT NULL CHECK (state IN ('pending', 'leased', 'expired', 'completed')), result TEXT);
CREATE INDEX ready ON jobs(pool, state, earliest);
CREATE INDEX reserved ON jobs(key) WHERE state='leased';
CREATE INDEX expiry ON jobs(expires) WHERE state IN ('pending', 'leased');
CREATE TABLE attempts (
    key TEXT NOT NULL REFERENCES jobs(key), attempt INTEGER NOT NULL, previous INTEGER,
    worker TEXT NOT NULL, token_hash TEXT NOT NULL UNIQUE, started INTEGER NOT NULL,
    deadline INTEGER NOT NULL CHECK(deadline > started), renewals TEXT NOT NULL DEFAULT '[]',
    outcome TEXT NOT NULL CHECK(outcome IN ('leased', 'lost', 'expired', 'completed', 'failed')),
    ended INTEGER, reason TEXT, PRIMARY KEY(key, attempt),
    FOREIGN KEY(key, previous) REFERENCES attempts(key, attempt));
CREATE UNIQUE INDEX one_owner ON attempts(key) WHERE outcome='leased';
CREATE INDEX reservations ON attempts(worker) WHERE outcome='leased';
CREATE INDEX timeouts ON attempts(deadline) WHERE outcome='leased';
"""


V2 = (V1.replace("user_version=1", "user_version=2")
      .replace("'completed')), result TEXT);", """'completed','terminal')), result TEXT, reason TEXT,
        CHECK ((state='terminal' AND reason IS 'unavailable' AND result IS NULL)
               OR (state!='terminal' AND reason IS NULL)));""")
      .replace("'failed')),", "'failed','terminal')),")
      .replace("reason TEXT, PRIMARY", """reason TEXT,
               CHECK (outcome!='terminal' OR (reason IS 'unavailable' AND ended IS NOT NULL)), PRIMARY"""))


class PriorDatabase(LocalQueue):
    schema = V1

    def setUp(self):
        super().setUp()
        self.path.touch(mode=0o600)
        now = micros(self.time)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.executescript(self.schema)
            db.execute("INSERT INTO clock VALUES (?)", (now,))
            for target in ("R1", "Z", "A"):
                item = prepare(dict(JOB, target=target))
                db.execute("""INSERT INTO jobs(key,definition,pool,created,priority,earliest,expires,state,result)
                              VALUES (?, ?, 'detail', ?, 3, ?, ?, ?, NULL)""",
                           (item["key"], json.dumps(item, sort_keys=True), now, now,
                            parse_time(JOB["expires"]), "leased" if target == "R1" else "pending"))
            self.key = prepare(JOB)["key"]
            for attempt, token, outcome in [(1, b"old", "failed"), (2, b"live", "leased")]:
                db.execute("""INSERT INTO attempts VALUES (?, ?, ?, 'reader', ?, ?, ?, '[]', ?, ?, ?)""",
                           (self.key, attempt, attempt - 1 or None, sha256(token).hexdigest(),
                            now, now + 60_000_000, outcome, now if attempt == 1 else None,
                            "unavailable" if attempt == 1 else None))


class Upgrade(PriorDatabase):
    def test_preserve_clock_fifo_active_owner_and_linked_attempts(self):
        q = self.open()
        self.time -= timedelta(microseconds=1)
        with self.assertRaisesRegex(ValueError, "backwards"):
            q.snapshot()
        self.time += timedelta(seconds=1)
        self.assertFalse(q.enqueue(JOB)["inserted"])
        self.assertEqual([r["target"] for r in q.snapshot()], ["R1", "Z", "A"])
        self.assertEqual([r["job"]["target"] for r in q.claim("other", "detail", limit=3)], ["Z", "A"])
        q.terminate(self.key, "reader", "live", "unavailable")
        rows = self.open().history(self.key)
        self.assertEqual([(r["outcome"], r["previous"], r["reason"]) for r in rows],
                         [("failed", None, "unavailable"), ("terminal", 1, "unavailable")])
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone(), (3,))
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_broken_history_rolls_back_the_entire_upgrade(self):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("PRAGMA foreign_keys=OFF")
            db.execute("UPDATE attempts SET previous=99 WHERE attempt=2")
        before = self.path.read_bytes()
        with self.assertRaises(sqlite3.IntegrityError):
            self.open()
        self.assertEqual(self.path.read_bytes(), before)


class UpgradeV2(PriorDatabase):
    schema = V2

    def test_invalid_clock_or_dangling_predecessor_refused(self):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("INSERT INTO clock VALUES (NULL)")
        with self.assertRaisesRegex(ValueError, "clock"):
            self.open()
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("DELETE FROM clock WHERE last_us IS NULL")
            db.execute("PRAGMA foreign_keys=OFF")
            db.execute("UPDATE attempts SET previous=99 WHERE attempt=2")
        with self.assertRaisesRegex(ValueError, "history"):
            self.open()

    def test_v2_keeps_terminal_decisions_and_live_leases(self):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE jobs SET state='terminal', reason='unavailable' WHERE rowid=3")
        q = self.open()
        self.assertEqual([r["state"] for r in q.snapshot()], ["leased", "pending", "terminal"])
        self.assertEqual(q.snapshot()[-1]["reason"], "unavailable")
        q.fail(self.key, "reader", "live", "timeout")
        self.assertEqual(self.open().history(self.key)[-1]["outcome"], "failed")
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone(), (3,))
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_v2_failed_upgrade_retains_original_schema(self):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("CREATE TABLE pauses(unexpected INTEGER)")
        before = self.path.read_bytes()
        with self.assertRaises(sqlite3.OperationalError):
            self.open()
        self.assertEqual(self.path.read_bytes(), before)
