from copy import deepcopy
import unittest

from cadence import simulate
from cadence.fixtures import at, fixture
from cadence.measure import frequency, refresh, visibility
from cadence.proofs import corrupt, prove, verify


class Observations(unittest.TestCase):
    def test_controlled_examples(self):
        for n in range(1, 5):
            with self.subTest(n=n):
                report = prove(n)
                src = deepcopy(report["fixture"])
                bad = corrupt(n, src, report["decision"]["result"])
                with self.assertRaises(AssertionError):
                    verify(n, bad)
                self.assertEqual(src, report["fixture"])
                if n == 1:
                    self.assertEqual(bad["native_minutes"], 20)
                if n == 2:
                    self.assertTrue(bad["permitted"])

    def test_tenant_scope(self):
        before = fixture(1)
        after = fixture(1)
        after["source"]["tenant"] = "inland"
        self.assertNotEqual(simulate(before)["source_key"], simulate(after)["source_key"])

    def test_native_gaps(self):
        times = [at(hm) for hm in ("00:40", "00:05", "00:10", "00:00")]
        self.assertEqual(refresh(dict(events=[dict(refreshed_at=t) for t in times])),
                         dict(intervals_minutes=[5, 5, 30], native_minutes=5))
        with self.assertRaises(ValueError):
            refresh(dict(events=[dict(refreshed_at=t) for t in times * 2]))

    def test_rolling_cap_and_boundaries(self):
        polls = [dict(due_at=at(t)) for t in ("10:10", "10:59", "11:10")]
        self.assertTrue(frequency(dict(polls=polls, hourly_cap=2))["permitted"])
        polls[2]["due_at"] = at("11:09")
        self.assertFalse(frequency(dict(polls=polls, hourly_cap=2))["permitted"])
        for cap in (False, -1, 5.0):
            with self.assertRaises(ValueError):
                frequency(dict(polls=polls, hourly_cap=cap))

    def test_missing_and_conflicting_times(self):
        day = dict(published="2026-06-01", visible_at=[])
        self.assertIsNone(visibility(day)["first_visible"])
        self.assertIsNone(visibility(dict(day, visible_at=[at("12:00")]))["publication_lag_minutes"])
        for bad in ("2026-06-01T09:00:00", "2026-06-01T09:00:00-00:00",
                    "2026-06-01T09:00:01Z", at("13:00")):
            with self.assertRaises(ValueError):
                visibility(dict(published=bad, visible_at=[at("12:00")]))
        offset = dict(published="2026-06-01T15:15:00+05:30", visible_at=[at("10:00")])
        self.assertEqual(visibility(offset)["publication_lag_minutes"], 15)
