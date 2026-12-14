from live.tests import _b03_1_support as S  # arms the tripwire before live code loads
import unittest

from live.scan import PageView, boundary, canonical, compare_boundary

Tripwire = S.Tripwire
REFS = ("2026_PWD_123456_1", "2026_PWD_123455_1", "NIT-04/2026-27", "2026_PWD_123450_2")


def view(refs=REFS, page=3, coverage="rows", nxt="c4"):
    return PageView(page, tuple(refs), nxt, coverage)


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
        for bad in (view((), coverage="empty_unproven"), view((), coverage="unknown"),
                    view(REFS + REFS[:1]), view(("bad ref!",)), view(REFS, page=4)):
            result = compare_boundary(saved, bad)
            self.assertTrue(result["possible_movement"], bad)
            self.assertNotEqual(result["flags"], [])
        self.assertIsNone(boundary(view((), coverage="unknown")))
        self.assertEqual(saved["first"], "2026_PWD_123456_1")  # saved boundary untouched

    def test_replay_is_byte_identical(self):
        saved = boundary(view())
        moved = view(("2026_PWD_123457_1",) + REFS[1:])
        one = canonical(compare_boundary(saved, moved)).encode()
        self.assertEqual(one, canonical(compare_boundary(dict(saved), moved)).encode())
        self.assertEqual(canonical(boundary(view())).encode(), canonical(saved).encode())


if __name__ == "__main__":
    unittest.main()
