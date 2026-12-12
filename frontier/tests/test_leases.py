from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
import json
from threading import Barrier
from unittest.mock import patch

from frontier import LeaseLost
from frontier.tests.test_model import JOB
from frontier.tests.test_store import LocalQueue


RESULT = dict(kind="amendment", entry=JOB["entry"], reference="R1-rev-2")


class Leases(LocalQueue):
    def setUp(self):
        super().setUp()
        self.q = self.open()
        self.key = self.q.enqueue(JOB)["job"]["key"]

    def test_atomic_race_with_private_token_and_fenced_result(self):
        barrier = Barrier(6, timeout=10)

        def compete(n):
            queue = self.open()
            barrier.wait()
            return queue.claim(f"reader-{n}", "detail")

        with ThreadPoolExecutor(max_workers=6) as pool:
            claims = [lease for batch in pool.map(compete, range(6)) for lease in batch]
        lease, = claims
        owner, token = lease["worker"], lease["token"]
        self.assertNotIn(token.encode(), self.path.read_bytes())
        self.assertNotIn(token, json.dumps(self.q.snapshot()))
        self.assertEqual(self.q.enqueue(JOB)["job"]["state"], "leased")
        for worker, secret in (("other", token), (owner, "bad")):
            with self.assertRaises(LeaseLost):
                self.q.finish(self.key, worker, secret, RESULT)
        with self.assertRaises(ValueError):
            self.q.finish(self.key, owner, token, dict(RESULT, kind="notice"))
        self.assertEqual(self.q.finish(self.key, owner, token, RESULT), RESULT)
        with self.assertRaises(LeaseLost):
            self.q.finish(self.key, owner, token, RESULT)
        self.assertEqual(self.open().snapshot()[0]["result"], RESULT)
        self.assertFalse(self.open().enqueue(JOB)["inserted"])
        self.assertEqual(self.open().claim(owner, "detail"), [])

    def test_lapse_reassignment_to_same_worker_and_stale_heartbeat(self):
        lease, = self.q.claim("worker", "detail", seconds=3)
        old = (self.key, "worker", lease["token"])
        self.time += timedelta(seconds=2)
        self.assertEqual(self.open().renew(*old, seconds=3)["deadline"], "2026-01-01T00:00:05Z")
        with self.assertRaises(ValueError):
            self.q.renew(*old, seconds=3)
        self.time += timedelta(seconds=2)
        self.assertEqual(self.q.claim("other", "detail"), [])
        self.time += timedelta(seconds=1)
        with self.assertRaises(LeaseLost):
            self.open().renew(*old)
        new, = self.open().claim("worker", "detail")
        self.assertNotEqual(new["token"], old[2])
        self.assertEqual(new["attempt"], 2)
        with self.assertRaises(LeaseLost):
            self.open().finish(*old, RESULT)
        self.open().finish(self.key, "worker", new["token"], RESULT)

    def test_half_open_eligibility_and_hard_deadline(self):
        self.q.enqueue(dict(JOB, target="R2", kind="attachment",
                            earliest="2026-01-01T00:00:00.000001Z", expires="2026-01-01T00:00:10Z"))
        self.assertEqual(self.q.claim("worker", "attachment"), [])
        self.time += timedelta(microseconds=1)
        lease, = self.q.claim("worker", "attachment")
        self.assertEqual(lease["deadline"], "2026-01-01T00:00:10Z")
        args = (lease["job"]["key"], "worker", lease["token"])
        self.time += timedelta(microseconds=9_999_999)
        with self.assertRaises(LeaseLost):
            self.q.finish(*args, RESULT)
        self.assertEqual(self.q.claim("new", "attachment"), [])
        self.assertEqual(self.q.snapshot()[1]["state"], "expired")

    def test_multiple_requests_and_pools_share_single_worker_cap(self):
        for i in range(15):
            self.q.enqueue(dict(JOB, target=f"a{i}", kind="attachment"))
        self.assertEqual(len(self.q.claim("a", "detail", limit=1)), 1)
        self.assertEqual(len(self.q.claim("a", "attachment", limit=500)), 9)
        self.assertEqual(self.open().claim("a", "attachment", limit=500), [])
        self.assertEqual(len(self.q.claim("b", "attachment", limit=500)), 6)

    def test_batch_failure_is_atomic_across_reopen(self):
        self.q.enqueue(dict(JOB, target="R2"))
        with (patch("frontier.store.secrets.token_hex", side_effect=["a", OSError("interrupted")]),
              self.assertRaises(OSError)):
            self.q.claim("worker", "detail", limit=2)
        reopened = self.open()
        self.assertEqual([r["state"] for r in reopened.snapshot()], ["pending", "pending"])
        self.assertEqual(reopened.history(self.key), [])
        self.assertEqual(len(reopened.claim("new", "detail", limit=2)), 2)

    def test_concurrent_reservations_share_worker_cap(self):
        for i in range(15):
            self.q.enqueue(dict(JOB, target=f"B{i}"))
        start = Barrier(2, timeout=10)

        def take(_):
            start.wait()
            return self.open().claim("shared", "detail", limit=8)

        with ThreadPoolExecutor(max_workers=2) as pool:
            batches = list(pool.map(take, range(2)))
        self.assertEqual(sorted(map(len, batches)), [2, 8])
        self.assertEqual(len({grant["job"]["key"] for batch in batches for grant in batch}), 10)

    def test_invalid_arguments_leave_pending(self):
        for arg in (dict(limit=True), dict(limit=0), dict(limit=-1), dict(limit=1.2),
                    dict(seconds=False), dict(seconds=0), dict(seconds=3601)):
            with self.assertRaises(ValueError):
                self.q.claim("a", "detail", **arg)
        self.assertEqual(self.q.snapshot()[0]["state"], "pending")
