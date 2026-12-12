from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

from frontier.tests.test_leases import RESULT
from frontier.tests.test_model import JOB
from frontier.tests.test_store import LocalQueue


class Control(LocalQueue):
    def setUp(self):
        super().setUp()
        self.q = self.open()
        item = self.q.enqueue(JOB)["job"]
        self.key, self.source = item["key"], item["source_key"]

    def test_racing_approvals_generate_one_intent_consumed_by_one_retry(self):
        lease, = self.q.claim("reader", "detail")
        self.q.fail(self.key, "reader", lease["token"], "offline")
        with ThreadPoolExecutor(max_workers=6) as workers:
            results = list(workers.map(lambda _: self.open().replay(self.key, 1, "OK-7"), range(6)))
        self.assertEqual(sum(r["inserted"] for r in results), 1)
        intent = dict(approval="OK-7", key=self.key, predecessor=1, created=JOB["window"])
        self.assertEqual(self.q.replays(self.key), [intent])
        self.assertEqual(len(self.open().snapshot()), 1)
        with self.assertRaises(ValueError):
            self.q.replay(self.key, 1, "OK-9")
        new, = self.open().claim("reader", "detail", limit=2)
        self.assertEqual(new["replay"], intent)
        self.q.fail(self.key, "reader", new["token"], "offline")
        with self.assertRaises(ValueError):
            self.q.replay(self.key, 2, "OK-7")
        third, = self.q.claim("reader", "detail")
        self.assertNotIn("replay", third)
        self.q.finish(self.key, "reader", third["token"], RESULT)
        self.assertEqual([r.get("replay") for r in self.open().history(self.key)], [None, intent, None])
        self.assertEqual(self.q.replay(self.key, 1, "OK-7"), dict(inserted=False, intent=intent))
        self.assertEqual(self.q.claim("reader", "detail"), [])

    def test_only_latest_retryable_failure_is_a_valid_predecessor(self):
        for key, attempt in [(self.key, 1), ("missing", 1)]:
            with self.assertRaises(ValueError):
                self.q.replay(key, attempt, "OK")
        first, = self.q.claim("reader", "detail")
        with self.assertRaises(ValueError):
            self.q.replay(self.key, 1, "OK")
        self.q.fail(self.key, "reader", first["token"], "offline")
        for invalid in (None, False, True, -1, 0, 1.0, "1", 2, 2**63):
            with self.subTest(attempt=invalid), self.assertRaises(ValueError):
                self.q.replay(self.key, invalid, "OK")
        for invalid in (None, False, 1, "", "bad!"):
            with self.subTest(approval=invalid), self.assertRaises(ValueError):
                self.q.replay(self.key, 1, invalid)
        second, = self.q.claim("reader", "detail")
        self.q.terminate(self.key, "reader", second["token"], "unavailable")
        for attempt in (1, 2):
            with self.assertRaises(ValueError):
                self.q.replay(self.key, attempt, "OK")
        self.assertEqual(self.open().replays(self.key), [])

    def test_pause_covers_future_work_and_lease_loss_across_pools_and_restart(self):
        with self.assertRaises(ValueError):
            self.q.pause("unknown")
        self.q.claim("reader", "detail", seconds=10)
        hold = self.q.pause(self.source)
        self.time += timedelta(seconds=10)
        self.assertEqual(self.open().pause(self.source), hold)
        q = self.open()
        self.assertEqual(q.pauses(), [dict(source_key=self.source, since=JOB["window"])])
        q.enqueue(dict(JOB, kind="attachment"))
        q.enqueue(dict(JOB, tenant="east"))
        other, = q.claim("reader", "detail", limit=10)
        self.assertEqual(other["job"]["tenant"], "east")
        self.assertEqual(q.claim("reader", "attachment"), [])
        self.assertEqual(q.starvation_alerts(1), [])
        self.assertEqual(q.history(self.key)[0]["outcome"], "lost")
        self.assertTrue(q.resume(self.source)["resumed"])
        self.assertEqual(self.open().pauses(), [])
        self.assertEqual(q.starvation_alerts(1), [dict(queue_class="detail", oldest_wait_us=10_000_000)])
        self.assertEqual(q.claim("reader", "detail")[0]["attempt"], 2)
        self.assertEqual(q.claim("reader", "attachment")[0]["attempt"], 1)
        with self.assertRaises(ValueError):
            q.resume(self.source)

    def test_pause_does_not_revoke_a_live_lease(self):
        lease, = self.q.claim("reader", "detail")
        self.q.pause(self.source)
        self.assertEqual(self.open().finish(self.key, "reader", lease["token"], RESULT), RESULT)
        self.assertEqual(len(self.q.pauses()), 1)
