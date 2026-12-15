"""B04.09: 22 h at 15 min = 88 checks, plus 2 h at 5 min = 24, is 112 checks; paging adds requests; over-budget
plans are flagged, never trimmed."""
import unittest

import _b04_2_support as s

s.arm()

from live.traffic import checks_in_final_day, plan_final_day  # noqa: E402  (imported after the tripwire)


class FinalDay(s.Base):
    def test_the_arithmetic_is_88_plus_24_is_112(self):
        self.assertEqual(checks_in_final_day(), dict(slow=88, fast=24, total=112))
        self.assertEqual(22 * 4, 88)
        self.assertEqual(2 * 12, 24)

    def test_a_plan_within_the_ceiling_and_one_over_it(self):
        self.assertEqual(plan_final_day(112, 1), dict(checks=112, requests=112, ceiling=112, over_budget=False,
                                                      excess=0))
        # two extra pages per check: 112 * 3 = 336 requests against 300; no check is dropped
        self.assertEqual(plan_final_day(300, 1, extra_pages=2),
                         dict(checks=112, requests=336, ceiling=300, over_budget=True, excess=36))
        self.assertEqual(plan_final_day(1000, 3)["requests"], 336)

    def test_replay_is_the_same_plan(self):
        self.assertEqual(plan_final_day(300, 2, 1), plan_final_day(300, 2, 1))
        self.assertEqual(plan_final_day(300, 2, 1)["checks"], 224)

    def test_a_mutated_interval_or_count_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "divide an hour"):
            checks_in_final_day(slow=700)
        with self.assertRaisesRegex(ValueError, "inside the day"):
            checks_in_final_day(fast_hours=24)
        with self.assertRaisesRegex(ValueError, "tender count"):
            plan_final_day(100, 0)


if __name__ == "__main__":
    unittest.main()
