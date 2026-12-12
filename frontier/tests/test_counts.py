from datetime import timedelta

from frontier.tests.test_leases import RESULT
from frontier.tests.test_model import JOB
from frontier.tests.test_store import LocalQueue


class Counts(LocalQueue):
    def test_depth_includes_deferred_and_paused_jobs_and_drain_tracks_each_outcome(self):
        q = self.open()
        self.assertEqual(q.depth(), dict(listing=0, detail=0, attachment=0, binary=0))
        self.assertTrue(q.drain()["drained"])
        item = q.enqueue(JOB)["job"]
        source = item["source_key"]
        q.enqueue(dict(JOB, target="future", earliest="2026-01-01T01:00:00Z"))
        q.enqueue(dict(JOB, target="archive", expires="2026-01-01T00:00:10Z"))
        q.enqueue(dict(JOB, tenant="east", kind="attachment"))
        q.enqueue(dict(JOB, target="missing", kind="binary", request="attachment"))
        detail, = q.claim("reader", "detail")
        file, = q.claim("binary", "binary")
        q.terminate(file["job"]["key"], "binary", file["token"], "unavailable")
        q.pause(source)
        self.assertEqual(q.depth(), dict(listing=0, detail=2, attachment=1, binary=0))
        self.assertEqual(q.depth(source), dict(listing=0, detail=2, attachment=0, binary=0))
        self.time += timedelta(seconds=10)
        self.assertEqual(self.open().drain(source),
                         dict(source_key=source, checked="2026-01-01T00:00:10Z", pending=1, leased=1,
                              completed=0, terminal=1, expired=1, drained=False))
        q.finish(item["key"], "reader", detail["token"], RESULT)
        self.assertFalse(q.drain(source)["drained"])
        self.time += timedelta(hours=1)
        q.resume(source)
        last, = q.claim("reader", "detail")
        self.assertFalse(q.drain(source)["drained"])
        q.finish(last["job"]["key"], "reader", last["token"], RESULT)
        self.assertTrue(self.open().drain(source)["drained"])
        self.assertFalse(self.open().drain()["drained"])
        self.assertEqual(q.depth()["attachment"], 1)
        for op in (q.depth, q.drain):
            with self.assertRaises(ValueError):
                op("unknown")

    def test_timeout_returns_active_lease_to_depth_until_hard_expiry(self):
        q = self.open()
        q.enqueue(dict(JOB, expires="2026-01-01T00:00:20Z"))
        q.claim("reader", "detail", seconds=10)
        self.assertEqual(q.depth()["detail"], 0)
        self.time += timedelta(seconds=10)
        self.assertEqual(self.open().depth()["detail"], 1)
        self.assertFalse(q.drain()["drained"])
        self.time += timedelta(seconds=10)
        self.assertEqual(self.open().depth()["detail"], 0)
        self.assertTrue(q.drain()["drained"])
        self.assertEqual(q.drain()["expired"], 1)
