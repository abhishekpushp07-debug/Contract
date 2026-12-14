"""Group check B02-4: an award letter must not appear as a fresh invitation."""
from dataclasses import dataclass
import unittest

from _b02_4_support import ISSUER, arm, check_tripwire, dump, item
from awards import reader
from cancellations import evidence
from live import classify as layer
from live.classify import OPEN, admit, classify, from_listing_row
from sector import notice as sector_notice
from state_portals import listings


def setUpModule():
    arm(unittest.addModuleCleanup)


AWARD_PHRASES = (
    "Letter of Award", "Letter of Acceptance (LoA) issued to M/s Example Builders",
    "LoA for construction of CC road at Ward 4", "LOA No. 12/2026-27 for supply of 40 laptops",
    "Award of contract for housekeeping services", "Notification of award",
    "Work order issued", "Work order issued to M/s Example Builders for repair of school building",
    "Supply order placed for steel", "Result of tender", "Result of tender for supply of cement",
    "Tender result", "Financial bid result", "Contract awarded to L1 bidder",
    "Successful bidder for repair of road", "Award", "Result",
    "कार्यादेश", "कार्यादेश जारी - नाली निर्माण", "कार्य आदेश जारी", "निविदा परिणाम",
    "निविदा परिणाम - सड़क निर्माण", "स्वीकृति पत्र", "आपूर्ति आदेश", "परिणाम",
    # Wording an earlier build missed.
    "Contract generated", "GeM contract generated", "PO issued to vendor",
    "Order placed on M/s ABC for supply of pipes", "Work Allotted to M/s X", "Allotment letter",
    "Contract Agreement signed with M/s X", "Agreement executed", "Tender Finalisation",
    "Rate contract for supply of cement concluded", "Technical bid opened", "Tender Decision",
    "आदेश जारी", "अनुबंध प्रदान",
)
NOTICE_TYPES = ("", "Tender", "NIT", "e-Tender", "Award", "Result", "निविदा", "EOI")
PREFIXES = ("", "NIT-11/2026-27: ", "e-Tender ", "Tenders are invited - ", "निविदा सूचना: ")


@dataclass(frozen=True)
class ListingRow:
    """The B02-3 listing row shape, restated here so this group needs no other group's module."""
    tender_id: str | None
    reference_number: str | None
    title: str
    detail: dict
    title_truncated: bool = False


ROW = dict(tender_id="2026_RWD3_123456_1", reference_number="RWD3/NIT-31/2026-27",
           title="NIT for construction of community hall at Ward 6",
           detail={"url": "https://tenders.example/nicgep/app?component=detail&id=123456"},
           title_truncated=False)
ROW_ITEM = dict(title="NIT for construction of community hall at Ward 6", reference="RWD3/NIT-31/2026-27",
                issuer=ISSUER, notice_type="Tender")


def flattened(text):
    """The same phrase after HTML flattening: entities, no-break spaces, capitals, soft hyphens."""
    return text.upper().replace(" ", "&nbsp;", 1).replace("O", "O\u00ad", 1)


class AwardLetterGroupCheck(unittest.TestCase):
    def test_network_is_unreachable(self):
        check_tripwire(self)

    def test_award_letters_never_classify_as_fresh_invitations(self):
        register = {}
        for phrase in AWARD_PHRASES:
            for notice_type in NOTICE_TYPES:
                for prefix in PREFIXES:
                    for title in (prefix + phrase, flattened(prefix + phrase)):
                        notice = item(title, notice_type=notice_type, reference="RWD3/NIT-11/2026-27")
                        with self.subTest(title=title, notice_type=notice_type):
                            self.assertNotIn(classify(notice)["kind"], OPEN)
                            self.assertEqual("excluded", admit(register, notice))
        self.assertEqual({}, register)

    def test_control_invitation_with_the_same_reference_is_admitted(self):
        register = {}
        notice = item("NIT-11/2026-27: construction of CC road at Ward 4", notice_type="Tender",
                      reference="RWD3/NIT-11/2026-27")
        self.assertEqual("invitation", classify(notice)["kind"])
        self.assertEqual("added", admit(register, notice))
        letter = dict(notice, title="Letter of Acceptance for construction of CC road at Ward 4")
        self.assertEqual("award", classify(letter)["kind"])
        self.assertEqual("excluded", admit(register, letter))
        # Quoting the NIT beside the award wording is a conflict for a person.
        quoted = dict(notice, title="Letter of Acceptance for NIT-11/2026-27: construction of CC road "
                                    "at Ward 4")
        self.assertEqual(("unknown_review", ["cue_conflict", "submission_unstated"]),
                         (classify(quoted)["kind"], classify(quoted)["reasons"]))
        self.assertEqual("excluded", admit(register, quoted))
        self.assertEqual(1, len(register))

    def test_listing_rows_become_items_without_raising(self):
        register = {}
        self.assertEqual(ROW_ITEM, from_listing_row(ROW, issuer=ISSUER, notice_type="Tender"))
        self.assertEqual(ROW_ITEM, from_listing_row(ListingRow(**ROW), ISSUER, "Tender"))
        self.assertEqual("added", admit(register, from_listing_row(ROW, ISSUER, "Tender")))
        unresolved = dict(ROW, tender_id=None, detail={"unresolved": True, "reason": "no_detail_link"})
        self.assertEqual(dict(title=ROW["title"], reference=ROW["reference_number"]),
                         from_listing_row(unresolved))
        for bad in (dict(ROW, page=2), dict(ROW, title_truncated="yes"), dict(ROW, detail="x"),
                    {k: v for k, v in ROW.items() if k != "title"}, "NIT for community hall"):
            with self.subTest(row=bad), self.assertRaises(ValueError):
                from_listing_row(bad)
        self.assertEqual(1, len(register))

    def test_truncated_title_goes_to_review_unwritten(self):
        register = {}
        row = dict(ROW, title="NIT for construction of community hall at Ward 6 (Letter of Accep",
                   title_truncated=True)
        notice = from_listing_row(row, ISSUER, "Tender")
        self.assertEqual(dict(ROW_ITEM, title=row["title"], title_truncated=True), notice)
        decision = classify(notice)
        self.assertEqual(("unknown_review", ["submission_unstated", "title_truncated"]),
                         (decision["kind"], decision["reasons"]))
        self.assertEqual("excluded", admit(register, notice))
        self.assertEqual({}, register)
        self.assertEqual(dump(notice), dump(from_listing_row(row, ISSUER, "Tender")))

    def test_borrowed_private_names_still_exist(self):
        # A rename in another package must fail here, loudly, not misclassify quietly.
        self.assertIs(layer.AWARD_LABELS, reader._KINDS)
        self.assertEqual("loa", reader._KINDS["Letter of acceptance"])
        self.assertIs(layer.order_wording, evidence._classify)
        self.assertEqual(("cancelled", "tender", None), evidence._classify("Cancel entire NIT"))
        self.assertIs(layer.TRANSACTIONS, sector_notice._CLASSES)
        self.assertEqual("auction", sector_notice._CLASSES["auction"])
        self.assertIs(layer.STAGES, sector_notice._STAGES)
        self.assertIn("award", sector_notice._STAGES.values())
        self.assertIs(layer.state_label, listings._category)
        self.assertEqual("lifecycle", listings._category("result of tender"))

    def test_replay_is_byte_identical(self):
        notices = [item(prefix + phrase, notice_type="Tender") for phrase in AWARD_PHRASES
                   for prefix in PREFIXES]
        inputs = dump(notices)
        first = [dump(classify(notice)) for notice in notices]
        self.assertEqual(first, [dump(classify(notice)) for notice in notices])
        self.assertEqual(inputs, dump(notices))


if __name__ == "__main__":
    unittest.main()
