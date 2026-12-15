"""B04.08: a permitted change list selects only changed notices for detail fetches."""
import unittest

import _b04_2_support as s

s.arm()

from live.traffic import plan_detail_fetches  # noqa: E402  (imported after the tripwire)

KNOWN = {"n1": "v1", "n2": "v1", "n3": "v2", "n4": "v1"}
LISTED = {"n1": "v1", "n2": "v2", "n3": "v2", "n4": "v1", "n5": "v1"}  # n2 changed, n5 new
PERMITS = {"cppp": True, "gem": False}


class ChangeLists(s.Base):
    def test_only_changed_and_new_notices_are_fetched(self):
        self.assertEqual(plan_detail_fetches("cppp", PERMITS, LISTED, KNOWN),
                         dict(mode="change_list", requests=3, fetch=["n2", "n5"], skipped=["n1", "n3", "n4"]))

    def test_without_permission_each_known_notice_is_fetched_singly(self):
        self.assertEqual(plan_detail_fetches("gem", PERMITS, LISTED, KNOWN),
                         dict(mode="individual", requests=4, fetch=["n1", "n2", "n3", "n4"], skipped=[]))

    def test_replay_gives_the_same_plan_and_leaves_inputs_alone(self):
        known, listed = dict(KNOWN), dict(LISTED)
        first = plan_detail_fetches("cppp", PERMITS, listed, known)
        self.assertEqual(plan_detail_fetches("cppp", PERMITS, listed, known), first)
        self.assertEqual((known, listed), (KNOWN, LISTED))

    def test_a_mutated_permission_is_rejected(self):
        for source, permits in (("cppp", {"cppp": "yes"}), ("unknown", PERMITS)):
            with self.assertRaisesRegex(ValueError, "Unknown source or a permission"):
                plan_detail_fetches(source, permits, LISTED, KNOWN)
        with self.assertRaisesRegex(ValueError, "must each map"):
            plan_detail_fetches("cppp", PERMITS, ["n1"], KNOWN)


if __name__ == "__main__":
    unittest.main()
