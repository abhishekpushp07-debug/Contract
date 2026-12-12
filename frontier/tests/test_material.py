from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import timedelta
from hashlib import sha256
import sqlite3

from frontier import LeaseLost
from frontier.store import MAX_MATERIAL_BYTES
from frontier.tests.test_model import JOB
from frontier.tests.test_leases import RESULT
from frontier.tests.test_store import LocalQueue


class Material(LocalQueue):
    def setUp(self):
        super().setUp()
        self.q = self.open()
        self.key = self.q.enqueue(JOB)["job"]["key"]
        first, = self.q.claim("files", "detail", seconds=10)
        self.auth = self.key, "files", first["token"]
        self.data = b"\x00packet\xff"
        self.digest = sha256(self.data).hexdigest()

    def test_staging_reuses_immutable_bytes_and_requires_a_matching_owner(self):
        self.assertIsNone(self.q.staged(self.key))
        with self.assertRaises(ValueError):
            self.q.publish(*self.auth, self.digest)
        for invalid in (None, 1, "", b"", "packet", bytes(MAX_MATERIAL_BYTES + 1)):
            with self.assertRaises(ValueError):
                self.q.stage(*self.auth, invalid)
        with self.assertRaises(LeaseLost):
            self.q.stage(self.key, "files", "invalid", self.data)
        expected = dict(attempt=1, digest=self.digest, size=len(self.data))
        self.assertEqual(self.q.stage(*self.auth, self.data), expected)
        self.assertEqual(self.open().stage(*self.auth, self.data), expected)
        with self.assertRaises(ValueError):
            self.q.stage(*self.auth, b"different")
        with self.assertRaises(ValueError):
            self.q.finish(*self.auth, RESULT)
        with self.assertRaises(ValueError):
            self.q.publish(*self.auth, "0" * 64)
        self.assertEqual(self.q.staged(self.key), expected)
        self.assertEqual(self.q.revisions(), [])
        self.assertEqual(self.q.snapshot()[0]["state"], "leased")

    def test_stale_fence_and_concurrent_publishers_after_restart(self):
        staged = self.q.stage(*self.auth, self.data)
        self.time += timedelta(seconds=10)
        current, = self.open().claim("files", "detail")
        self.assertEqual(self.open().staged(self.key), staged)
        with self.assertRaises(LeaseLost):
            self.q.publish(*self.auth, self.digest)
        with self.assertRaises(LeaseLost):
            self.q.stage(*self.auth, self.data)

        def publish(_):
            try:
                return self.open().publish(self.key, "files", current["token"], self.digest)["inserted"]
            except LeaseLost:
                return False

        with ThreadPoolExecutor(max_workers=6) as workers:
            self.assertEqual(sum(workers.map(publish, range(6))), 1)
        revision, = self.open().revisions()
        self.assertEqual((revision["staged_attempt"], revision["attempt"], revision["digest"]),
                         (1, 2, self.digest))
        self.assertEqual(self.q.snapshot()[0]["result"], dict(RESULT, reference="sha256-" + self.digest))
        self.assertEqual([a["outcome"] for a in self.q.history(self.key)], ["lost", "completed"])

    def test_failed_completion_rolls_back_revision_and_rechecks_stored_bytes(self):
        self.q.stage(*self.auth, self.data)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("""CREATE TRIGGER stop BEFORE UPDATE OF state ON jobs
                          WHEN NEW.state='completed' BEGIN SELECT RAISE(ABORT, 'stop'); END""")
        with self.assertRaises(sqlite3.IntegrityError):
            self.q.publish(*self.auth, self.digest)
        self.assertEqual(self.open().revisions(), [])
        self.assertEqual(self.open().history(self.key)[0]["outcome"], "leased")
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("DROP TRIGGER stop")
            db.execute("UPDATE staged SET content=?", (b"damage",))
        with self.assertRaises(ValueError):
            self.q.publish(*self.auth, self.digest)
        self.assertEqual(self.open().revisions(), [])

    def test_same_content_on_a_later_window_is_one_revision_but_new_scope_or_bytes_publish(self):
        self.q.stage(*self.auth, self.data)
        self.assertTrue(self.q.publish(*self.auth, self.digest)["inserted"])
        later = dict(JOB, window="2026-01-02T00:00:00Z")
        self.time += timedelta(days=1)
        for job, content, inserted in [(later, self.data, False), (dict(later, tenant="east"), self.data, True),
                                       (dict(later, target="R2"), self.data, True),
                                       (dict(later, window="2026-01-01T12:00:00Z"), b"changed", True)]:
            key = self.q.enqueue(job)["job"]["key"]
            current, = self.q.claim("files", "detail")
            auth = key, "files", current["token"]
            stage = self.q.stage(*auth, content)
            self.assertIs(self.q.publish(*auth, stage["digest"])["inserted"], inserted)
        self.assertEqual(len(self.open().revisions()), 4)
        self.assertEqual(self.q.drain()["completed"], 5)
