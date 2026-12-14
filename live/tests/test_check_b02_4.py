"""Group check B02-4: an award letter must not appear as a fresh invitation."""
from dataclasses import dataclass
import unittest

from _b02_4_support import ISSUER, OBSERVED, OPEN_UNTIL, admitted, arm, check_tripwire, dump, item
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

# Every title from the second review, pinned to its decision: (kind, reasons) -> titles.
# Precision first: an award, closure, sale or stage word never opens a notice.
REVIEW_REPROS = {
    ("award", "submission_unstated"): (
        "Award of Contract for Construction of Road at XYZ", "AWARD OF CONTRACT: Supply of cement",
        "Notification of award - Supply of laptops", "Rate contract concluded for supply of cement",
        "Rate Contract for Supply of Cement - Finalised", "Karyadesh jari - Construction of road",
        "Karyadesh Construction of Road", "Work Order issued for Construction of Road",
        "Work Order No 45 for Repairs", "LOA issued to M/s ABC for Supply of Cement",
        "LOA - Repair of Road", "Letter of Acceptance - Construction of road", "AOC Supply of Pumps",
        "Contract awarded to M/s Example Constructions", "Tender awarded : Construction of Road",
        "Result of Tender: Supply of cement", "Tender Result - Road",
        "Tender Results Construction of Road", "कार्यादेश जारी - सड़क निर्माण",
        "निविदा का परिणाम - सड़क निर्माण", "निविदा परिणाम सड़क निर्माण", "ठेका आवंटित - सड़क निर्माण",
        "कार्य आदेश सड़क निर्माण", "स्वीकृति पत्र सड़क निर्माण",
        "कार्यादेश (Work Order) Construction of road",
        "Selected bidder: M/s XYZ for Construction of road", "L1 bidder: Supply of cement",
    ),
    ("cancellation", "submission_unstated"): (
        "Tender cancelled for Repair works", "Tender No. 5 Cancelled - Repairs of School",
        "निविदा निरस्त - सड़क निर्माण", "निविदा रद्द की गई",
        "Tender for Construction of Road - Cancelled", "Tender for Road - Closed",
        "Tender for Road - Closed/Cancelled", "Tender for Road - Terminated",
        "Tender for Road - Scrapped", "Tender for Road - Dropped", "Tender for Road - Abandoned",
        "Tender for Road - Tender withdrawn", "Tender for Road - Tender rejected",
        "Tender for Road - Rejected", "Tender for Road - Stayed", "Tender for Road - Annulled",
        "Tender for Road - Void", "Tender for Road - Revoked", "Tender for Road - Cancellation",
        "Tender for Road - रद्द", "Tender for Road - निविदा खारिज", "Tender for Road - अस्वीकृत",
        "NIT - Cancelled", "NIT 12 - Bid closed", "NIT 12 - Tender closed", "NIT 12 - Bid rejected",
        "निविदा निरस्तीकरण NIT 5", "NIT 5 निरस्त", "NIT 5 रद्द", "NIT 5 रद", "NIT 5 निविदा खारिज",
        "NIT 5 निविदा वापस", "NIT 5 निविदा समाप्त", "NIT 5 withdrawn", "NIT 5 Withdrawal",
        "NIT 5 Cancelled", "NIT 5 Cancelation", "NIT 5 Cancled", "NIT 5 Canceled", "NIT 5 Annulled",
        "NIT 5 Scrapped", "NIT 5 Dropped", "NIT 5 Closed", "NIT 5 Expired", "NIT 5 Inactive",
        "NIT 5 Archived",
    ),
    ("invitation", "submission_unstated"): (
        "Re-tender for Construction of Road", "Re-Tender: Repair of Building",
        "Re-tender Repairs of School Building",
        "Tenders are invited from eligible contractors for Construction of road",
        "Tenders are invited from registered bidders",
        "Applications are invited from eligible contractors for repair",
        "Bids invited for construction of road", "Invites tenders for construction of road",
        "Quotations are invited for supply of stationery", "Short term tender for supply of cement",
        "NIT 45/2026 Road", "Tender Notice No. 45 Road", "निविदा आमंत्रण - सड़क निर्माण",
        "ई निविदा सड़क निर्माण", "निविदा सूचना सड़क", "निविदाएं आमंत्रित सड़क",
    ),
    ("corrigendum", "parent_unmatched submission_unstated"): (
        "Corrigendum-2 to NIT No. 45 Construction of Road", "Corrigendum 2 to NIT 45",
        "Tender for Road - Date extended", "Tender for Road - Extension of last date",
        "Tender for Road - Postponed", "Tender for Road - स्थगित", "NIT 5 शुद्धिपत्र",
        "NIT 5 corrigendum", "NIT 5 Corrigendum-2", "NIT 5 Addendum", "NIT 5 Amendment",
        "NIT 5 date extended", "NIT 5 last date extension", "NIT 5 Revised", "NIT 5 Revised NIT",
        "NIT 5 Re-issued", "NIT 5 Reissue", "NIT 5 Reissued", "NIT 5 Re-published",
    ),
    ("unknown_review", "no_invitation_cue submission_unstated"): (
        "Selection of Agency for Construction of road", "Tender Document for Construction of Road",
        "निविदा सड़क निर्माण", "Construction of Road", "Tender", "Bid",
    ),
    ("auction_sale", "submission_unstated"): (
        "Highest bidder sale of scrap", "Sale to highest bidder of old vehicles",
        "Scrap disposal tender", "Auction of old furniture", "E-Auction of land",
    ),
    ("unknown_review", "cue_conflict submission_unstated"): (
        "Tender for Road - अनुबंध",  # Status suffix in round 2; अनुबंध is now an award word.
        "Tender for sale of scrap material", "Tender for Construction of Road - Award of work",
        "Tender for Construction of Road - Work Awarded", "Tender for Construction of Road - Awarded",
        "Tender for Road - Technical bid opened", "Tender for Road - Shortlisted firms",
        "Tender for Road - Qualified firms", "Tender for Road: Final Result",
        "Tender for Road: Result declared", "Tender for Road - Not awarded",
        "Tender for Road - Contract signed", "Tender for Road - Order placed",
        "Tender for Road - PO issued", "Tender for Road - Supply order",
        "Tender for Road - Purchase Order", "Tender for Road - Intent to award",
        "Tender for Road - Notice of Intent", "Tender for Road - Contract Award",
        "Tender for Road - Contract Awards", "Tender for Road - Award",
        "Tender for Road - Awarded to ABC", "Tender for Road - Contractor appointed",
        "Tender for Road - Negotiations with L1", "Tender for Road - Rate approved",
        "Tender for Road - Work allotted", "Tender for Road - Sold", "Tender for Road - Sold to ABC",
        "Tender for Road - Bid accepted", "Tender for Road - ठेका दिया गया",
        "Tender for Road - कार्य सौंपा गया", "NIT No 1 - Award", "Tender for Road \u2013 Awarded",
        "TENDER FOR ROAD \u2013 AWARDED", "Tender for Road - A\u200bwarded",
        "Tender for Road - Award\u00a0ed", "Tender for Road - Awa\u200brded",
        "Tender for Road !!! AWARDED !!!", "Tender for Road - Work\u00a0Order issued",
        "Tender for Road - W.O. issued", "Tender for Road - W/O issued",
        "Tender for Road - Work-order issued", "Tender for Road - Workorder",
        "Tender for Road - Order issued", "Tender for Road - Letter of Acceptance issued",
        "Tender for Road - Letter of Allotment", "Tender for Road - Award letter",
        "Tender for Road - LoA", "Tender for Road - L.O.A.", "Tender for Road - Letter of Intent",
        "Tender for Road - Work Awarded to", "Tender for Road - Work Allotted",
        "Tender for Road - Contract Executed", "Tender for Road - Contract Concluded",
        "NIT - Contract Agreement signed", "NIT - Award", "NIT Result", "NIT Result declared",
        "Tender for Road - declared successful", "Tender for Road - Winner",
        "Tender for Road - Winning bidder", "Tender for Road - Selected agency",
        "Tender for Road - Lowest bidder", "Tender for Road - Lowest bidder is ABC",
        "Tender for Road - L1 is ABC", "Tender for Road - Price bid opened",
        "Tender for Road - Financial bids opened", "Tender for Road - Technical evaluation",
        "Tender for Road - Pre-qualified", "Tender for Road - Qualified bidders list",
        "Tender for Road - Order Issued", "NIT 12 - Work allotted to M/s X",
        "NIT 12 - Contract given to M/s X", "NIT 12 - Work given to M/s X", "NIT 12 - Agency finalised",
        "NIT 12 - Agency selected", "NIT 12 - Vendor finalized", "NIT 12 - Firm appointed",
        "NIT 12 - Letter of Intent", "NIT 12 - LOI", "NIT 12 - L1 declared",
        "NIT 12 - Tender finalised", "NIT 12 - Not Awarded", "NIT 12 - Technically qualified firms",
        "NIT 12 - Qualified agencies", "NIT 12 - Pre-Qualification Result", "NIT 12 - Prequalified",
        "NIT 12 - Prequalified contractors list", "NIT 12 - EOI result", "NIT 12 - Sold",
        "NIT 12 - Sale", "NIT 12 - Sale to highest bidder", "NIT 12 - Highest bidder",
        "NIT for sale of trees", "NIT for sale of old furniture by tender", "Tender for sale of scrap",
        "सूचना निविदा परिणाम NIT 5", "कार्य आदेश जारी NIT 5", "NIT 5 कार्य सौंपा", "NIT 5 कार्यादेश",
        "NIT 5 वर्कऑर्डर", "NIT 5 वर्क ऑर्डर", "NIT 5 वर्क ऑर्डर जारी", "NIT 5 निविदा स्वीकृत",
        "NIT 5 अवार्ड", "NIT 5 एवार्ड", "NIT 5 अवार्ड ऑफ कॉन्ट्रैक्ट", "NIT 5 नीलामी", "NIT 5 बिक्री",
    ),
    ("unknown_review", "revenue_contract submission_unstated"): (
        "Tender for lease of shop", "Notice inviting tender for lease of shops",
        "NIT for disposal of old vehicles",
    ),
    ("invitation", ""): (
        "Sealed tenders are invited for supply of cement", "Online bids are invited for Road works",
        "E-Tender for repairs", "e-tender notice for Road Works", "ई-निविदा सड़क निर्माण",
    ),
    ("unknown_review", "status_suffix submission_unstated"): (
        "Tender for Road - Opened", "Tender for Road - Selection", "Tender for Road - Selected",
        "Tender for Road - Finalized", "Tender for Road - Finalised", "Tender for Road - Retendered",
        "Tender for Road - Agreement", "Tender for Road - Work started",
        "Tender for Road - Appointment of agency", "Tender for Road - Empanelled",
        "Tender for Road - Negotiation", "Tender for Road - Handover", "Tender for Road - Completion",
        "Tender for Road - Completion certificate", "Tender for Road - Payment",
        "Tender for Road - Rescheduled", "Tender for Road - Stay order",
        "Tender for Road - Court order", "Tender for Road - Scrap", "Tender for Road - Accepted",
        "Tender for Road - समाप्त", "Tender for Road - बंद",
        "Tender for Road - Concluded", "Tender for Road - Evaluation",
        "Tender for Road - Evaluation report", "Tender for Road - Qualified",
        "Tender for Road - List of bidders", "Tender for Road - Participating bidders",
        "Tender for Road - Bidders list", "Tender for Road - Bid summary",
        "Tender for Road - Summary of bids", "Tender for Road - Tabulation",
        "Tender for Road - Tender tabulation", "Tender for Road - Comparative", "NIT 12 - Retendered",
        "NIT 12 - Re-invited", "NIT 12 - Re-tender (2nd call)", "NIT 12 - Re-NIT",
        "NIT 12 - No bids received", "NIT 12 - No bidder", "NIT 12 - Single bid",
        "Notice Inviting Tender - Scrap",
    ),
    ("unknown_review", "submission_unstated veto_district_result veto_state_lifecycle"): (
        "Tender for Road: Results", "Tender for Road: Result", "Tender for Road (Result)",
        "NIT - Result",
    ),
    ("unknown_review", "conflicting_kinds submission_unstated"): (
        "Tender for Road - Closed without award",
    ),
    ("unknown_review", "ambiguous_cue submission_unstated"): (
        "Tender for Road - Financial bid opening", "Tender for Road - Bid opening summary",
    ),
    ("unknown_review", "cue_conflict"): (
        "e-Tender for Road: Work Order No. 5 dated 1-1-2026",
    ),
}

# Every title from the fourth review, pinned to its decision and checked with admit() and a
# closing time still ahead. Three "Tender for <noun>" titles still open: a word after the
# subject that is not a status word is read as part of the subject (accepted residual risk).
REVIEW4_REPROS = {
    ("invitation", "submission_unstated"): (
        "Tender for Road stands", "Tender for Road panel", "Tender for Road contract",
    ),
    ("cancellation", "submission_unstated"): (
        "Cancelled: NIT 5 for Road", "Tender for Road tender cancel", "Tender for Road cancel",
        "Tender for Road scrapped", "Tender for Road withdrawn", "Tender for Road dropped",
        "Tender for Road annulled", "Tender for Road expired", "Tender for Road closed",
        "Tender for Road void", "NIT 5 रद्द", "NIT 5 रद्द किया", "NIT 5 निरस्त", "NIT 5 cancel",
        "Tender for Road - Cancelled", "Tender for Road :: Cancelled", "Tender for Road / Cancelled",
        "Tender for Road, cancelled", "Tender for Road (cancelled)",
        "Tender for Road dropped due to low response", "Tender for Road bids rejected",
    ),
    ("corrigendum", "parent_unmatched submission_unstated"): (
        "Tender for Road postponed", "NIT 5 स्थगित",
    ),
    ("unknown_review", "ambiguous_cue submission_unstated"): (
        "Tender for Road technical bid opening",
    ),
    ("unknown_review", "cue_conflict submission_unstated"): (
        "NIT 5 L1", "NIT 5 award", "Tender for Road selected items awarded", "Award of NIT 5 for Road",
        "Tender for Road L-1 rates", "Tender for Road comparative statement",
        "Tender for Road shortlist", "Tender for Road shortlisting", "Tender for Road work order",
        "Tender for Road LOA", "Tender for Road LoI", "Tender for Road awarded to ABC",
        "NIT 5 कार्यादेश", "NIT 5 कार्य आदेश", "NIT 5 अवार्ड", "NIT 5 वर्क ऑर्डर",
        "Tender for Road gets awarded", "Tender for Road ab awarded", "Tender for Road Vendor selected",
        "Tender for Road contractor appointed", "Tender for Road contractor appointed ABC Ltd",
        "Tender for Road L1 ABC", "Tender for Road L1 Rs 5 Lakh", "Tender for Road Rs 5 Lakh awarded",
        "Tender for Road status: awarded", "Tender for Road PO issued",
        "Tender for Road purchase order", "Tender for Road work-order", "Tender for Road workorder",
        "Tender for Road rate contract finalised", "Tender for Road empanelled firms",
        "Tender for Road empanelment list", "Tender for Road agreement signed",
    ),
    ("unknown_review", "no_subject submission_unstated"): (
        "NIT 5 Road open",
    ),
    ("unknown_review", "status_participle submission_unstated"): (
        "NIT 5 rate fixed", "NIT 5 Road opened", "Suspended - Tender for Road",
        "Tender for Road retender", "Tender for Road re-tender", "Tender for Road extended",
        "Tender for Road deferred", "Tender for Road discarded", "Tender for Road accepted",
        "Tender for Road allotted", "Tender for Road allocated", "Tender for Road stopped",
        "Tender for Road completed", "Tender for Road finalised", "Tender for Road issued to",
        "Tender for Road no bids received", "Tender for Road single bid received",
        "Tender for Road not issued", "Tender for Road not floated", "Tender for Road signed",
    ),
    ("unknown_review", "status_suffix submission_unstated"): (
        "Tender for Road status: final", "Tender for Road - Suspended",
        "Tender for Road - Tender suspended",
    ),
    ("unknown_review", "status_word submission_unstated"): (
        "NIT 5 lowest", "NIT 5 finalisation", "NIT 5 finalization", "NIT 5 outcome", "NIT 5 सम्पन्न",
        "NIT 5 पूर्ण", "NIT 5 बंद", "Tender for Road scrap", "Tender for Road evaluation",
        "Tender for Road evaluation report", "Tender for Road close", "Tender for Road hold",
        "Tender for Road null", "Tender for Road in progress", "Tender for Road under evaluation",
        "Tender for Road under process", "Tender for Road done", "Tender for Road complete",
        "NIT 5 समाप्त", "NIT 5 आवंटित", "NIT 5 ठेकेदार चयनित", "Tender for Road no further action",
        "Tender for Road kept in abeyance", "Tender for Road abeyance", "Tender for Road wef",
        "Tender for Road done deal", "Tender for Road final", "Tender for Road final list",
        "Tender for Road list of bidders", "Tender for Road bidders list",
        "Tender for Road comparative", "Tender for Road status", "Tender for Road PO",
        "Tender for Road WO", "Tender for Road rate contract", "Tender for Road agreement",
        "Tender for Road supplier list",
    ),
    ("unknown_review", "submission_unstated veto_district_result"): (
        "NIT 5 परिणाम",
    ),
    ("unknown_review", "submission_unstated veto_district_result veto_state_lifecycle"): (
        "Tender for Road \u2013 result", "Tender for Road - Result",
    ),
}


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
                            self.assertEqual("excluded", admitted(register, notice))
        self.assertEqual({}, register)

    def test_control_invitation_with_the_same_reference_is_admitted(self):
        register = {}
        notice = item("NIT-11/2026-27: construction of CC road at Ward 4", notice_type="Tender",
                      reference="RWD3/NIT-11/2026-27")
        self.assertEqual("invitation", classify(notice)["kind"])
        self.assertEqual("added", admitted(register, notice))
        letter = dict(notice, title="Letter of Acceptance for construction of CC road at Ward 4")
        self.assertEqual("award", classify(letter)["kind"])
        self.assertEqual("excluded", admitted(register, letter))
        # Quoting the NIT beside the award wording is a conflict for a person.
        quoted = dict(notice, title="Letter of Acceptance for NIT-11/2026-27: construction of CC road "
                                    "at Ward 4")
        self.assertEqual(("unknown_review", ["cue_conflict", "submission_unstated"]),
                         (classify(quoted)["kind"], classify(quoted)["reasons"]))
        self.assertEqual("excluded", admitted(register, quoted))
        self.assertEqual(1, len(register))

    def test_listing_rows_become_items_without_raising(self):
        register = {}
        self.assertEqual(ROW_ITEM, from_listing_row(ROW, issuer=ISSUER, notice_type="Tender"))
        self.assertEqual(ROW_ITEM, from_listing_row(ListingRow(**ROW), ISSUER, "Tender"))
        # A listing row carries no closing time: it waits for its detail page, unwritten.
        self.assertEqual(dict(status="held", reasons=["no_open_deadline"]),
                         admit(register, from_listing_row(ROW, ISSUER, "Tender"), OBSERVED))
        self.assertEqual({}, register)
        self.assertEqual("added", admitted(register, from_listing_row(ROW, ISSUER, "Tender")))
        unresolved = dict(ROW, tender_id=None, detail={"unresolved": True, "reason": "no_detail_link"})
        self.assertEqual(dict(title=ROW["title"], reference=ROW["reference_number"]),
                         from_listing_row(unresolved))
        for bad in (dict(ROW, page=2), dict(ROW, title_truncated="yes"), dict(ROW, detail="x"),
                    {k: v for k, v in ROW.items() if k != "title"}, "NIT for community hall",
                    dict(ROW, title=""), dict(ROW, title="   "), dict(ROW, title=7), dict(ROW, title=None),
                    dict(ROW, title="NIT\x00 for hall")):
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
        self.assertEqual("excluded", admitted(register, notice))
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

    def test_every_review_repro_is_pinned(self):
        register, opened = {}, 0
        for (kind, reasons), titles in REVIEW_REPROS.items():
            for title in titles:
                with self.subTest(title=title):
                    decision = classify(item(title))
                    self.assertEqual((kind, reasons.split()), (decision["kind"], decision["reasons"]))
                    self.assertEqual("added" if kind in OPEN else "excluded", admitted(register, item(title)))
                    opened += kind in OPEN
        self.assertEqual((286, 21), (sum(map(len, REVIEW_REPROS.values())), opened))
        self.assertEqual(opened, len(register))

    def test_every_fourth_review_repro_is_pinned_and_checked_with_a_live_deadline(self):
        register, opened = {}, []
        for (kind, reasons), titles in REVIEW4_REPROS.items():
            for title in titles:
                with self.subTest(title=title):
                    notice = item(title, dates=dict(closing=OPEN_UNTIL))
                    decision = classify(notice)
                    self.assertEqual((kind, reasons.split()), (decision["kind"], decision["reasons"]))
                    status = admit(register, notice, OBSERVED)["status"]
                    self.assertEqual("added" if kind in OPEN else "excluded", status)
                    opened += [title] if status == "added" else []
        residual = ["Tender for Road stands", "Tender for Road panel", "Tender for Road contract"]
        self.assertEqual((124, residual), (sum(map(len, REVIEW4_REPROS.values())), opened))
        self.assertEqual(3, len(register))

    def test_replay_is_byte_identical(self):
        notices = [item(prefix + phrase, notice_type="Tender") for phrase in AWARD_PHRASES
                   for prefix in PREFIXES]
        inputs = dump(notices)
        first = [dump(classify(notice)) for notice in notices]
        self.assertEqual(first, [dump(classify(notice)) for notice in notices])
        self.assertEqual(inputs, dump(notices))


if __name__ == "__main__":
    unittest.main()
