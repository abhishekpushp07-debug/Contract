"""B03.06: a row repeated during a page retry adds no second observation."""
import unittest

import _b03_2_support as support

support.arm()

from live.accounting import MAX_CAPTURE, MAX_ROWS, Book, Tally  # noqa: E402  (after the tripwire)


P1, P2 = "bihar-pwd/active/1", "bihar-wrd/active/1"
A = support.row("2026_PWD_123456_1", "NIT-04/2026-27",
                "Construction of boundary wall at Block office Saharsa")
B = support.row("2026_PWD_123457_1", "NIT-05/2026-27", "Repair of district hospital roof, Darbhanga")
C = support.row("2026_PWD_123460_1", "NIT-06/2026-27",
                "Supply of desks for Government Middle School, Madhubani")
D = support.row("2026_WRD_88001_1", "WRD/EE/12/2026-27", "Desilting of Kamla canal from km 4 to km 9")
E = support.row("2026_WRD_88002_1", "WRD/EE/13/2026-27",
                "Strengthening of Bagmati embankment near Runnisaidpur")
# The same tender on a retry of the same page, with an edited title.
E_EDITED = support.row("2026_WRD_88002_1", "WRD/EE/13/2026-27",
                       "Strengthening of Bagmati embankment near Runnisaidpur (revised)")
RETRY = support.capture(P1, "rows", A, B, C)
SCAN = [support.capture(P1, "partial", A, B), RETRY, RETRY,
        support.capture(P2, "rows", D, E), support.capture(P2, "rows", D, E_EDITED)]
WAITING = ("unclassified", "awaiting_classification")


def build(captures=SCAN):
    book = Book()
    return book, [book.capture(item) for item in captures]


class RowsCountedOnce(unittest.TestCase):
    def test_tripwire_fires(self):
        support.prove_tripwire(self)

    def test_retry_and_replay_count_each_row_once(self):
        book, receipts = build()
        self.assertEqual(receipts, [dict(page=P1, rows=2, new=2, repeated=0),
                                    dict(page=P1, rows=3, new=1, repeated=2),
                                    dict(page=P1, rows=3, new=0, repeated=3),
                                    dict(page=P2, rows=2, new=2, repeated=0),
                                    dict(page=P2, rows=2, new=1, repeated=1)])
        account = book.account()
        self.assertEqual(support.outcomes(account), [
            (P1, "2026_PWD_123456_1", *WAITING), (P1, "2026_PWD_123457_1", *WAITING),
            (P1, "2026_PWD_123460_1", *WAITING), (P2, "2026_WRD_88001_1", *WAITING),
            (P2, "2026_WRD_88002_1", "unresolved", "conflicting_row"),
            (P2, "2026_WRD_88002_1", "unresolved", "conflicting_row")])
        self.assertEqual([r.fingerprint for r in account.rows][-2:],
                         [E["fingerprint"], E_EDITED["fingerprint"]])
        self.assertEqual([(p.page, p.coverage, p.counts) for p in account.pages],
                         [(P1, "rows", Tally(3, 0, 0, 0, 0, 3)), (P2, "partial", Tally(3, 0, 0, 0, 2, 1))])
        self.assertEqual(account.totals, Tally(6, 0, 0, 0, 2, 4))

    def test_reused_fingerprint_is_rejected_without_partial_write(self):
        book, _ = build(SCAN[:3])
        writes, before = book.writes, book.account().encode()
        forged = dict(A, title="Construction of boundary wall at Block office Supaul")
        with self.assertRaisesRegex(ValueError, "Fingerprint reused"):
            book.capture(support.capture(P2, "rows", D, forged))
        self.assertEqual(book.writes, writes)
        self.assertEqual(book.account().encode(), before)

    def test_replay_is_byte_identical_without_duplicate_writes(self):
        book, _ = build()
        writes, first = book.writes, book.account().encode()
        replayed = [book.capture(item) for item in SCAN]
        self.assertEqual([r["new"] for r in replayed], [0] * len(SCAN))
        self.assertEqual(book.writes, writes)
        self.assertEqual(len(set(writes)), len(writes))
        self.assertEqual(book.account().encode(), first)
        self.assertEqual(build()[0].account().encode(), first)


def works(page, start, count):
    """count synthetic road-work rows numbered from start."""
    return support.capture(page, "rows", *(
        support.row(f"2026_RWD_{n:06d}_1", f"RWD/MDB/{n}/2026-27", f"Rural road maintenance package {n}")
        for n in range(start, start + count)))


class CaptureGuards(unittest.TestCase):
    """Malformed or oversized captures are rejected before anything is written."""

    def setUp(self):
        self.book, _ = build(SCAN[:3])

    def capture(self, *items):
        return lambda: self.book.capture(support.capture(P2, "rows", *items))

    def test_fingerprint_must_be_lowercase_sha256(self):
        upper = dict(D, fingerprint=D["fingerprint"].upper())
        support.assert_rejected(self, self.book, "lowercase SHA-256", self.capture(upper))

    def test_labels_must_be_printable(self):
        for title in ("Desilting of Kamla canal\nfrom km 4 to km 9", "Desilting of Kamla\tcanal"):
            broken = support.row("2026_WRD_88003_1", "WRD/EE/14/2026-27", title)
            support.assert_rejected(self, self.book, "title must be printable", self.capture(D, broken))

    def test_capture_size_is_capped(self):
        oversized = works(P2, 0, MAX_CAPTURE + 1)
        support.assert_rejected(self, self.book, "Too many rows", lambda: self.book.capture(oversized))

    def test_row_total_is_capped(self):
        book = Book()
        pages = [works(f"rwd/maintenance/{n}", n * MAX_CAPTURE, MAX_CAPTURE)
                 for n in range(MAX_ROWS // MAX_CAPTURE)]
        self.assertEqual([book.capture(item)["new"] for item in pages], [MAX_CAPTURE] * len(pages))
        self.assertEqual(book.capture(pages[0])["new"], 0)  # a retry at the cap adds nothing
        support.assert_rejected(self, book, "Scan too large",
                                lambda: book.capture(works("rwd/maintenance/x", MAX_ROWS, 1)))
        self.assertEqual(book.account().totals, Tally(MAX_ROWS, 0, 0, 0, 0, MAX_ROWS))

    def test_page_with_only_partial_reads_is_never_complete(self):
        book, _ = build([support.capture(P1, "partial", A, B)])
        book.categorize({A["fingerprint"]: "invitation", B["fingerprint"]: "invitation"})
        self.assertEqual([(p.page, p.coverage, p.counts, p.complete) for p in book.account().pages],
                         [(P1, "partial", Tally(2, 2, 0, 0, 0, 0), False)])


if __name__ == "__main__":
    unittest.main()
