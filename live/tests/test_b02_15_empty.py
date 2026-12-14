"""B02.15: zero results need the official marker, complete pagination and a passing control."""
import unittest

from live.listing import Capture, read_listing
from _b02_3_support import arm_tripwire, disarm_tripwire, page, tripwire_is_armed

MARKER = "<html><body><p>No Results</p></body></html>"
CONTROL = "PWD/2026-27/001"


def setUpModule():
    arm_tripwire()


def tearDownModule():
    disarm_tripwire()


def read(markup=MARKER, **over):
    fields = dict(page=3, total_pages=3, pages_seen=(1, 2, 3),
                  control_reference=CONTROL, control_found=CONTROL)
    fields.update(over)
    return read_listing(Capture("src", "t", "active", 200, page(markup), **fields))


class EmptyTests(unittest.TestCase):
    def test_tripwire_is_armed(self):
        self.assertTrue(tripwire_is_armed())

    def test_fixed_input_exact_result(self):
        outcome = read()
        self.assertEqual((outcome.coverage, outcome.reasons, outcome.rows),
                         ("empty_confirmed", ("official_marker",), ()))
        single = read(page=1, total_pages=1, pages_seen=(1,))
        self.assertEqual(single.coverage, "empty_confirmed")

    def test_each_missing_proof_leaves_coverage_unknown(self):
        cases = {
            "no marker": (dict(markup="<html><body><div id='app'></div></body></html>"), "empty_shell"),
            "header-only table": (dict(markup="<table><tr><th>Tender ID</th><th>Title</th></tr></table>"),
                                  "empty_shell"),
            "pagination not printed": (dict(total_pages=None), "pagination_unproven"),
            "not the last page": (dict(page=2), "pagination_incomplete"),
            "page missing": (dict(pages_seen=(1, 3)), "pagination_incomplete"),
            "nothing seen": (dict(pages_seen=()), "pagination_incomplete"),
            "no control": (dict(control_reference=None, control_found=None), "control_missing"),
            "blank control": (dict(control_reference="  ", control_found="  "), "control_missing"),
            "control not found": (dict(control_found=None), "control_failed"),
            "other control": (dict(control_found="PWD/2026-27/002"), "control_failed"),
        }
        for name, (over, reason) in cases.items():
            with self.subTest(name):
                outcome = read(**over)
                self.assertEqual((outcome.coverage, outcome.rows), ("unknown", ()))
                self.assertIn(reason, outcome.reasons)

    def test_mutation_marker_beside_a_table_or_bad_numbers(self):
        with_table = "<p>No Results</p><table><tr><th>Tender ID</th></tr></table>"
        self.assertEqual(read(with_table).coverage, "unknown")
        for over in (dict(page=4), dict(page=0), dict(total_pages=True), dict(pages_seen=[1, 2, 3]),
                     dict(pages_seen=(1, 9)), dict(control_found=5)):
            with self.assertRaises(ValueError, msg=over):
                read(**over)

    def test_replay_is_byte_identical(self):
        self.assertEqual(repr(read()).encode(), repr(read()).encode())
        self.assertEqual(repr(read(page=1)).encode(), repr(read(page=1)).encode())


if __name__ == "__main__":
    unittest.main()
