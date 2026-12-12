from datetime import datetime
import unittest

from cadence.dispatch import dispatch
from cadence.fixtures import at, fixture
from cadence.proofs import prove


class Dispatch(unittest.TestCase):
    def test_shared_host_examples(self):
        for n in range(14, 18):
            with self.subTest(n=n):
                prove(n)

    def test_irregular_boundaries_and_maintenance(self):
        workload = fixture(15)["inputs"]
        periods = [dict(start=at("10:45"), end=at("11:20")),
                   dict(start=at("10:00"), end=at("11:00"))]
        workload.update(hourly_cap=2, previous_starts=[at("09:46"), at("09:58")], maintenance=periods)
        first = dispatch(workload)
        self.assertEqual(first["starts"][0]["start"], at("11:20"))
        self.assertEqual(first["starts"][2]["start"], at("12:20"))
        workload["jobs"].reverse()
        workload["maintenance"].reverse()
        self.assertEqual(first, dispatch(workload))

    def test_prior_host_requests_and_priority(self):
        panel = fixture(14)["inputs"]
        jobs = [dict(panel["jobs"][0], priority=0), dict(panel["jobs"][1], due_at=at("10:31"))]
        got = dispatch(dict(panel, jobs=jobs, hourly_cap=1, previous_starts=[at("09:32")]))
        self.assertEqual([s["id"] for s in got["starts"]], ["revision-002", "revision-001"])
        self.assertEqual([s["start"] for s in got["starts"]], [at("10:32"), at("11:32")])

    def test_rolling_limit_with_jitter(self):
        panel = fixture(14)["inputs"]
        got = dispatch(dict(panel, jitter_minutes=75, hourly_cap=7))
        times = [datetime.fromisoformat(s["start"]) for s in got["starts"]]
        self.assertEqual(len(times), 100)
        for first, eighth in zip(times, times[7:]):
            self.assertGreaterEqual((eighth - first).total_seconds(), 3600)

    def test_restart_survives_a_shared_maintenance_window(self):
        panel = fixture(16)["inputs"]
        panel["maintenance"] = [dict(start=at("09:59"), end=at("11:00"))]
        self.assertEqual([s["start"] for s in dispatch(panel)["starts"]],
                         [at("11:00"), at("11:01"), at("11:02")])

    def test_denial_and_impossible_windows(self):
        panel = fixture(16)["inputs"]
        denied = dispatch(dict(panel, hourly_cap=0))
        self.assertEqual(denied["starts"], [])
        self.assertEqual(len(denied["blocked"]), 3)
        for change in [dict(hourly_cap=-1), dict(previous_starts=[at("10:01")]),
                       dict(restart=dict(at=at("10:00"), spread_minutes=1)),
                       dict(jobs=panel["jobs"] * 2), dict(jitter_minutes=True)]:
            with self.assertRaises(ValueError):
                dispatch(dict(panel, **change))
