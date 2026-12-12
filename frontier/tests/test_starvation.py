from datetime import timedelta
from unittest.mock import patch

from frontier.tests.test_leases import RESULT
from frontier.tests.test_model import JOB
from frontier.tests.test_store import LocalQueue


class Starvation(LocalQueue):
    def test_later_of_insertion_and_eligibility_and_strict_bound(self):
        queue = self.open()
        self.assertEqual(queue.starvation_alerts(60), [])
        queue.enqueue(dict(JOB, earliest="2026-01-01T00:01:00Z"))
        self.time += timedelta(seconds=60)
        queue.enqueue(dict(JOB, kind="attachment"))
        self.time += timedelta(seconds=60)
        self.assertEqual(queue.starvation_alerts(60), [])
        self.time += timedelta(microseconds=1)
        self.assertEqual(self.open().starvation_alerts(60), [
            dict(queue_class="attachment", oldest_wait_us=60_000_001),
            dict(queue_class="detail", oldest_wait_us=60_000_001),
        ])
        self.time -= timedelta(microseconds=1)
        with self.assertRaisesRegex(ValueError, "backwards"):
            queue.starvation_alerts(60)

    def test_oldest_per_pool_without_decoding_jobs_or_changing_claims(self):
        queue = self.open()
        queue.enqueue(dict(JOB, kind="listing", request="listing"))
        queue.enqueue(dict(JOB, urgency="archive"))
        self.time += timedelta(seconds=10)
        queue.enqueue(dict(JOB, kind="binary", request="drawing"))
        queue.enqueue(dict(JOB, kind="attachment"))
        queue.enqueue(dict(JOB, target="new", urgency="closing_revision"))
        before = queue.snapshot()
        self.time += timedelta(seconds=3601)
        expected = [dict(queue_class="attachment", oldest_wait_us=3_601_000_000),
                    dict(queue_class="binary", oldest_wait_us=3_601_000_000),
                    dict(queue_class="detail", oldest_wait_us=3_611_000_000),
                    dict(queue_class="listing", oldest_wait_us=3_611_000_000)]
        with patch("frontier.store.json.loads", side_effect=AssertionError("Loaded a payload")):
            self.assertEqual(queue.starvation_alerts(3600), expected)
            self.assertEqual(self.open().starvation_alerts(3600), expected)
        self.assertEqual(queue.snapshot(), before)
        batch = queue.claim("reader", "detail", limit=2)
        self.assertEqual([r["job"]["target"] for r in batch], ["new", JOB["target"]])

    def test_skip_future_completed_leased_and_hard_expired_work(self):
        queue = self.open()
        key = queue.enqueue(JOB)["job"]["key"]
        done, = queue.claim("reader", "detail")
        queue.finish(key, "reader", done["token"], RESULT)
        queue.enqueue(dict(JOB, target="future", earliest="2026-01-01T01:00:00Z"))
        queue.enqueue(dict(JOB, target="expired", expires="2026-01-01T00:00:30Z"))
        queue.enqueue(dict(JOB, kind="attachment", expires="2026-01-01T00:00:30Z"))
        queue.claim("files", "attachment")
        queue.enqueue(dict(JOB, kind="listing", request="listing"))
        queue.claim("pages", "listing")
        self.time += timedelta(seconds=30)
        self.assertEqual(self.open().starvation_alerts(1), [])
        self.assertEqual([r["state"] for r in queue.snapshot()],
                         ["completed", "pending", "expired", "expired", "leased"])

    def test_lease_loss_and_failure_restore_original_age(self):
        queue = self.open()
        key = queue.enqueue(JOB)["job"]["key"]
        queue.claim("first", "detail", seconds=5)
        self.time += timedelta(seconds=5)
        expected = [dict(queue_class="detail", oldest_wait_us=5_000_000)]
        self.assertEqual(self.open().starvation_alerts(4), expected)
        self.assertEqual(queue.history(key)[0]["outcome"], "lost")
        lease, = queue.claim("next", "detail")
        self.assertEqual(lease["attempt"], 2)
        self.assertEqual(queue.starvation_alerts(4), [])
        queue.fail(key, "next", lease["token"], "timeout")
        self.assertEqual(queue.starvation_alerts(4), expected)

    def test_invalid_bounds_rejected(self):
        queue = self.open()
        for invalid in (False, True, None, 0, -1, 1.0, "60", 2**63):
            with self.subTest(bound=invalid), self.assertRaises(ValueError):
                queue.starvation_alerts(invalid)
