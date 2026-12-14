"""B03.07: the accepted total counts invitations after excluding awards and amendments."""
import unittest

import _b03_2_support as support

support.arm()

from live.accounting import ACCEPTED, Book, Tally  # noqa: E402  (imported after the tripwire)


PAGE = "cppp/active/3"
ROWS = {
    "invitation": [
        support.row("2026_PWD_200101_1", "NIT-11/2026-27", "Construction of Anganwadi centre at Phulparas"),
        support.row("2026_RCD_200102_1", "RCD/PTN/07/2026-27",
                    "Widening of link road from Bihta to Sarmera"),
        support.row("2026_BMSICL_200103_1", "BMSICL/NIT/2026-27/031",
                    "Supply of hospital beds for Sadar hospital, Purnia")],
    "eoi": [support.row("2026_UDHD_200104_1", "EOI-02/2026-27",
                        "Expression of interest for solid waste consultancy, Gaya")],
    "award": [support.row("2026_PWD_199001_1", "NIT-88/2025-26",
                          "Award of contract: repair of circuit house, Bhagalpur")],
    "corrigendum": [support.row("2026_RCD_200099_1", "RCD/PTN/05/2026-27/Corrigendum-1",
                                "Corrigendum: revised closing date for culvert works, Nalanda")],
}
CAPTURE = support.capture(PAGE, "rows", *(item for group in ROWS.values() for item in group))
KINDS = {item["fingerprint"]: kind for kind, group in ROWS.items() for item in group}
LAST = ROWS["invitation"][2]["fingerprint"]
PHANTOM = support.row("2026_PWD_200999_1", "NIT-99/2026-27", "Phantom invitation never listed")


def build(kinds=KINDS):
    book = Book()
    book.capture(CAPTURE)
    book.categorize(kinds)
    return book


class AcceptedInvitations(unittest.TestCase):
    def test_tripwire_fires(self):
        support.prove_tripwire(self)

    def test_accepted_total_matches_invitation_rows(self):
        account = build().account()
        self.assertEqual([r.tender_id for r in account.rows if r.disposition == "accepted"],
                         ["2026_PWD_200101_1", "2026_RCD_200102_1", "2026_BMSICL_200103_1",
                          "2026_UDHD_200104_1"])
        self.assertEqual([(r.tender_id, r.reason) for r in account.rows if r.disposition == "excluded"],
                         [("2026_PWD_199001_1", "award"), ("2026_RCD_200099_1", "corrigendum")])
        self.assertEqual(account.totals, Tally(6, 4, 2, 0, 0, 0))
        self.assertEqual(account.totals.accepted, sum(kind in ACCEPTED for kind in KINDS.values()))

    def test_phantom_invitation_is_rejected_without_partial_write(self):
        book = build({k: v for k, v in KINDS.items() if k != LAST})
        writes, before = book.writes, book.account().encode()
        with self.assertRaisesRegex(ValueError, "unobserved row"):
            book.categorize({LAST: "invitation", PHANTOM["fingerprint"]: "invitation"})
        self.assertEqual(book.writes, writes)
        account = book.account()
        self.assertEqual(account.encode(), before)
        self.assertEqual(account.totals.accepted, 3)
        self.assertEqual(account.rows[2].disposition, "unclassified")

    def test_unknown_kind_is_rejected_without_partial_write(self):
        # Only the classifier's own labels count, never a near spelling.
        book = build({k: v for k, v in KINDS.items() if k != LAST})
        for kind in ("Invitation", "tender", "invitation "):
            support.assert_rejected(self, book, "Unknown classification kind",
                                    lambda: book.categorize({LAST: kind}))
        self.assertEqual(book.account().rows[2].disposition, "unclassified")

    def test_replay_is_byte_identical_without_duplicate_writes(self):
        book = build()
        writes, first = book.writes, book.account().encode()
        self.assertEqual(book.capture(CAPTURE)["new"], 0)
        self.assertEqual(book.categorize(KINDS), dict(rows=6, new=0, repeated=6))
        self.assertEqual(book.writes, writes)
        self.assertEqual(len(set(writes)), len(writes))
        self.assertEqual(book.account().encode(), first)
        self.assertEqual(build().account().encode(), first)


if __name__ == "__main__":
    unittest.main()
