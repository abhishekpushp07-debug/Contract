import unittest

from cadence import simulate
from cadence.exit_check import check_phase, scenario
from cadence.fixtures import at, fixture
from cadence.history import BrokenHistory, versions
from cadence.measure import band
from cadence.proofs import prove


class History(unittest.TestCase):
    def test_restore_and_reopen(self):
        result = prove(25)["decision"]["result"]
        restored = versions(dict(history=result["history"], pending=result["pending"], read="summer"))
        self.assertEqual(restored["active"], "return")
        self.assertEqual(restored["retrieved"]["intervals"]["listing"], 15)
        self.assertEqual(restored["pending"], fixture(25)["inputs"]["pending"])
        result["history"][2]["intervals"]["listing"] = 99
        with self.assertRaises(ValueError):
            versions(dict(history=result["history"], pending=[], read="return"))

    def test_unchained_or_reused_names(self):
        args = fixture(25)["inputs"]
        with self.assertRaises(ValueError):
            versions(dict(args, restore_as="summer"))
        args["history"][1]["previous"] = None
        with self.assertRaises(BrokenHistory):
            versions(args)

    def test_unknowns_do_not_bias_the_band(self):
        prove(26)
        missing = dict(id="missing", published="2026-06-01", visible_at=[at("10:05")])
        got = band(dict(observations=[missing]))
        self.assertIsNone(got["p50_minutes"])
        self.assertEqual(got["unknown"], 1)
        sample = [dict(id="known", published=at("10:08"), visible_at=[at("10:11")]), missing]
        got = band(dict(observations=sample))
        self.assertEqual(got["count"], 1)
        self.assertEqual(got["total"], 2)
        self.assertEqual(got["from_visible"], at("10:11"))
        self.assertEqual(got["p90_minutes"], 3)
        with self.assertRaises(ValueError):
            band(dict(observations=[missing, missing]))

    def test_exit_clock_and_limits(self):
        regular = check_phase()["decision"]["result"]
        self.assertEqual(len(regular["checks"]), 4)
        panel = scenario()
        panel["inputs"]["interval_minutes"] = 12
        with self.assertRaises(ValueError):
            simulate(panel)
        panel["inputs"].update(interval_minutes=20, previous_starts=[at("09:59")] * 4)
        slower = simulate(panel)["result"]
        self.assertEqual(len(slower["checks"]), 3)
        self.assertEqual(slower["checks"][0]["queue_minutes"], 59)
        self.assertEqual(slower["observations"], regular["observations"])
