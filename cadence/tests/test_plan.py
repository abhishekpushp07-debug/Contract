import unittest

from cadence.fixtures import at, fixture
from cadence.plan import plan, priority
from cadence.proofs import prove


class ChannelPlan(unittest.TestCase):
    def test_planning_examples(self):
        for n in range(9, 14):
            with self.subTest(n=n):
                prove(n)

    def test_watch_boundaries(self):
        watch = fixture(13)["inputs"]["watch"]
        self.assertEqual(priority(dict(watch, priority=17)), 17)
        self.assertEqual(priority(dict(watch, risk_confirmed=False)), 0)
        self.assertEqual(priority(dict(watch, as_of=watch["deadline"])), 0)
        self.assertEqual(priority(dict(watch, as_of=at("08:59"))), 0)
        self.assertEqual(priority(dict(watch, as_of=at("09:00"))), 8)
        with self.assertRaises(ValueError):
            priority(dict(watch, risk_confirmed=1))

    def test_channel_order_and_validation(self):
        channels = fixture(10)["inputs"]["channels"]
        channels["listing"] = dict(channels["detail"])
        self.assertEqual(plan(dict(channels=channels))["first_channel"], "detail")
        for bad in ({}, {"unknown": channels["listing"]},
                    {"listing": dict(channels["listing"], interval_minutes=0)}):
            with self.assertRaises(ValueError):
                plan(dict(channels=bad))
