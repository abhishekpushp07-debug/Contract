"""B03.09: two confirmed copies stay duplicates and one uncertain match stays unresolved."""
import time
import unittest

import _b03_2_support as support

support.arm()

from identity.model import _UNKNOWN, _compact, _words, comparison  # noqa: E402
from live.accounting import MAX_CAPTURE, MAX_ROWS, Book, Tally, _similar  # noqa: E402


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


T1, T2, T3 = "2026_PWD_123456_1", "2026_PWD_123457_1", "2026_PWD_123460_1"
WALL = "Construction of boundary wall at Block office Saharsa"
ALSO_WALL = "Boundary wall construction at Block office, Saharsa"   # 7 of 8 words shared
ROOF = "Repair of district hospital roof, Darbhanga"
ACCEPT = ("accepted", None, None)


def tender(tender_id, reference_number, title, issuer="PWD Patna", financial_year="2026-27"):
    return support.row(tender_id, reference_number, title, issuer=issuer, financial_year=financial_year)


def bare(tender_id, title):
    return tender(tender_id, None, title, None, None)


def judge(*items):
    """Account invitation rows, each on its own page in this order. Gives each
    row's disposition, reason and the position of the row it points to."""
    book, keys = Book(), []
    for n, item in enumerate(items, 1):
        book.capture(support.capture(f"bihar-pwd/active/{n}", "rows", item))
        keys.append((f"bihar-pwd/active/{n}", item["fingerprint"]))
    book.categorize({item["fingerprint"]: "invitation" for item in items})
    return [(r.disposition, r.reason, r.of and keys.index(r.of)) for r in book.account().rows]


def copy_of(n):
    return "duplicate", None, n


def doubt(n, reason="uncertain_match"):
    return "unresolved", reason, n


class MatchingRules(unittest.TestCase):
    """Each rule that confirms, separates or doubts a match, on a few rows."""

    def test_same_tender_id_confirms_a_copy_without_other_facts(self):
        self.assertEqual(judge(tender(T1, "NIT-04/2026-27", WALL), bare(T1, ROOF)), [ACCEPT, copy_of(0)])

    def test_same_tender_id_with_another_reference_issuer_or_year_is_a_conflict(self):
        first = tender(T1, "NIT-04/2026-27", WALL)
        for other in (tender(T1, "NIT-05/2026-27", WALL), tender(T1, "NIT-04/2026-27", WALL, "RWD Gaya"),
                      tender(T1, "NIT-04/2026-27", WALL, financial_year="2025-26")):
            self.assertEqual(judge(first, other), [ACCEPT, doubt(0, "identity_conflict")])

    def test_shared_reference_without_issuer_or_year_stays_uncertain(self):
        full = tender(T1, "NIT-04/2026-27", WALL)
        for partial in (tender(T2, "NIT-04/2026-27", ROOF, None), tender(T2, "NIT-04/2026-27", ROOF, "N/A"),
                        tender(T2, "NIT-04/2026-27", ROOF, financial_year=None)):
            self.assertEqual(judge(full, partial), [ACCEPT, doubt(0)])
            self.assertEqual(judge(partial, full), [ACCEPT, doubt(0)])

    def test_another_year_is_a_new_tender_and_another_issuer_a_collision(self):
        first = tender(T1, "NIT-04/2026-27", WALL)
        self.assertEqual(judge(first, tender(T2, "NIT-04/2026-27", WALL, financial_year="2025-26")),
                         [ACCEPT, ACCEPT])
        self.assertEqual(judge(first, tender(T2, "NIT-04/2026-27", WALL, "RWD Gaya")), [ACCEPT, doubt(0)])
        # A copy without its issuer is still its accepted row, which another year never matches.
        self.assertEqual(judge(first, tender(T1, "NIT-04/2026-27", ROOF, None),
                               tender(T2, "NIT-04/2026-27", WALL, financial_year="2025-26")),
                         [ACCEPT, copy_of(0), ACCEPT])

    def test_tender_id_and_scope_naming_two_rows_is_ambiguous(self):
        self.assertEqual(judge(bare(T1, WALL), tender(T2, "NIT-04/2026-27", ROOF),
                               tender(T1, "NIT-04/2026-27", "Supply of desks, Madhubani")),
                         [ACCEPT, ACCEPT, doubt(0, "ambiguous_match")])

    def test_copies_lend_their_identity_to_later_rows(self):
        # T2 is known only through its copy of T1's row.
        self.assertEqual(judge(tender(T1, "NIT-04/2026-27", WALL), tender(T2, "NIT-04/2026-27", ALSO_WALL),
                               bare(T2, ROOF)), [ACCEPT, copy_of(0), copy_of(0)])
        # The year is known only through a copy that T1's ID confirmed.
        self.assertEqual(judge(tender(T1, "NIT-04/2026-27", WALL, financial_year=None),
                               tender(T1, "NIT-04/2026-27", WALL), tender(T3, "NIT-04/2026-27", ROOF)),
                         [ACCEPT, copy_of(0), copy_of(0)])

    def test_titles_are_compared_only_where_a_reference_is_missing(self):
        wall = tender(T1, "NIT-04/2026-27", WALL)
        self.assertEqual(judge(wall, tender(T2, "NIT-05/2026-27", ALSO_WALL)), [ACCEPT, ACCEPT])
        self.assertEqual(judge(wall, bare(T2, ALSO_WALL)), [ACCEPT, doubt(0)])
        self.assertEqual(judge(bare(T2, ALSO_WALL), wall), [ACCEPT, doubt(0)])

    def test_titles_match_at_two_thirds_of_their_words(self):
        # Four shared of six words in all is a match. Three of five is not.
        self.assertEqual(judge(bare(T1, "Desilting of Kamla canal near Jhanjharpur"),
                               bare(T2, "Desilting of Kamla canal")), [ACCEPT, doubt(0)])
        self.assertEqual(judge(bare(T1, "Desilting of Kamla canal"), bare(T2, "Desilting of Kamla drain")),
                         [ACCEPT, ACCEPT])

    def test_titles_without_words_never_match(self):
        # Arabic presentation forms are printable letters that fold to no word.
        self.assertFalse(_similar(frozenset(), frozenset()))
        self.assertEqual(judge(bare(T1, "\ufc5e"), bare(T2, "\ufc5f")), [ACCEPT, ACCEPT])

    def test_placeholders_neither_confirm_nor_separate(self):
        self.assertEqual(judge(tender(T1, "N/A", WALL), tender(T2, "N/A", ROOF)), [ACCEPT, ACCEPT])
        self.assertEqual(judge(tender(T1, "NIT-04/2026-27", WALL), tender(T1, "Not available", ROOF)),
                         [ACCEPT, copy_of(0)])

    def test_digits_of_any_script_fold_but_leading_zeros_stay(self):
        first = tender(T1, "NIT-04/2026-27", WALL)
        for variant in ("NIT-\u0966\u096a/\u0968\u0966\u0968\u096c-\u0968\u096d",   # Devanagari
                        "NIT-\u0660\u0664/\u0662\u0660\u0662\u0666-\u0662\u0667",   # Arabic-Indic
                        "NIT-\u06f0\u06f4/2026-27", "nit-04/2026-27", "NIT 04/2026-27"):
            self.assertEqual(judge(first, tender(T2, variant, ROOF)), [ACCEPT, doubt(0)], variant)
        # A register's NIT-4 and NIT-04 are different numbers. They never fold together.
        self.assertEqual(judge(first, tender(T2, "NIT-4/2026-27", ROOF)), [ACCEPT, ACCEPT])

    def test_reference_in_another_script_is_doubted_when_the_title_matches(self):
        latin, cyrillic = tender(T1, "NIT-04/2026-27", WALL), tender(T2, "N\u0406T-04/2026-27", ALSO_WALL)
        self.assertEqual(judge(latin, cyrillic), [ACCEPT, doubt(0)])
        self.assertEqual(judge(cyrillic, latin), [ACCEPT, doubt(0)])
        self.assertEqual(judge(latin, tender(T2, "N\u0406T-04/2026-27", ROOF)), [ACCEPT, ACCEPT])
        self.assertEqual(judge(latin, tender(T2, "N\u0406T-04/2026-27", ALSO_WALL, "RWD Gaya")),
                         [ACCEPT, ACCEPT])

    def test_ten_thousand_rows_sharing_one_reference_account_in_linear_time(self):
        def timed(issuer):
            book, kinds = Book(), {}
            for page in range(MAX_ROWS // MAX_CAPTURE):
                items = [tender(f"2026_PWD_{page * MAX_CAPTURE + n:06d}_1", "NIT-04/2026-27", WALL,
                                issuer(page * MAX_CAPTURE + n)) for n in range(MAX_CAPTURE)]
                book.capture(support.capture(f"bihar-pwd/active/{page + 1}", "rows", *items))
                kinds.update((item["fingerprint"], "invitation") for item in items)
            book.categorize(kinds)
            start = time.perf_counter()
            totals = book.account().totals
            return totals, time.perf_counter() - start

        # Every row is a copy of the first. Then half are copies and half are
        # collisions under other divisions, each doubted against the first row.
        for issuer, totals in ((lambda n: "PWD Patna", Tally(MAX_ROWS, 1, 0, MAX_ROWS - 1, 0, 0)),
                               (lambda n: "PWD Patna" if n < MAX_ROWS // 2 else f"PWD Division {n}",
                                Tally(MAX_ROWS, 1, 0, MAX_ROWS // 2 - 1, MAX_ROWS // 2, 0))):
            found, elapsed = timed(issuer)
            self.assertEqual(found, totals)
            self.assertLess(elapsed, 2)

    def test_identity_helpers_behave_as_this_module_relies(self):
        # Private helpers of identity/model.py. A change there must show up here.
        self.assertEqual(comparison("NIT - 04 / 2026-27"), "NIT - 04/2026-27")
        self.assertEqual(_compact("NIT-04/2026-27"), "nit04202627")
        self.assertEqual(_words("Repair of CC road, Ward 5"), ["repair", "of", "cc", "road", "ward", "5"])
        self.assertEqual(_UNKNOWN, {"n/a", "na", "nil", "none", "not available", "null", "pending", "tbd",
                                    "unknown"})


if __name__ == "__main__":
    unittest.main()
