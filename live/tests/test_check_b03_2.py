"""Group check B03-2: one unclassified row prevents a complete-page claim."""
import unittest

import _b03_2_support as support

support.arm()

from live.accounting import DISPOSITIONS, Book, Tally  # noqa: E402  (imported after the tripwire)


CAPTURES, KINDS, LEDGER = support.scan()
# The corrigendum on the first page, which is otherwise fully read and settled.
NOTICE = CAPTURES[0]["rows"][2]["fingerprint"]


def account(kinds):
    book = Book()
    for item in CAPTURES:
        book.capture(item)
    book.categorize(kinds)
    return book.account(LEDGER)


class UnclassifiedRowBlocksCompletePage(unittest.TestCase):
    def test_tripwire_fires(self):
        support.prove_tripwire(self)

    def test_one_unclassified_row_prevents_a_complete_page_claim(self):
        perfect = account(KINDS)
        self.assertEqual((perfect.pages[0].page, perfect.pages[0].complete), (support.PWD, True))
        for kind in ("unknown_review", None):
            with self.subTest(kind=kind):
                kinds = {**KINDS, NOTICE: kind} if kind else {k: v for k, v in KINDS.items() if k != NOTICE}
                result = account(kinds)
                page = result.pages[0]
                self.assertFalse(page.complete)
                self.assertEqual((page.coverage, page.counts), ("rows", Tally(3, 1, 1, 0, 0, 1)))
                self.assertEqual(result.pages[1:], perfect.pages[1:])
                self.assertEqual((result.rows[2].disposition, result.rows[2].reason),
                                 ("unclassified", kind or "awaiting_classification"))
                # Totals still reconcile: one exclusion became one unclassified row.
                self.assertEqual(result.totals, Tally(7, 2, 1, 1, 1, 2))
                for name in DISPOSITIONS:
                    self.assertEqual(getattr(result.totals, name),
                                     sum(r.disposition == name for r in result.rows), name)
                self.assertEqual(result.omissions, perfect.omissions)


if __name__ == "__main__":
    unittest.main()
