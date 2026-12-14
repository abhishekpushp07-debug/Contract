"""B02.18: a prequalification shortlist opens no EOI and no fresh financial bidding round."""
import unittest

from _b02_4_support import admitted, arm, check_tripwire, dump, item
from live.classify import classify


def setUpModule():
    arm(unittest.addModuleCleanup)


EOI = item("Expression of Interest for empanelment of architects for district hospital buildings",
           notice_type="EOI", reference="RWD3/EOI-05/2026-27")
SHORTLIST = item("List of pre-qualified bidders for construction of ROB at Km 12; financial bids "
                 "of short-listed firms will be opened on 12.05.2026",
                 notice_type="Pre-qualification", reference="RWD3/PQ-02/2026-27")
# Stage results: qualified or eligible bidders, evaluations and shortlists, in English and Hindi.
STAGE_RESULTS = {
    "Eligible bidders for construction of ROB at Km 12": "eligible bidders",
    "Qualified bidders - supply of 40 desktop computers": "qualified bidders",
    "Technically qualified firms for construction of ROB at Km 12": "technically qualified",
    "Evaluation of EOI for empanelment of architects": "evaluation of eoi",
    "Result of evaluation - housekeeping services at Community Health Centre":
        "result of evaluation",
    "Shortlist of consultants for preparation of DPR": "shortlist",
    "शॉर्टलिस्ट फर्मों की सूची - भवन निर्माण": "शॉर्टलिस्ट",
    "Qualified firms for construction of ROB at Km 12": "qualified firms",
    "Qualified agencies - housekeeping services at Community Health Centre": "qualified agencies",
    "Prequalified - construction of ROB at Km 12": "prequalified",
}
# The same stage results after an invitation cue: a person decides.
STAGE_STATUS = ("NIT 12 - Qualified agencies", "Tender for Road - Qualified firms", "NIT 12 Prequalified")
_UNSTATED = dict(submission="conflict_review", parent=None, reasons=["submission_unstated"])
EXPECTED_EOI = dict(_UNSTATED, kind="eoi", category="services",
                    evidence=["notice_type:eoi:eoi", "title:eoi:expression of interest"])
EXPECTED_SHORTLIST = dict(_UNSTATED, kind="prequalification_result", category="works",
                          evidence=["title:prequalification_result:list of pre-qualified bidders"])


class PrequalificationTests(unittest.TestCase):
    def test_network_is_unreachable(self):
        check_tripwire(self)

    def test_shortlist_opens_nothing_while_the_eoi_stays_open(self):
        register = {}
        self.assertEqual(EXPECTED_EOI, classify(EOI))
        self.assertEqual("added", admitted(register, EOI))  # Control: a genuine EOI is open.
        before = dump(register)
        self.assertEqual(EXPECTED_SHORTLIST, classify(SHORTLIST))
        self.assertEqual("excluded", admitted(register, SHORTLIST))
        self.assertEqual(before, dump(register))
        self.assertEqual(["eoi"], [entry["kind"] for entry in register.values()])

    def test_shortlist_relabelled_as_eoi_financial_round_never_opens(self):
        mutated = dict(SHORTLIST, notice_type="Expression of Interest",
                       title="EOI No. 4/2026-27: financial bids invited from short-listed "
                             "applicants for construction of ROB at Km 12")
        register = {}
        # Invitation wording beside a result cue is a conflict for a person, never an opening.
        self.assertEqual(dict(EXPECTED_SHORTLIST, kind="unknown_review",
                              reasons=["cue_conflict", "submission_unstated"], evidence=[
            "notice_type:eoi:expression of interest", "title:eoi:eoi",
            "title:invitation:bids invited",
            "title:prequalification_result:financial bids invited from short-listed"]),
            classify(mutated))
        self.assertEqual("excluded", admitted(register, mutated))
        self.assertEqual({}, register)

    def test_stage_results_open_nothing(self):
        register = {}
        for title, cue in STAGE_RESULTS.items():
            with self.subTest(title=title):
                notice = item(title, notice_type="Tender")
                decision = classify(notice)
                self.assertEqual(("prequalification_result", ["submission_unstated"]),
                                 (decision["kind"], decision["reasons"]))
                self.assertIn("title:prequalification_result:" + cue, decision["evidence"])
                self.assertEqual("excluded", admitted(register, notice))
        for title in STAGE_STATUS:
            with self.subTest(title=title):
                decision = classify(item(title))
                self.assertEqual(("unknown_review", ["cue_conflict", "submission_unstated"]),
                                 (decision["kind"], decision["reasons"]))
                self.assertEqual("excluded", admitted(register, item(title)))
        self.assertEqual({}, register)

    def test_replay_is_byte_identical_without_duplicate_writes(self):
        inputs = dump([EOI, SHORTLIST])
        register = {}
        first = [dump(classify(n)) for n in (EOI, SHORTLIST)]
        self.assertEqual(["added", "excluded"], [admitted(register, n) for n in (EOI, SHORTLIST)])
        written = dump(register)
        self.assertEqual(["duplicate", "excluded"], [admitted(register, n) for n in (EOI, SHORTLIST)])
        self.assertEqual(first, [dump(classify(n)) for n in (EOI, SHORTLIST)])
        self.assertEqual(written, dump(register))
        self.assertEqual(inputs, dump([EOI, SHORTLIST]))


if __name__ == "__main__":
    unittest.main()
