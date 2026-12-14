"""B02.13: the extracted reference and full title do not depend on the row number."""
import unittest

from live.listing import Capture, read_listing
from _b02_3_support import arm_tripwire, disarm_tripwire, page, table, tripwire_is_armed

HEADERS = ["S.No.", "Tender Reference Number", "Title", "Closing Date"]
TITLE = "Construction of two-lane bridge, approach roads and protection works, Ward 7 / Phase-2"
REFERENCE = "PWD/BR/2026-27/118"


def setUpModule():
    arm_tripwire()


def tearDownModule():
    disarm_tripwire()


def read(serial, title=TITLE, reference=REFERENCE, headers=HEADERS, extra=()):
    row = [serial, reference, title, "01-Jan-2027"]
    row = row[len(row) - len(headers):] if headers[0] != "S.No." else row
    markup = table(headers, [row, *extra])
    return read_listing(Capture("src-delta", "delta", "active", 200, page(markup)))


class ReferenceTests(unittest.TestCase):
    def test_tripwire_is_armed(self):
        self.assertTrue(tripwire_is_armed())

    def test_fixed_input_exact_result(self):
        outcome = read("1")
        self.assertEqual(outcome.coverage, "rows")
        self.assertEqual(len(outcome.rows), 1)
        row = outcome.rows[0]
        self.assertEqual((row.tender_id, row.reference_number, row.title, row.title_truncated),
                         (None, REFERENCE, TITLE, False))

    def test_changing_the_row_number_changes_nothing(self):
        base = read("1").rows
        for serial in ("2", "17", "9999", "", "07"):
            self.assertEqual(read(serial).rows, base, serial)
        moved = read("1", extra=[["2", "PWD/BR/2026-27/119", "Other", "02-Jan-2027"]])
        self.assertEqual(moved.rows[0], base[0])
        no_serial = read("", headers=HEADERS[1:])  # same row without any serial column
        self.assertEqual(no_serial.rows[0], base[0])
        both = ["S.No.", "Tender ID", "Tender Reference Number", "Title"]
        results = [read_listing(Capture("k", "t", "active", 200, page(
            table(both, [[n, "ID-77", "REF-1", TITLE]])))).rows for n in ("1", "40", "")]
        self.assertEqual(results[0][0].tender_id, "ID-77")
        self.assertEqual(results[0][0].reference_number, "REF-1")
        self.assertEqual(results[0][0].title, TITLE)
        self.assertEqual(results[0], results[1])
        self.assertEqual(results[0], results[2])

    def test_identity_fields_are_never_collapsed_or_substituted(self):
        headers = ["Tender ID", "Tender Reference Number", "Title"]
        markup = table(headers, [["ID-77", "REF-1", "Work"], ["-", "REF-2", "Other"],
                                 ["ID-9", "N/A", "Third"]])
        rows = read_listing(Capture("k", "t", "active", 200, page(markup))).rows
        self.assertEqual([(r.tender_id, r.reference_number) for r in rows],
                         [("ID-77", "REF-1"), (None, "REF-2"), ("ID-9", None)])

    def test_truncated_titles_are_flagged_but_still_rows(self):
        for title in ("Road works, Block-II...", "Road works, Block-II\u2026"):
            outcome = read("1", title=title)
            self.assertEqual(outcome.coverage, "rows")
            self.assertTrue(outcome.rows[0].title_truncated)
        self.assertFalse(read("1", title="Road works.. done").rows[0].title_truncated)

    def test_duplicates_collapse_when_identical_and_conflict_otherwise(self):
        same = read("1", extra=[["2", REFERENCE, TITLE, "d"]])
        self.assertEqual((same.coverage, len(same.rows)), ("rows", 1))
        for other in (["2", REFERENCE, "Different work", "d"],):
            outcome = read("1", extra=[other])
            self.assertEqual(outcome.reasons, ("duplicate_conflict",))
            self.assertEqual((outcome.coverage, outcome.rows), ("unknown", ()))
        both = ["Tender ID", "Tender Reference Number", "Title"]
        for rows in ([["I1", "R1", "T"], ["I1", "R2", "T"]], [["I1", "R1", "T"], ["I1", "-", "T"]],
                     [["I1", "R1", "T"], ["I1", "R1", "U"]], [["-", "R1", "T"], ["-", "R1", "U"]]):
            outcome = read_listing(Capture("k", "t", "active", 200, page(table(both, rows))))
            self.assertEqual(outcome.reasons, ("duplicate_conflict",), rows)

    def test_one_reference_may_cover_several_tender_ids(self):
        both = ["Tender ID", "Tender Reference Number", "Title"]
        rows = [["I1", "NIT-5", "Lot A"], ["I2", "NIT-5", "Lot B"], ["-", "NIT-5", "Lot C"]]
        outcome = read_listing(Capture("k", "t", "active", 200, page(table(both, rows))))
        self.assertEqual(outcome.coverage, "rows")
        self.assertEqual([r.title for r in outcome.rows], ["Lot A", "Lot B", "Lot C"])
        again = [["-", "NIT-5", "Lot C"], ["-", "NIT-5", "Lot C"]]
        self.assertEqual(len(read_listing(Capture("k", "t", "active", 200,
                                                  page(table(both, again)))).rows), 1)

    def test_mutation_blank_title_or_no_identifier_is_unknown(self):
        self.assertEqual(read("1", title="   ").reasons, ("missing_title",))
        self.assertEqual(read("1", reference="n/a").coverage, "unknown")
        both = ["Tender ID", "Tender Reference Number", "Title"]
        outcome = read_listing(Capture("k", "t", "active", 200, page(table(both, [["-", "N/A", "T"]]))))
        self.assertEqual((outcome.coverage, outcome.rows), ("unknown", ()))

    def test_replay_is_byte_identical(self):
        self.assertEqual(repr(read("1")).encode(), repr(read("1")).encode())


if __name__ == "__main__":
    unittest.main()
