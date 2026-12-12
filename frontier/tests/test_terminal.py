from contextlib import closing
from datetime import timedelta
import sqlite3

from frontier import LeaseLost
from frontier.tests.test_leases import RESULT
from frontier.tests.test_model import JOB
from frontier.tests.test_store import LocalQueue


class Terminal(LocalQueue):
    def setUp(self):
        super().setUp()
        self.queue = self.open()
        self.key = self.queue.enqueue(JOB)["job"]["key"]
        grant, = self.queue.claim("reader", "detail")
        self.auth = self.key, "reader", grant["token"]

    def test_only_explicit_termination_closes_this_window(self):
        q = self.queue
        self.assertEqual(q.fail(*self.auth, "unavailable")["state"], "pending")
        retry, = self.open().claim("reader", "detail")
        self.time += timedelta(seconds=5)
        q.terminate(self.key, "reader", retry["token"], "unavailable")
        self.time += timedelta(hours=1)
        q = self.open()
        row, = q.snapshot()
        self.assertEqual((row["state"], row["reason"], row["result"]), ("terminal", "unavailable", None))
        self.assertEqual(q.enqueue(JOB), dict(inserted=False, job=row))
        self.assertEqual(q.claim("reader", "detail"), [])
        self.assertEqual(q.starvation_alerts(1), [])
        first, last = q.history(self.key)
        self.assertEqual((first["outcome"], first["reason"]), ("failed", "unavailable"))
        self.assertEqual((last["outcome"], last["reason"], last["previous"], last["ended"]),
                         ("terminal", "unavailable", 1, "2026-01-01T00:00:05Z"))
        tomorrow = dict(JOB, window="2026-01-02T00:00:00Z")
        self.assertTrue(q.enqueue(tomorrow)["inserted"])
        self.time += timedelta(days=1)
        next_job, = q.claim("reader", "detail")
        self.assertEqual(next_job["job"]["window"], tomorrow["window"])
        self.time += timedelta(days=3)
        self.assertEqual(self.open().snapshot()[0], row)

    def test_fences_and_strict_reason(self):
        q = self.queue
        for invalid in (None, True, 404, "timeout", "UNAVAILABLE", "unavailable ", {}):
            with self.subTest(reason=invalid), self.assertRaises(ValueError):
                q.terminate(*self.auth, invalid)
        for args in [(self.key, "other", self.auth[2]), (self.key, "reader", "wrong")]:
            with self.assertRaises(LeaseLost):
                q.terminate(*args, "unavailable")
        self.time += timedelta(seconds=60)
        with self.assertRaises(LeaseLost):
            q.terminate(*self.auth, "unavailable")
        lease, = q.claim("reader", "detail")
        with self.assertRaises(LeaseLost):
            q.terminate(*self.auth, "unavailable")
        current = self.key, "reader", lease["token"]
        q.terminate(*current, "unavailable")
        for op, extra in [(q.renew, ()), (q.fail, ("offline",)), (q.finish, (RESULT,)),
                          (q.terminate, ("unavailable",))]:
            with self.assertRaises(LeaseLost):
                op(*current, *extra)
        self.assertEqual([r["outcome"] for r in q.history(self.key)], ["lost", "terminal"])

    def test_abort_between_writes_rolls_back_the_attempt(self):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("""CREATE TRIGGER blocked BEFORE UPDATE OF state ON jobs
                          WHEN NEW.state='terminal' BEGIN SELECT RAISE(ABORT, 'blocked'); END""")
        with self.assertRaises(sqlite3.IntegrityError):
            self.queue.terminate(*self.auth, "unavailable")
        q = self.open()
        row, = q.history(self.key)
        self.assertEqual((row["outcome"], row["reason"], row["ended"]), ("leased", None, None))
        self.assertEqual(q.finish(*self.auth, RESULT), RESULT)
