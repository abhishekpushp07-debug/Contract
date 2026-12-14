"""B02.17: a sale to the highest bidder stays outside the buyer's purchase register."""
import unittest

from _b02_4_support import admitted, arm, check_tripwire, dump, item
from live.classify import classify


def setUpModule():
    arm(unittest.addModuleCleanup)


PURCHASE = item("Tender for supply of 40 desktop computers", notice_type="Tender",
                reference="RWD3/NIT-12/2026-27")
SALE = item("Sale of scrap by e-auction to the highest (H1) bidder", notice_type="e-Auction",
            reference="RWD3/AUC-03/2026-27")
REVERSE = item("Reverse auction for supply of 40 desktop computers", notice_type="Bid",
               reference="RWD3/RA-04/2026-27")
# Revenue earners: a sale only with explicit sale or highest-bid wording, otherwise a person decides.
REVENUE = {
    "Lease of shops in market complex": ("unknown_review", ["revenue_contract"]),
    "Tender for lease of shops in market complex": ("unknown_review", ["revenue_contract"]),
    "Letting out of community hall for marriage functions": ("unknown_review", ["revenue_contract"]),
    "Licence of parking lot at bus stand": ("unknown_review", ["revenue_contract"]),
    "Disposal of condemned vehicles": ("unknown_review", ["revenue_contract"]),
    "तालाब का पट्टा": ("unknown_review", ["revenue_contract"]),
    "Settlement of fishery rights to the highest bidder": ("auction_sale", []),
    "Open bid for sale of old furniture": ("auction_sale", []),
    "Scrap disposal tender": ("auction_sale", []),
    "Collection of toll at Example river bridge": ("unknown_review", ["revenue_contract"]),
    "Parking fee collection at District Hospital": ("unknown_review", ["revenue_contract"]),
    "Allotment of shops in market complex": ("unknown_review", ["revenue_contract"]),
    "Allotment of space for ATM at Collectorate": ("unknown_review", ["revenue_contract"]),
    "पार्किंग शुल्क वसूली - बस स्टैंड": ("unknown_review", ["revenue_contract"]),
}
# Sale words after or beside an invitation: a person decides, nothing is written.
SALE_STATUS = ("NIT 12 - Sold", "NIT 12 Sale", "Tender for Road - Sold to ABC", "NIT 12 - Sale to highest bidder")
EXPECTED = dict(kind="auction_sale", category="unknown", submission="conflict_review", parent=None,
                reasons=["submission_unstated"],
                evidence=["notice_type:auction_sale:e-auction", "title:auction_sale:sale of scrap",
                          "veto_district_disposal", "veto_state_outside_scope"])


class AuctionTests(unittest.TestCase):
    def test_network_is_unreachable(self):
        check_tripwire(self)

    def test_sale_to_highest_bidder_stays_outside_purchase_register(self):
        register = {}
        self.assertEqual("added", admitted(register, PURCHASE))  # Control: a purchase is written.
        before = dump(register)
        self.assertEqual(EXPECTED, classify(SALE))
        self.assertEqual("excluded", admitted(register, SALE))
        # A reverse auction buys. It is neither a sale nor a fresh invitation.
        reverse = classify(REVERSE)
        # The reverse-auction phrase is read once, as a review cue, never again as a sale.
        self.assertEqual(("unknown_review", ["ambiguous_cue", "submission_unstated"],
                          ["title:review:reverse auction", "veto_district_disposal"]),
                         (reverse["kind"], reverse["reasons"], reverse["evidence"]))
        self.assertEqual("excluded", admitted(register, REVERSE))
        self.assertEqual(before, dump(register))
        self.assertEqual(["invitation"], [entry["kind"] for entry in register.values()])

    def test_leases_licences_and_disposals_never_open_a_purchase(self):
        register = {}
        for title, (kind, reasons) in REVENUE.items():
            with self.subTest(title=title):
                notice = item(title, notice_type="Tender")
                decision = classify(notice)
                self.assertEqual((kind, reasons + ["submission_unstated"]),
                                 (decision["kind"], decision["reasons"]))
                self.assertEqual("excluded", admitted(register, notice))
        for title in SALE_STATUS:
            with self.subTest(title=title):
                decision = classify(item(title))
                self.assertEqual(("unknown_review", ["cue_conflict", "submission_unstated"]),
                                 (decision["kind"], decision["reasons"]))
                self.assertEqual("excluded", admitted(register, item(title)))
        # Selling tender documents sells nothing.
        documents = item("NIT for construction of drain; sale of tender documents from 01.06.2026")
        self.assertEqual("invitation", classify(documents)["kind"])
        self.assertEqual({}, register)

    def test_purchase_label_on_a_sale_goes_to_review_unwritten(self):
        mutated = dict(SALE, notice_type="Purchase Tender")
        register = {}
        self.assertEqual(dict(EXPECTED, kind="unknown_review",
                              reasons=["sale_with_purchase_scope", "submission_unstated"],
                              evidence=["title:auction_sale:sale of scrap",
                                        "veto_district_disposal", "veto_state_outside_scope"]),
                         classify(mutated))
        self.assertEqual("excluded", admitted(register, mutated))
        self.assertEqual({}, register)

    def test_replay_is_byte_identical_without_duplicate_writes(self):
        inputs = dump([PURCHASE, SALE])
        register = {}
        first = dump(classify(SALE))
        self.assertEqual(["added", "excluded"], [admitted(register, n) for n in (PURCHASE, SALE)])
        written = dump(register)
        self.assertEqual(["duplicate", "excluded"], [admitted(register, n) for n in (PURCHASE, SALE)])
        self.assertEqual(first, dump(classify(SALE)))
        self.assertEqual(written, dump(register))
        self.assertEqual(inputs, dump([PURCHASE, SALE]))


if __name__ == "__main__":
    unittest.main()
