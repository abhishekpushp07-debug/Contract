"""B02.17: a sale to the highest bidder stays outside the buyer's purchase register."""
import unittest

from _b02_4_support import arm, check_tripwire, dump, item
from live.classify import admit, classify


def setUpModule():
    arm(unittest.addModuleCleanup)


PURCHASE = item("Tender for supply of 40 desktop computers", notice_type="Tender",
                reference="RWD3/NIT-12/2026-27")
SALE = item("Sale of scrap by e-auction to the highest (H1) bidder", notice_type="e-Auction",
            reference="RWD3/AUC-03/2026-27")
REVERSE = item("Reverse auction for supply of 40 desktop computers", notice_type="Bid",
               reference="RWD3/RA-04/2026-27")
EXPECTED = dict(kind="auction_sale", category="unknown", submission="conflict_review", parent=None,
                reasons=["submission_unstated"],
                evidence=["notice_type:auction_sale:e-auction", "title:auction_sale:sale of scrap",
                          "veto_district_disposal", "veto_state_outside_scope"])


class AuctionTests(unittest.TestCase):
    def test_network_is_unreachable(self):
        check_tripwire(self)

    def test_sale_to_highest_bidder_stays_outside_purchase_register(self):
        register = {}
        self.assertEqual("added", admit(register, PURCHASE))  # Control: a purchase is written.
        before = dump(register)
        self.assertEqual(EXPECTED, classify(SALE))
        self.assertEqual("excluded", admit(register, SALE))
        # A reverse auction buys. It is neither a sale nor a fresh invitation.
        reverse = classify(REVERSE)
        self.assertEqual(("unknown_review", ["ambiguous_cue", "submission_unstated"]),
                         (reverse["kind"], reverse["reasons"]))
        self.assertEqual("excluded", admit(register, REVERSE))
        self.assertEqual(before, dump(register))
        self.assertEqual(["invitation"], [entry["kind"] for entry in register.values()])

    def test_purchase_label_on_a_sale_goes_to_review_unwritten(self):
        mutated = dict(SALE, notice_type="Purchase Tender")
        register = {}
        self.assertEqual(dict(EXPECTED, kind="unknown_review",
                              reasons=["sale_with_purchase_scope", "submission_unstated"],
                              evidence=["notice_type:invitation:tender",
                                        "title:auction_sale:sale of scrap",
                                        "veto_district_disposal", "veto_state_outside_scope"]),
                         classify(mutated))
        self.assertEqual("excluded", admit(register, mutated))
        self.assertEqual({}, register)

    def test_replay_is_byte_identical_without_duplicate_writes(self):
        inputs = dump([PURCHASE, SALE])
        register = {}
        first = dump(classify(SALE))
        self.assertEqual(["added", "excluded"], [admit(register, n) for n in (PURCHASE, SALE)])
        written = dump(register)
        self.assertEqual(["duplicate", "excluded"], [admit(register, n) for n in (PURCHASE, SALE)])
        self.assertEqual(first, dump(classify(SALE)))
        self.assertEqual(written, dump(register))
        self.assertEqual(inputs, dump([PURCHASE, SALE]))


if __name__ == "__main__":
    unittest.main()
