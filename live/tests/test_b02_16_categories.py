"""B02.16: an award naming works, goods or services adds no invitation in any category."""
from collections import Counter
import unittest

from _b02_4_support import arm, check_tripwire, dump, item
from live.classify import admit, classify


def setUpModule():
    arm(unittest.addModuleCleanup)


INVITATIONS = {
    "works": item("NIT for construction of CC road from Ward 4 to Ward 9", notice_type="Tender",
                  reference="RWD3/NIT-11/2026-27"),
    "goods": item("Tender for supply of 40 desktop computers", notice_type="Tender",
                  reference="RWD3/NIT-12/2026-27"),
    "services": item("Tender for providing housekeeping services at Community Health Centre",
                     notice_type="Tender", reference="RWD3/NIT-13/2026-27"),
}
AWARDS = {
    "works": item("Letter of Acceptance for construction of CC road from Ward 4 to Ward 9",
                  notice_type="Award of Contract", reference="RWD3/NIT-11/2026-27"),
    "goods": item("Result of tender for supply of 40 desktop computers", notice_type="Tender Result",
                  reference="RWD3/NIT-12/2026-27"),
    "services": item("Work order issued for providing housekeeping services at Community Health "
                     "Centre", notice_type="Work Order", reference="RWD3/NIT-13/2026-27"),
}
_AWARD = dict(kind="award", submission="conflict_review", parent=None, reasons=["submission_unstated"])
EXPECTED = {
    "works": dict(_AWARD, category="works", evidence=[
        "notice_type:award:award of contract", "title:award:letter of acceptance",
        "veto_district_result", "veto_state_lifecycle"]),
    "goods": dict(_AWARD, category="goods", evidence=[
        "notice_type:award:tender result", "notice_type:invitation:tender",
        "title:award:result of tender", "title:invitation:tender",
        "veto_district_result", "veto_state_lifecycle"]),
    "services": dict(_AWARD, category="services", evidence=[
        "notice_type:award:work order", "title:award:work order"]),
}


def opened(register):
    return Counter(entry["category"] for entry in register.values() if entry["kind"] == "invitation")


class AwardCategoryTests(unittest.TestCase):
    def test_network_is_unreachable(self):
        check_tripwire(self)

    def test_award_in_each_category_adds_no_invitation(self):
        register = {}
        for category, notice in INVITATIONS.items():
            # Control: the same scopes as invitations do enter the register.
            self.assertEqual(category, classify(notice)["category"])
            self.assertEqual("added", admit(register, notice))
        before = dump(register)
        for category, award in AWARDS.items():
            with self.subTest(category=category):
                self.assertEqual(EXPECTED[category], classify(award))
                self.assertEqual("excluded", admit(register, award))
        self.assertEqual(before, dump(register))
        self.assertEqual(Counter(works=1, goods=1, services=1), opened(register))

    def test_conflicting_declared_category_leaves_award_unknown_and_unwritten(self):
        mutated = dict(AWARDS["works"], category="Goods")
        register = {}
        self.assertEqual(dict(EXPECTED["works"], category="unknown"), classify(mutated))
        self.assertEqual("excluded", admit(register, mutated))
        self.assertEqual({}, register)

    def test_replay_is_byte_identical_without_duplicate_writes(self):
        notices = [*INVITATIONS.values(), *AWARDS.values()]
        inputs = dump(notices)
        register = {}
        first = [dump(classify(notice)) for notice in notices]
        outcomes = [admit(register, notice) for notice in notices]
        written = dump(register)
        self.assertEqual(first, [dump(classify(notice)) for notice in notices])
        self.assertEqual(["duplicate"] * 3 + ["excluded"] * 3,
                         [admit(register, notice) for notice in notices])
        self.assertEqual(["added"] * 3 + ["excluded"] * 3, outcomes)
        self.assertEqual(written, dump(register))
        self.assertEqual(inputs, dump(notices))


if __name__ == "__main__":
    unittest.main()
