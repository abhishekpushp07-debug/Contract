"""B02.19: a corrigendum with an ambiguous parent stays pending and changes no deadline."""
import unittest

from _b02_4_support import ISSUER, arm, check_tripwire, dump, item
from live.classify import classify, route_correction


def setUpModule():
    arm(unittest.addModuleCleanup)


# The issuer reused one NIT number for two works. A third notice is unrelated.
ROAD = dict(id="rwd3-nit-07-road", reference="RWD3/NIT-07/2026-27", issuer=ISSUER,
            title="Construction of PCC road at Ward 4", deadline="2026-06-10T15:00")
DRAIN = dict(id="rwd3-nit-07-drain", reference="RWD3/NIT-07/2026-27", issuer=ISSUER,
             title="Construction of drain at Ward 9", deadline="2026-06-12T15:00")
SCHOOL = dict(id="rwd3-nit-08-school", reference="RWD3/NIT-08/2026-27", issuer=ISSUER,
              title="Repair of primary school building", deadline="2026-06-15T15:00")
CORRECTION = item("Corrigendum No. 2: extension of last date of submission",
                  notice_type="Corrigendum", reference="RWD3/NIT-07/2026-27",
                  dates=dict(published="2026-06-05", closing="2026-06-22T15:00"),
                  parents=[ROAD, DRAIN, SCHOOL])
EXPECTED = dict(kind="corrigendum", category="unknown", submission="conflict_review",
                parent=dict(status="pending", candidates=["rwd3-nit-07-drain", "rwd3-nit-07-road"]),
                reasons=["parent_ambiguous", "submission_unstated"],
                evidence=["notice_type:corrigendum:corrigendum", "title:corrigendum:corrigendum",
                          "veto_district_revision", "veto_state_lifecycle"])


def deadlines(parents):
    return {parent["id"]: parent["deadline"] for parent in parents}


class CorrectionRoutingTests(unittest.TestCase):
    def test_network_is_unreachable(self):
        check_tripwire(self)

    def test_ambiguous_parent_stays_pending_with_both_deadlines_unchanged(self):
        item_before, parents_before = dump(CORRECTION), dump(CORRECTION["parents"])
        self.assertEqual(EXPECTED, classify(CORRECTION))
        routed = route_correction(CORRECTION)
        self.assertEqual(parents_before, dump(routed))
        self.assertEqual(item_before, dump(CORRECTION))
        self.assertEqual({"rwd3-nit-07-road": "2026-06-10T15:00", "rwd3-nit-07-drain": "2026-06-12T15:00",
                          "rwd3-nit-08-school": "2026-06-15T15:00"}, deadlines(routed))
        # Control: with one exact parent the same correction moves only that deadline.
        single = dict(CORRECTION, parents=[ROAD, SCHOOL])
        self.assertEqual(dict(status="resolved", parent="rwd3-nit-07-road"), classify(single)["parent"])
        self.assertEqual({"rwd3-nit-07-road": "2026-06-22T15:00",
                          "rwd3-nit-08-school": "2026-06-15T15:00"},
                         deadlines(route_correction(single)))
        self.assertEqual(item_before, dump(CORRECTION))

    def test_title_naming_one_candidate_cannot_break_the_tie(self):
        mutated = dict(CORRECTION, title="Corrigendum No. 2 for Construction of PCC road at Ward 4: "
                                         "extension of last date of submission")
        parents_before = dump(mutated["parents"])
        self.assertEqual(dict(EXPECTED, category="works"), classify(mutated))
        self.assertEqual(parents_before, dump(route_correction(mutated)))
        self.assertEqual(parents_before, dump(mutated["parents"]))

    def test_replay_is_byte_identical_without_duplicate_writes(self):
        item_before = dump(CORRECTION)
        first, routed = dump(classify(CORRECTION)), dump(route_correction(CORRECTION))
        self.assertEqual(first, dump(classify(CORRECTION)))
        self.assertEqual(routed, dump(route_correction(CORRECTION)))
        # Replaying a resolved correction on its own output writes nothing more.
        single = dict(CORRECTION, parents=[ROAD, SCHOOL])
        once = route_correction(single)
        self.assertEqual(dump(once), dump(route_correction(dict(single, parents=once))))
        self.assertEqual(item_before, dump(CORRECTION))


if __name__ == "__main__":
    unittest.main()
