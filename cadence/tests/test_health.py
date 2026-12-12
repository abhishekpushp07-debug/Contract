import unittest

from cadence import simulate
from cadence.fixtures import at, fixture
from cadence.measure import timing
from cadence.proofs import prove


class Freshness(unittest.TestCase):
    def test_examples(self):
        for n in range(18, 23):
            with self.subTest(n=n):
                prove(n)

    def test_health_boundaries(self):
        src = fixture(19)
        src["inputs"].update(as_of=at("10:15"), publications=[at("09:16")])
        self.assertEqual(simulate(src)["result"]["activity"], "active")
        src["inputs"]["publications"] = [at("09:15")]
        self.assertEqual(simulate(src)["result"]["activity"], "idle")
        src["inputs"]["as_of"] = at("10:16")
        self.assertEqual(simulate(src)["result"]["alert"]["overdue_minutes"], 1)
        src["inputs"]["reads"] = []
        result = simulate(src)["result"]
        self.assertEqual(result["listing_health"], "stalled")
        self.assertIsNone(result["alert"]["reference"])
        self.assertIsNone(result["minutes_since_valid"])
        self.assertEqual(result["activity"], "unknown")

    def test_monotonic_read_ages(self):
        src = fixture(20)
        for minute in (46, 47, 58):
            src["inputs"]["as_of"] = at(f"10:{minute}")
            self.assertEqual(simulate(src)["result"]["minutes_since_valid"], minute)

    def test_timings(self):
        args = fixture(22)["inputs"]
        same = dict(args, started_at=at("10:00"), finished_at=at("10:00"))
        self.assertEqual(timing(same), dict(queue_minutes=0, fetch_minutes=0))
        for change in [dict(due_at=at("10:06")), dict(finished_at=at("10:03")),
                       dict(processed_at=at("10:04"))]:
            with self.assertRaises(ValueError):
                timing(dict(args, **change))
