from datetime import timedelta
import json

from frontier import LeaseLost
from frontier.tests.test_leases import RESULT
from frontier.tests.test_model import JOB
from frontier.tests.test_store import LocalQueue


class Attempts(LocalQueue):
    def test_outcomes_survive_retry_reclamation_and_reopen(self):
        queue = self.open()
        key = queue.enqueue(JOB)["job"]["key"]
        for code in ("timeout", "offline", "unreadable"):
            lease, = self.open().claim("reader", "detail")
            self.time += timedelta(seconds=1)
            queue.fail(key, "reader", lease["token"], code)
            with self.assertRaises(LeaseLost):
                queue.fail(key, "reader", lease["token"], code)
        old, = queue.claim("reader", "detail")
        self.time += timedelta(seconds=60)
        grant, = self.open().claim("other", "detail")
        with self.assertRaises(LeaseLost):
            queue.fail(key, "reader", old["token"], "offline")
        queue.finish(key, "other", grant["token"], RESULT)
        rows = self.open().history(key)
        self.assertEqual([r["previous"] for r in rows], [None, 1, 2, 3, 4])
        self.assertEqual([r["outcome"] for r in rows], ["failed"] * 3 + ["lost", "completed"])
        self.assertEqual([r["reason"] for r in rows], ["timeout", "offline", "unreadable", None, None])
        self.assertEqual(rows[3]["ended"], old["deadline"])
        self.assertNotIn("token", json.dumps(rows))

    def test_correction_first_then_waiting_archive_beats_new_correction(self):
        q = self.open()
        q.enqueue(dict(JOB, target="old", request="notice", urgency="archive"))
        q.enqueue(dict(JOB, target="revision", urgency="closing_revision"))
        claim, = q.claim("reader", "detail")
        self.assertEqual(claim["job"]["target"], "revision")
        self.assertEqual(claim["effective_priority"], 8)
        q.finish(claim["job"]["key"], "reader", claim["token"], RESULT)
        self.time += timedelta(hours=9)
        q.enqueue(dict(JOB, target="new", urgency="closing_revision"))
        old, new = self.open().claim("reader", "detail", limit=2)
        self.assertEqual([r["job"]["target"] for r in (old, new)], ["old", "new"])
        self.assertEqual([r["effective_priority"] for r in (old, new)], [9, 8])
        self.assertEqual(old["base_priority"], 0)

    def test_future_work_earns_no_credit_before_eligibility(self):
        q = self.open()
        q.enqueue(dict(JOB, target="later", urgency="archive", earliest="2026-01-02T00:00:00Z"))
        self.time += timedelta(days=1, minutes=59, seconds=59)
        q.enqueue(dict(JOB, target="recent", urgency="routine"))
        recent, later = q.claim("worker", "detail", limit=2)
        self.assertEqual([r["effective_priority"] for r in (recent, later)], [3, 0])
        with self.assertRaises(ValueError):
            q.enqueue(dict(JOB, request="notice", urgency="closing_revision"))
