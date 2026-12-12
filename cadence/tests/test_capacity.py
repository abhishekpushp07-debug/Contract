import unittest

from cadence.dispatch import headroom, volume
from cadence.fixtures import fixture
from cadence.proofs import corrupt, prove


class Capacity(unittest.TestCase):
    def test_forecast(self):
        prove(23)
        report = prove(24)
        immediate = corrupt(24, report["fixture"], report["decision"]["result"])["scenario"]
        self.assertEqual(immediate["hourly_cap"], 2)
        self.assertEqual(immediate["peak_hourly"], 4)
        self.assertEqual(immediate["max_queue_minutes"], 0)

    def test_excess_is_signed(self):
        result = headroom(dict(interval_minutes=15, capacity=30, demand=[30, 38]))
        self.assertEqual(result["headroom"], -8)

    def test_mixed_channels(self):
        args = fixture(24)["inputs"]
        args["factor"] = 3
        args["workload"]["jobs"][0]["channel"] = "listing"
        starts = volume(args)["scenario"]["starts"]
        self.assertEqual([s["channel"] for s in starts].count("listing"), 1)
        self.assertEqual([s["channel"] for s in starts].count("amendment"), 3)
        for bad in (1, 0, 2.0, 10**9):
            with self.assertRaises(ValueError):
                volume(dict(args, factor=bad))
