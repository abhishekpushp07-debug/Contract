import _b03_1_support as S  # arms the tripwire before live code loads
import unittest

from live.scan import (PageView, Row, ScanRefused, boundary, canonical, compare_boundary,
                       malformed, page_view_from_outcome)

Tripwire = S.Tripwire
REFS = ("2026_PWD_123456_1", "2026_PWD_123455_1", "NIT-04/2026-27", "2026_PWD_123450_2")


def view(refs=REFS, page=3, coverage="rows", nxt="c4"):
    return S.mk(page, refs, nxt, coverage)


def outcome(rows, coverage="rows", reason=None):
    return dict(coverage=coverage, rows=rows, source_key=S.BINDING[0], tenant=S.BINDING[1],
                route=S.BINDING[2], body_sha256="a" * 64, reason=reason)


class Boundaries(unittest.TestCase):
    def test_fixed_boundary_and_flags(self):
        saved = boundary(view())
        self.assertEqual(saved, dict(page=3, first="2026_PWD_123456_1",
                                     last="2026_PWD_123450_2", count=4))
        self.assertEqual(compare_boundary(saved, view()), dict(flags=[], possible_movement=False))
        first = compare_boundary(saved, view(("2026_PWD_123457_1",) + REFS[1:]))
        self.assertEqual(first, dict(flags=["first_changed"], possible_movement=True))
        last = compare_boundary(saved, view(REFS[:-1] + ("2026_PWD_123449_1",)))
        self.assertEqual(last, dict(flags=["last_changed"], possible_movement=True))
        both = compare_boundary(saved, view(("X1",) + REFS[1:-1] + ("X2",)))
        self.assertEqual(both["flags"], ["first_changed", "last_changed"])

    def test_unproven_reread_is_never_unchanged(self):
        saved = boundary(view())
        for bad in (view((), coverage="unknown"), view((), coverage="empty_unproven"),
                    view(REFS + REFS[:1]), view(("bad ref!",)), view(REFS, page=4),
                    view(REFS, coverage="empty_confirmed")):
            result = compare_boundary(saved, bad)
            self.assertTrue(result["possible_movement"], bad)
            self.assertNotEqual(result["flags"], [])
        self.assertIsNone(boundary(view((), coverage="unknown")))
        self.assertEqual(saved["first"], "2026_PWD_123456_1")  # saved boundary untouched

    def test_adapter_row_keys(self):
        # Two tenders sharing a reference number are two rows; None tender_id falls back.
        shared = outcome([dict(tender_id="2026_PWD_123456_1", reference_number="NIT-04/2026-27"),
                          dict(tender_id="2026_PWD_123457_1", reference_number="NIT-04/2026-27"),
                          dict(tender_id=None, reference_number="NIT-04/2026-27")])
        got = page_view_from_outcome(shared, 2, "c3")
        self.assertEqual(got.refs, ("2026_PWD_123456_1", "2026_PWD_123457_1", "ref:NIT-04/2026-27"))
        self.assertIsNone(malformed(got))
        self.assertEqual((got.page, got.next_cursor, got.body_sha256), (2, "c3", "a" * 64))
        self.assertEqual(boundary(got)["last"], "ref:NIT-04/2026-27")
        # A row with neither identifier is not a row.
        self.assertEqual(malformed(page_view_from_outcome(outcome([dict(tender_id=None)]), 1, None)),
                         "malformed_page")
        with self.assertRaises(ScanRefused):
            page_view_from_outcome(outcome(5), 1, None)

    def test_adapter_coverage_values(self):
        empty = page_view_from_outcome(outcome([], "empty_confirmed"), 1, None)
        self.assertEqual((malformed(empty), boundary(empty)),
                         (None, dict(page=1, first=None, last=None, count=0)))
        unknown = page_view_from_outcome(outcome([], "unknown", "empty_unproven"), 1, None)
        self.assertEqual(malformed(unknown), "unknown:empty_unproven")
        self.assertEqual(malformed(page_view_from_outcome(outcome([], "empty_unproven"), 1, None)),
                         "malformed_page")
        self.assertEqual(malformed(page_view_from_outcome(outcome([], "rows"), 1, None)),
                         "malformed_page")

    def test_replay_is_byte_identical(self):
        saved = boundary(view())
        moved = view(("2026_PWD_123457_1",) + REFS[1:])
        one = canonical(compare_boundary(saved, moved)).encode()
        self.assertEqual(one, canonical(compare_boundary(dict(saved), moved)).encode())
        self.assertEqual(canonical(boundary(view())).encode(), canonical(saved).encode())


if __name__ == "__main__":
    unittest.main()
