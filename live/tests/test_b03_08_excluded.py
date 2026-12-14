"""B03.08: every row removed from invitation totals keeps its row and exclusion reason."""
import unittest

import _b03_2_support as support

support.arm()

from live.accounting import EXCLUDED, Book, Tally  # noqa: E402  (imported after the tripwire)


PAGE = "wb-eproc/archive/2"
ROWS = {
    "award": support.row("2026_WBPWD_301001_1", "WBPWD/NIT-14/2025-26",
                         "Award: construction of rural market shed, Bankura"),
    "auction_sale": support.row("2026_MSTC_301002_1", "MSTC/KOL/AUCTION/26-27/118",
                                "E-auction of condemned vehicles, Kolkata depot"),
    "prequalification_result": support.row("2026_WBSEDCL_301003_1", "WBSEDCL/PQ/2026-27/07",
                                           "Prequalification result: 33 kV substation, Siliguri"),
    "corrigendum": support.row("2026_KMC_301004_1", "KMC/NIT-21/2026-27/Corr-2",
                               "Corrigendum 2: drainage works, Ward 58"),
    "cancellation": support.row("2026_WBHIDCO_301005_1", "HIDCO/NIT-09/2026-27",
                                "Cancellation of tender: street lighting, New Town"),
    "invitation": support.row("2026_WBPWD_301006_1", "WBPWD/NIT-31/2026-27",
                              "Repair of PWD inspection bungalow, Purulia"),
}
CAPTURE = support.capture(PAGE, "rows", *ROWS.values())
KINDS = {item["fingerprint"]: kind for kind, item in ROWS.items()}


def build():
    book = Book()
    book.capture(CAPTURE)
    book.categorize(KINDS)
    return book


class ExcludedWithReasons(unittest.TestCase):
    def test_tripwire_fires(self):
        support.prove_tripwire(self)

    def test_each_exclusion_reconciles_to_its_row_and_reason(self):
        account = build().account()
        excluded = {(r.page, r.fingerprint): r.reason for r in account.rows if r.disposition == "excluded"}
        self.assertEqual(excluded, {(PAGE, ROWS[kind]["fingerprint"]): kind for kind in EXCLUDED})
        self.assertEqual(account.reasons, (("excluded", "auction_sale", 1), ("excluded", "award", 1),
                                           ("excluded", "cancellation", 1), ("excluded", "corrigendum", 1),
                                           ("excluded", "prequalification_result", 1)))
        self.assertEqual(account.totals, Tally(6, 1, 5, 0, 0, 0))
        self.assertEqual(sum(n for disposition, _, n in account.reasons if disposition == "excluded"),
                         account.totals.excluded)

    def test_relabelling_an_award_as_invitation_is_rejected(self):
        book = build()
        writes, before = book.writes, book.account().encode()
        with self.assertRaisesRegex(ValueError, "Conflicting classification"):
            book.categorize({ROWS["invitation"]["fingerprint"]: "invitation",
                             ROWS["award"]["fingerprint"]: "invitation"})
        self.assertEqual(book.writes, writes)
        account = book.account()
        self.assertEqual(account.encode(), before)
        self.assertEqual((account.rows[0].disposition, account.rows[0].reason), ("excluded", "award"))

    def test_replay_is_byte_identical_without_duplicate_writes(self):
        book = build()
        writes, first = book.writes, book.account().encode()
        self.assertEqual(book.capture(CAPTURE)["new"], 0)
        self.assertEqual(book.categorize(KINDS)["new"], 0)
        self.assertEqual(book.writes, writes)
        self.assertEqual(len(set(writes)), len(writes))
        self.assertEqual(book.account().encode(), first)
        self.assertEqual(build().account().encode(), first)


if __name__ == "__main__":
    unittest.main()
