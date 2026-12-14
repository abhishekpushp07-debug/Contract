"""B03.10: dispositions reconcile to rows and ledger omissions stay outside the totals."""
from dataclasses import replace
import unittest

import _b03_2_support as support

support.arm()

from live.accounting import DISPOSITIONS, Book, Tally  # noqa: E402  (imported after the tripwire)


PWD, PWD_NEXT, RWD = support.PWD, support.PWD_NEXT, support.RWD
CAPTURES, KINDS, LEDGER = support.scan()


def build():
    book = Book()
    for item in CAPTURES:
        book.capture(item)
    book.categorize(KINDS)
    return book


class ReconcileWithLedger(unittest.TestCase):
    def test_tripwire_fires(self):
        support.prove_tripwire(self)

    def test_counts_reconcile_to_rows_and_omissions_are_listed_apart(self):
        book = build()
        account = book.account(LEDGER)
        self.assertEqual(support.outcomes(account), [
            (PWD, "2026_PWD_123456_1", "accepted", None),
            (PWD, "2026_PWD_120001_1", "excluded", "award"),
            (PWD, "2026_PWD_123499_1", "excluded", "corrigendum"),
            (PWD_NEXT, "2026_PWD_123456_1", "duplicate", None),
            (PWD_NEXT, "2026_UDHD_130007_1", "accepted", None),
            (PWD_NEXT, "2026_PWD_123470_1", "unclassified", "unknown_review"),
            (RWD, "2026_RWD_55012_1", "unresolved", "uncertain_match")])
        self.assertEqual(account.totals, Tally(7, 2, 2, 1, 1, 1))
        for name in DISPOSITIONS:
            self.assertEqual(getattr(account.totals, name),
                             sum(r.disposition == name for r in account.rows), name)
        self.assertEqual([(p.page, p.coverage, p.counts, p.complete) for p in account.pages], [
            (PWD, "rows", Tally(3, 1, 2, 0, 0, 0), True),
            (PWD_NEXT, "rows", Tally(3, 1, 0, 1, 0, 1), False),
            (RWD, "rows", Tally(1, 0, 0, 0, 1, 0), False)])
        self.assertEqual(account.reasons, (("excluded", "award", 1), ("excluded", "corrigendum", 1),
                                           ("unclassified", "unknown_review", 1),
                                           ("unresolved", "uncertain_match", 1)))
        self.assertEqual(account.omissions, ("NIT-09/2026-27", "WRD/EE/14/2026-27"))
        # The ledger changes only the omissions, never a row or a count.
        without = book.account()
        self.assertIsNone(without.omissions)
        self.assertEqual(replace(without, omissions=account.omissions), account)

    def test_counting_an_omission_as_a_row_is_rejected(self):
        book = build()
        writes, account = book.writes, book.account(LEDGER)
        before = account.encode()
        with self.assertRaisesRegex(ValueError, "does not reconcile"):
            replace(account, totals=Tally(8, 3, 2, 1, 1, 1))
        self.assertEqual(account.encode(), before)
        self.assertEqual(book.writes, writes)
        self.assertEqual(book.account(LEDGER).encode(), before)

    def test_ledger_references_match_rows_after_folding(self):
        book = build()
        ledger = ["nit-04/2026-27", "NIT 01 / 2026-27",
                  "NIT-\u0966\u096a/\u0968\u0966\u0968\u096c-\u0968\u096d",   # Devanagari digits
                  "NIT-4/2026-27", "NIT-09/2026-27"]
        account = book.account(ledger)
        # A leading zero is part of a register number, so NIT-4 is not NIT-04.
        self.assertEqual(account.omissions, ("NIT-09/2026-27", "NIT-4/2026-27"))
        with self.assertRaisesRegex(ValueError, "does not reconcile"):
            replace(account, omissions=("nit-04/2026-27",))
        # A reference that folds to no word is matched as written.
        wordless = Book()
        wordless.capture(support.capture(RWD, "rows", support.row("2026_RWD_55013_1", "\ufc5e", "Rural road")))
        self.assertEqual(wordless.account(["\ufc5e", "\ufc5f"]).omissions, ("\ufc5f",))

    def test_placeholder_ledger_reference_is_rejected(self):
        book = build()
        for placeholder in ("N/A", "Not available"):
            support.assert_rejected(self, book, "Placeholder ledger reference",
                                    lambda: book.account(["NIT-09/2026-27", placeholder]))

    def test_replay_is_byte_identical_without_duplicate_writes(self):
        book = build()
        writes, first = book.writes, book.account(LEDGER).encode()
        self.assertEqual([book.capture(item)["new"] for item in CAPTURES], [0, 0, 0, 0])
        self.assertEqual(book.categorize(KINDS)["new"], 0)
        self.assertEqual(book.writes, writes)
        self.assertEqual(len(set(writes)), len(writes))
        self.assertEqual(book.account(sorted(LEDGER, reverse=True)).encode(), first)
        self.assertEqual(build().account(LEDGER).encode(), first)


if __name__ == "__main__":
    unittest.main()
