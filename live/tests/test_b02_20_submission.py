"""B02.20: a sealed-envelope instruction survives web publication; conflicts trigger review."""
import unittest

from _b02_4_support import arm, check_tripwire, dump, item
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
_OPEN = dict(kind="invitation", category="works", parent=None, reasons=[])
EXPECTED_BOTH = dict(_OPEN, submission="both", evidence=[
    "notice_type:invitation:e-tender", "title:invitation:nit", "submission:online:bid",
    "submission:sealed:ancillary"])
EXPECTED_SEALED = dict(_OPEN, submission="sealed", evidence=[
    "notice_type:invitation:tender", "title:invitation:tender", "submission:sealed:bid"])


class SubmissionModeTests(unittest.TestCase):
    def test_network_is_unreachable(self):
        check_tripwire(self)

    def test_sealed_instruction_survives_web_publication(self):
        self.assertEqual(EXPECTED_BOTH, classify(ONLINE_WITH_EMD))
        self.assertEqual(EXPECTED_SEALED, classify(SEALED))
        self.assertEqual(EXPECTED_SEALED, classify(SEALED_FLATTENED))
        self.assertEqual(dict(EXPECTED_SEALED, evidence=[
            "notice_type:invitation:निविदा", "title:invitation:निविदा", "submission:sealed:bid"]),
            classify(SEALED_HINDI))
        mixed = classify(MIXED_TYPE)
        self.assertEqual(("unknown_review", ["ambiguous_notice_type", "submission_unstated"]),
                         (mixed["kind"], mixed["reasons"]))

    def test_conflicting_submission_directions_trigger_review_unwritten(self):
        mutated = dict(SEALED, submission=SEALED["submission"] + " Bids shall be submitted online "
                                                                 "only; physical bids will not be accepted.")
        register = {}
        self.assertEqual(dict(EXPECTED_SEALED, submission="conflict_review",
                              reasons=["submission_conflict"], evidence=[
                                  "notice_type:invitation:tender", "title:invitation:tender",
                                  "submission:online:bid", "submission:sealed:bid",
                                  "submission:only_online:bid"]), classify(mutated))
        self.assertEqual("held", admit(register, mutated))
        self.assertEqual({}, register)

    def test_replay_is_byte_identical_without_duplicate_writes(self):
        notices = [ONLINE_WITH_EMD, SEALED, SEALED_FLATTENED]
        inputs = dump(notices)
        register = {}
        first = [dump(classify(n)) for n in notices]
        self.assertEqual(["added", "added", "duplicate"], [admit(register, n) for n in notices])
        written = dump(register)
        self.assertEqual(["duplicate"] * 3, [admit(register, n) for n in notices])
        self.assertEqual(first, [dump(classify(n)) for n in notices])
        self.assertEqual(written, dump(register))
        self.assertEqual(inputs, dump(notices))


if __name__ == "__main__":
    unittest.main()
