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
# Two candidates whose references differ only in case, spacing or separators.
VARIANTS = {
    "case": ("NIT-1/2026-27", "nit-1/2026-27"),
    "spacing": ("NIT-1/2026-27", "NIT - 1 / 2026 - 27"),
    "separator": ("NIT-1/2026-27", "NIT_1.2026:27"),
    "unicode dash": ("NIT-1/2026-27", "NIT\u20111/2026\u201327"),
}


def deadlines(parents):
    return {parent["id"]: parent["deadline"] for parent in parents}


class CorrectionRoutingTests(unittest.TestCase):
    def test_network_is_unreachable(self):
        check_tripwire(self)

    def assertUnchanged(self, notice, status, reasons):
        """Route the notice and prove every candidate comes back byte-identical."""
        item_before, parents_before = dump(notice), dump(notice["parents"])
        routed = route_correction(notice)
        self.assertEqual((status, reasons), (routed["status"], routed["reasons"]))
        self.assertEqual(parents_before, dump(routed["parents"]))
        self.assertEqual(item_before, dump(notice))

    def test_ambiguous_parent_stays_pending_with_both_deadlines_unchanged(self):
        self.assertEqual(EXPECTED, classify(CORRECTION))
        self.assertUnchanged(CORRECTION, "pending", ["parent_ambiguous"])
        # Control: with one exact parent the same correction moves only that deadline.
        single = dict(CORRECTION, parents=[ROAD, SCHOOL])
        self.assertEqual(dict(status="resolved", parent="rwd3-nit-07-road"), classify(single)["parent"])
        routed = route_correction(single)
        self.assertEqual(("applied", []), (routed["status"], routed["reasons"]))
        self.assertEqual({"rwd3-nit-07-road": "2026-06-22T15:00",
                          "rwd3-nit-08-school": "2026-06-15T15:00"}, deadlines(routed["parents"]))
        self.assertEqual("2026-06-10T15:00", ROAD["deadline"])

    def test_reference_variants_never_pick_one_candidate(self):
        for name, (first, second) in VARIANTS.items():
            parents = [dict(ROAD, id="first", reference=first),
                       dict(DRAIN, id="second", reference=second)]
            notice = dict(CORRECTION, reference="NIT-1/2026-27", parents=parents)
            with self.subTest(variant=name):
                self.assertEqual(dict(status="pending", candidates=["first", "second"]),
                                 classify(notice)["parent"])
                self.assertUnchanged(notice, "pending", ["parent_ambiguous"])
                # Control: one candidate alone still resolves from either spelling.
                alone = dict(notice, reference=second, parents=parents[:1])
                self.assertEqual(dict(status="resolved", parent="first"), classify(alone)["parent"])

    def test_numbers_never_match_by_prefix(self):
        nit10 = dict(ROAD, id="nit-10", reference="NIT-10/2026-27")
        notice = dict(CORRECTION, reference="NIT-1/2026-27", parents=[nit10])
        self.assertEqual(dict(status="pending", candidates=[]), classify(notice)["parent"])
        self.assertUnchanged(notice, "pending", ["parent_unmatched"])
        nit1 = dict(DRAIN, id="nit-1", reference="NIT 1/2026-27")
        self.assertEqual(dict(status="resolved", parent="nit-1"),
                         classify(dict(notice, parents=[nit10, nit1]))["parent"])
        # Digit groups keep their boundary: NIT-1/2026-27 is not NIT-12/026-27.
        shifted = dict(DRAIN, id="nit-12", reference="NIT-12/026-27")
        self.assertUnchanged(dict(notice, parents=[shifted]), "pending", ["parent_unmatched"])

    def test_another_issuer_or_no_issuer_stays_pending(self):
        other = dict(ROAD, issuer="Executive Engineer, Building Division, Example District")
        notice = dict(CORRECTION, parents=[other, SCHOOL])
        self.assertEqual(dict(status="pending", candidates=["rwd3-nit-07-road"]),
                         classify(notice)["parent"])
        self.assertUnchanged(notice, "pending", ["parent_issuer_mismatch"])
        unsigned = {name: value for name, value in CORRECTION.items() if name != "issuer"}
        self.assertUnchanged(dict(unsigned, parents=[ROAD, SCHOOL]), "pending",
                             ["parent_issuer_unknown"])
        anonymous = {name: value for name, value in ROAD.items() if name != "issuer"}
        self.assertUnchanged(dict(CORRECTION, parents=[anonymous]), "pending",
                             ["parent_issuer_unknown"])

    def test_only_a_later_named_closing_time_moves_a_deadline(self):
        single = dict(CORRECTION, parents=[ROAD, SCHOOL])
        opening = dict(single, title="Corrigendum No. 3: revised opening date and time")
        self.assertUnchanged(opening, "unchanged", ["no_closing_change"])
        due = dict(single, title="Corrigendum No. 3: revised due date of opening")
        self.assertUnchanged(due, "unchanged", ["no_closing_change"])
        earlier = dict(single, dates=dict(published="2026-06-05", closing="2026-06-08T15:00"))
        self.assertUnchanged(earlier, "held", ["closing_earlier_than_current"])
        both = dict(single, title="Corrigendum No. 3: revised opening date and last date of "
                                  "submission")
        routed = route_correction(both)
        self.assertEqual("applied", routed["status"])
        self.assertEqual("2026-06-22T15:00", deadlines(routed["parents"])["rwd3-nit-07-road"])

    def test_unknown_references_deadlines_and_closing_times_are_held_not_guessed(self):
        # A placeholder reference matches nothing, even an identical placeholder.
        placeholder = dict(CORRECTION, reference="N/A", parents=[dict(ROAD, reference="N/A")])
        self.assertEqual(dict(status="pending", candidates=[]), classify(placeholder)["parent"])
        self.assertUnchanged(placeholder, "pending", ["parent_unmatched"])
        undated = {name: value for name, value in ROAD.items() if name != "deadline"}
        for parent in (undated, dict(ROAD, deadline="15/06/2026 3 PM")):
            with self.subTest(deadline=parent.get("deadline")):
                self.assertUnchanged(dict(CORRECTION, parents=[parent, SCHOOL]), "held",
                                     ["parent_deadline_unknown"])
        self.assertUnchanged(dict(CORRECTION, dates=dict(published="2026-06-05"), parents=[ROAD, SCHOOL]),
                             "held", ["closing_missing"])
        # A malformed closing time or a repeated candidate id is refused outright.
        with self.assertRaises(ValueError):
            route_correction(dict(CORRECTION, dates=dict(closing="22/06/2026"), parents=[ROAD, SCHOOL]))
        with self.assertRaises(ValueError):
            classify(dict(CORRECTION, parents=[ROAD, dict(DRAIN, id=ROAD["id"])]))

    def test_revision_words_are_corrections(self):
        for title in ("NIT 5 Revised", "NIT 5 Re-issued", "NIT 5 Reissue", "NIT 5 Reissued",
                      "NIT 5 Re-published", "NIT 5 last date extension"):
            with self.subTest(title=title):
                notice = {name: value for name, value in CORRECTION.items() if name != "notice_type"}
                decision = classify(dict(notice, title=title))
                self.assertEqual("corrigendum", decision["kind"])
                self.assertIn("title:corrigendum:" + title[6:].casefold(), decision["evidence"])

    def test_title_naming_one_candidate_cannot_break_the_tie(self):
        mutated = dict(CORRECTION, title="Corrigendum No. 2 for Construction of PCC road at Ward 4: "
                                         "extension of last date of submission")
        self.assertEqual(dict(EXPECTED, category="works"), classify(mutated))
        self.assertUnchanged(mutated, "pending", ["parent_ambiguous"])

    def test_replay_is_byte_identical_without_duplicate_writes(self):
        item_before = dump(CORRECTION)
        first, routed = dump(classify(CORRECTION)), dump(route_correction(CORRECTION))
        self.assertEqual(first, dump(classify(CORRECTION)))
        self.assertEqual(routed, dump(route_correction(CORRECTION)))
        # Replaying a resolved correction on its own output writes nothing more.
        single = dict(CORRECTION, parents=[ROAD, SCHOOL])
        once = route_correction(single)
        self.assertEqual(dump(once), dump(route_correction(dict(single, parents=once["parents"]))))
        self.assertEqual(item_before, dump(CORRECTION))


if __name__ == "__main__":
    unittest.main()
