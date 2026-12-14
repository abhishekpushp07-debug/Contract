"""B02.20: a sealed-envelope instruction survives web publication; conflicts trigger review."""
import unittest

from _b02_4_support import OBSERVED, OPEN_UNTIL, admitted, arm, check_tripwire, dump, item
from live.classify import admit, classify


def setUpModule():
    arm(unittest.addModuleCleanup)


ONLINE_WITH_EMD = item(
    "NIT for construction of drain at Ward 9", notice_type="e-Tender", reference="RWD3/NIT-21/2026-27",
    submission="Bids shall be submitted online on the e-procurement portal https://etenders.example. "
               "Hard copy of EMD and tender fee to be submitted in sealed envelope before 15:00 hrs.")
SEALED = item(
    "Tender for repair of Panchayat Bhawan at Ward 2", notice_type="Tender",
    reference="RWD3/NIT-22/2026-27",
    submission="The tender notice is published online on https://district.example and the "
               "e-procurement portal; tender documents can be downloaded online free of cost. Sealed "
               "tenders under the two-bid system must reach the office of the Executive Engineer by "
               "registered post.")
# The same instruction after HTML flattening: entities, no-break spaces and hyphens, soft
# hyphens, capitals, line breaks.
SEALED_FLATTENED = dict(SEALED, submission=(
    "The tender notice is published&nbsp;ONLINE on https://district.example and the "
    "e&#8209;procurement portal;\ntender documents can be downloaded on\u00adline free of cost.\n"
    "SEALED&nbsp;TENDERS under the two-bid system must reach the office of the Executive Engineer "
    "by\nregistered\u00a0post."))
SEALED_HINDI = item("नाली निर्माण हेतु निविदा सूचना", notice_type="निविदा", reference="RWD3/NIT-23/2026-27",
                    submission="निविदा वेबसाइट पर ऑनलाइन प्रकाशित है। निविदा मुहरबंद लिफाफे में पंजीकृत डाक द्वारा भेजें।")
MIXED_TYPE = item("Disposal of condemned vehicles", notice_type="Tender/Auction",
                  reference="RWD3/NIT-24/2026-27")
# An e-tender whose own statement says sealed tenders by post: the statement decides.
E_TENDER_BY_POST = item(
    "e-Tender for repair of Panchayat Bhawan at Ward 2", notice_type="e-Tender",
    reference="RWD3/NIT-25/2026-27",
    submission="Sealed tenders must reach the office of the Executive Engineer by registered post.")
_OPEN = dict(kind="invitation", category="works", parent=None, reasons=[])
EXPECTED_BOTH = dict(_OPEN, submission="both", evidence=[
    "title:invitation:nit", "submission:online:bid", "submission:sealed:ancillary"])
EXPECTED_SEALED = dict(_OPEN, submission="sealed", evidence=[
    "title:invitation:tender for", "submission:sealed:bid"])


class SubmissionModeTests(unittest.TestCase):
    def test_network_is_unreachable(self):
        check_tripwire(self)

    def test_sealed_instruction_survives_web_publication(self):
        self.assertEqual(EXPECTED_BOTH, classify(ONLINE_WITH_EMD))
        self.assertEqual(EXPECTED_SEALED, classify(SEALED))
        self.assertEqual(EXPECTED_SEALED, classify(SEALED_FLATTENED))
        self.assertEqual(dict(EXPECTED_SEALED, evidence=[
            "title:invitation:निविदा सूचना", "submission:sealed:bid"]),
            classify(SEALED_HINDI))
        mixed = classify(MIXED_TYPE)
        self.assertEqual(("unknown_review", ["ambiguous_notice_type", "submission_unstated"]),
                         (mixed["kind"], mixed["reasons"]))

    def test_explicit_statement_outweighs_a_title_cue(self):
        decision = classify(E_TENDER_BY_POST)
        self.assertEqual(("sealed", [], ["title:invitation:e-tender for", "submission:sealed:bid"]),
                         (decision["submission"], decision["reasons"], decision["evidence"]))
        # Control: without a statement the title cue is all there is.
        unstated = {name: value for name, value in E_TENDER_BY_POST.items() if name != "submission"}
        self.assertEqual("online", classify(unstated)["submission"])

    def test_bare_modes_are_read_and_unreadable_statements_are_held(self):
        for statement, mode in (("Physical", "sealed"), ("Manual", "sealed"), ("Offline", "sealed"),
                                ("Hard copy", "sealed"), ("Mode of submission: Manual", "sealed"),
                                ("ऑफलाइन", "sealed"), ("Online", "online")):
            with self.subTest(statement=statement):
                decision = classify(dict(E_TENDER_BY_POST, submission=statement))
                self.assertEqual((mode, []), (decision["submission"], decision["reasons"]))
        register = {}
        for statement in ("As per tender document", "Documents can be downloaded from the website."):
            with self.subTest(statement=statement):
                notice = dict(E_TENDER_BY_POST, submission=statement)
                decision = classify(notice)
                self.assertEqual(("conflict_review", ["submission_unrecognised"]),
                                 (decision["submission"], decision["reasons"]))
                self.assertEqual("held", admitted(register, notice))
        self.assertEqual({}, register)

    def test_same_notice_with_changed_attributes_is_held(self):
        register = {}
        self.assertEqual("added", admitted(register, SEALED))
        written = dump(register)
        # The same notice, its reference and issuer spelled differently: one key, same entry.
        respelled = dict(SEALED, reference="rwd3 / nit-22 / 2026-27", issuer=SEALED["issuer"].upper())
        self.assertEqual("duplicate", admitted(register, respelled))
        changed = dict(SEALED, submission="Bids shall be uploaded on the e-procurement portal.")
        self.assertEqual("online", classify(changed)["submission"])
        self.assertEqual("held", admitted(register, changed))
        self.assertEqual(written, dump(register))

    def test_same_reference_and_title_from_another_issuer_is_a_separate_entry(self):
        register = {}
        other = dict(SEALED, issuer="Executive Engineer, Building Division No. 1, Example District")
        unnamed = {name: value for name, value in SEALED.items() if name != "issuer"}
        self.assertEqual(["added", "added", "added"],
                         [admitted(register, n) for n in (SEALED, other, unnamed)])
        self.assertEqual(3, len(register))
        self.assertEqual(sorted(["", SEALED["issuer"].casefold(), other["issuer"].casefold()]),
                         sorted(entry["issuer"].casefold() for entry in register.values()))

    def test_register_must_be_a_mapping(self):
        for register in (None, [], "register"):
            with self.subTest(register=register), self.assertRaises(ValueError):
                admit(register, SEALED, OBSERVED)

    def test_only_a_live_closing_time_opens_the_register(self):
        register = {}
        live = dict(SEALED, dates=dict(published="2026-05-28", closing=OPEN_UNTIL))
        held = dict(status="held", reasons=["no_open_deadline"])
        # Missing, past, or not strictly later than the observation: held, unwritten.
        for dates in ({}, dict(published="2026-05-28"), dict(closing=""), dict(closing="2026-05-31T15:00"),
                      dict(closing=OBSERVED), dict(closing=OBSERVED + ":00")):
            with self.subTest(dates=dates):
                self.assertEqual(held, admit(register, dict(SEALED, dates=dates), OBSERVED))
        self.assertEqual(held, admit(register, live, "2026-06-30T15:00:01"))
        eoi = item("Expression of interest for empanelment of architects", reference="RWD3/EOI-3/2026-27")
        self.assertEqual(held, admit(register, eoi, OBSERVED))
        # A held submission and a missing deadline are reported together.
        conflict = dict(SEALED, submission=SEALED["submission"] + " Bids shall be submitted online only.")
        self.assertEqual(dict(status="held", reasons=["no_open_deadline", "submission_conflict"]),
                         admit(register, conflict, OBSERVED))
        self.assertEqual({}, register)
        # A malformed closing on an open item, or a malformed observation, is refused.
        for notice, observed in ((dict(SEALED, dates=dict(closing="30/06/2026 3 PM")), OBSERVED),
                                 (dict(SEALED, dates=dict(closing="2026-06-30")), OBSERVED),
                                 (dict(SEALED, dates=dict(closing="2026-06-31T15:00")), OBSERVED),
                                 (live, "2026-06-01T10:00Z"), (live, "2026-06-01"), (live, None)):
            with self.subTest(closing=notice.get("dates"), observed=observed), self.assertRaises(ValueError):
                admit(register, notice, observed)
        self.assertEqual({}, register)
        # Kinds that are never written are excluded whatever their dates say.
        award = item("Award of contract for repair of Panchayat Bhawan", dates=dict(closing="30/06/2026"))
        self.assertEqual(dict(status="excluded", reasons=["not_open"]), admit(register, award, OBSERVED))
        # Replay: one write, then duplicates, also after the deadline or without its dates.
        self.assertEqual(dict(status="added", reasons=[]), admit(register, live, OBSERVED))
        written, inputs = dump(register), dump(live)
        duplicate = dict(status="duplicate", reasons=[])
        for observed in (OBSERVED, "2026-06-30T14:59", "2026-07-01T09:00"):
            self.assertEqual(duplicate, admit(register, live, observed))
        self.assertEqual(duplicate, admit(register, dict(SEALED, dates={}), OBSERVED))
        self.assertEqual((written, inputs), (dump(register), dump(live)))
        changed = dict(live, submission="Bids shall be uploaded online.")
        self.assertEqual(dict(status="held", reasons=["changed_attributes"]),
                         admit(register, changed, OBSERVED))
        self.assertEqual(dict(status="held", reasons=["changed_attributes", "no_open_deadline"]),
                         admit(register, changed, "2026-07-01T09:00"))
        self.assertEqual(written, dump(register))

    def test_conflicting_submission_directions_trigger_review_unwritten(self):
        mutated = dict(SEALED, submission=SEALED["submission"] + " Bids shall be submitted online "
                                                                 "only; physical bids will not be accepted.")
        register = {}
        self.assertEqual(dict(EXPECTED_SEALED, submission="conflict_review",
                              reasons=["submission_conflict"], evidence=[
                                  "title:invitation:tender for", "submission:online:bid",
                                  "submission:sealed:bid", "submission:only_online:bid"]),
                         classify(mutated))
        self.assertEqual("held", admitted(register, mutated))
        self.assertEqual({}, register)

    def test_replay_is_byte_identical_without_duplicate_writes(self):
        notices = [ONLINE_WITH_EMD, SEALED, SEALED_FLATTENED]
        inputs = dump(notices)
        register = {}
        first = [dump(classify(n)) for n in notices]
        self.assertEqual(["added", "added", "duplicate"], [admitted(register, n) for n in notices])
        written = dump(register)
        self.assertEqual(["duplicate"] * 3, [admitted(register, n) for n in notices])
        self.assertEqual(first, [dump(classify(n)) for n in notices])
        self.assertEqual(written, dump(register))
        self.assertEqual(inputs, dump(notices))


if __name__ == "__main__":
    unittest.main()
