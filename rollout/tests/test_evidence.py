from datetime import date
from fractions import Fraction
import unittest

from rollout.evidence import assess, baseline, demand
from rollout.sample import measure


class Evidence(unittest.TestCase):
    def assess(self, **attrs):
        return assess(dict(cost=2, cadence_days=1, **attrs), dict(languages=["en", "hi"]), date(2026, 1, 30))

    def test_effort_and_change_risk(self):
        changes = [dict(id=str(i), date=f"2026-01-{i:02}") for i in (1, 8, 15, 22)]
        repairs = changes[:3] + [changes[0]]
        data, factor = self.assess(maintenance=dict(since="2026-01-01", repairs=repairs, changes=changes))
        self.assertEqual(data["maintenance"]["repair_frequency"], "3/30")
        self.assertEqual(data["effort"], 7)
        self.assertEqual(data["language_cost"], 2)
        self.assertEqual(factor, Fraction(30, 58 * 7))
        self.assertLess(factor, self.assess()[1])

    def test_unreviewed_and_future_windows(self):
        self.assertTrue(self.assess()[0]["access_review"])
        for args in (
            dict(archive=dict(start="2026-01-01", end="2026-01-31", citation="index")),
            dict(maintenance=dict(since="2026-01-31", repairs=[], changes=[])),
            dict(rights=dict(collect=True, mirror=1, citation="decision")),
        ):
            with self.subTest(args=args), self.assertRaises(ValueError):
                self.assess(**args)

    def test_request_ids_and_provenance(self):
        first = dict(id="r1", vertical="rail", citation="log 8")
        second = dict(first, id="r2", citation="log 9")
        result = demand([first, second, first])
        self.assertEqual(result["rail"]["count"], 2)
        self.assertEqual(result["rail"]["requests"][1]["citation"], "log 9")
        with self.assertRaises(ValueError):
            demand([first, dict(first, vertical="power")])

    def test_gap_comes_from_approved_buyers_only(self):
        targets = [dict(id="road", state="S", kind="state"), dict(id="city", state="S", kind="urban")]
        source = dict(id="feed", citation="export", buyers=["road"], notices=[dict(id="X", buyer="city")])
        self.assertEqual(baseline([source], targets)[3], targets[1:])

    def test_sector_share_uses_full_sample_and_buyer_reach_is_distinct(self):
        sample = [dict(id=str(i), sector="rail", buyer="agency") for i in range(4)]
        _, _, metrics = measure(sample * 2 + [dict(id="Z")])
        self.assertEqual(metrics["sector_percent"], {"rail": 80})
        self.assertEqual(metrics["buyer_reach"], 1)
