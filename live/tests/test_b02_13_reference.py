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
        self.assertEqual((outcome.rows[0].reference, outcome.rows[0].title), (REFERENCE, TITLE))

    def test_changing_the_row_number_changes_nothing(self):
        base = read("1").rows
        for serial in ("2", "17", "9999", "", "07"):
            self.assertEqual(read(serial).rows, base, serial)
        moved = read("1", extra=[["2", "PWD/BR/2026-27/119", "Other", "02-Jan-2027"]])
        self.assertEqual(moved.rows[0], base[0])
        no_serial = read("", headers=HEADERS[1:])  # same row without any serial column
        self.assertEqual(no_serial.rows[0].reference, REFERENCE)

    def test_id_column_wins_over_reference_and_placeholder_falls_back(self):
        headers = ["Tender ID", "Tender Reference Number", "Title"]
        markup = table(headers, [["ID-77", "REF-1", "Work"], ["-", "REF-2", "Other"]])
        rows = read_listing(Capture("k", "t", "active", 200, page(markup))).rows
        self.assertEqual([r.reference for r in rows], ["ID-77", "REF-2"])

    def test_mutation_blank_title_or_missing_reference_is_unknown(self):
        for outcome in (read("1", title="   "), read("1", reference="n/a")):
            self.assertEqual((outcome.coverage, outcome.rows), ("unknown", ()))
        self.assertEqual(read("1", title="  ").reasons, ("missing_reference_or_title",))
        self.assertEqual(read("1", reference="-").reasons, ("unreadable",))

    def test_replay_is_byte_identical(self):
        self.assertEqual(repr(read("1")).encode(), repr(read("1")).encode())


if __name__ == "__main__":
    unittest.main()
