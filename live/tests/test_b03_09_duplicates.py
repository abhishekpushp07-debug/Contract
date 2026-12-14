"""B03.09: two confirmed copies stay duplicates and one uncertain match stays unresolved."""
import unittest

import _b03_2_support as support

support.arm()

from live.accounting import Book, Tally  # noqa: E402  (imported after the tripwire)


P1, P2 = "bihar-pwd/active/1", "bihar-pwd/active/2"
SCOPE = dict(issuer="PWD Patna", financial_year="2026-27")
ORIGINAL = support.row("2026_PWD_123456_1", "NIT-04/2026-27",
                       "Construction of boundary wall at Block office Saharsa", **SCOPE)
OTHER = support.row("2026_PWD_123457_1", "NIT-05/2026-27", "Repair of district hospital roof, Darbhanga",
                    **SCOPE)
# Copy 1 is the same row pushed onto the next page. Copy 2 is a cross-post
# under another portal's ID with the same issuer, reference and year.
CROSS_POST = support.row("BSBCCL-2026-0417", "NIT-04 / 2026-27",
                         "Construction of boundary wall, Block office, Saharsa", **SCOPE)
# Only the title resembles the original. No reference or ID confirms it.
TITLE_ONLY = support.row("2026_UDHD_7781_1", None, "Boundary wall construction at Block office, Saharsa")
FIRST = support.capture(P1, "rows", ORIGINAL, OTHER)
SECOND = support.capture(P2, "rows", ORIGINAL, CROSS_POST, TITLE_ONLY)
KINDS = {item["fingerprint"]: "invitation" for item in (ORIGINAL, OTHER, CROSS_POST, TITLE_ONLY)}


def build(captures=(FIRST, SECOND)):
    book = Book()
    for item in captures:
        book.capture(item)
    book.categorize({r["fingerprint"]: "invitation" for item in captures for r in item["rows"]})
    return book


class DuplicatesAndUnresolved(unittest.TestCase):
    def test_tripwire_fires(self):
        support.prove_tripwire(self)

    def test_confirmed_copies_and_uncertain_match_keep_distinct_dispositions(self):
        account = build().account()
        source = (P1, ORIGINAL["fingerprint"])
        self.assertEqual([(r.page, r.tender_id, r.disposition, r.reason, r.of) for r in account.rows], [
            (P1, "2026_PWD_123456_1", "accepted", None, None),
            (P1, "2026_PWD_123457_1", "accepted", None, None),
            (P2, "2026_PWD_123456_1", "duplicate", None, source),
            (P2, "BSBCCL-2026-0417", "duplicate", None, source),
            (P2, "2026_UDHD_7781_1", "unresolved", "uncertain_match", source)])
        self.assertEqual(account.totals, Tally(5, 2, 0, 2, 1, 0))
        self.assertEqual(account.reasons, (("unresolved", "uncertain_match", 1),))

    def test_malformed_year_on_a_copy_is_rejected_without_partial_write(self):
        book = build([FIRST])
        writes, before = book.writes, book.account().encode()
        split = dict(CROSS_POST, financial_year="2026-28")
        with self.assertRaisesRegex(ValueError, "Invalid financial year"):
            book.capture(support.capture(P2, "rows", ORIGINAL, split, TITLE_ONLY))
        self.assertEqual(book.writes, writes)
        self.assertEqual(book.account().encode(), before)

    def test_replay_is_byte_identical_without_duplicate_writes(self):
        book = build()
        writes, first = book.writes, book.account().encode()
        self.assertEqual([book.capture(item)["new"] for item in (FIRST, SECOND)], [0, 0])
        self.assertEqual(book.categorize(KINDS)["new"], 0)
        self.assertEqual(book.writes, writes)
        self.assertEqual(len(set(writes)), len(writes))
        self.assertEqual(book.account().encode(), first)
        self.assertEqual(build().account().encode(), first)


if __name__ == "__main__":
    unittest.main()
