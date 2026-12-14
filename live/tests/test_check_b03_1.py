from live.tests import _b03_1_support as S  # arms the tripwire before live code loads
import unittest

from live.scan import HostBudget, scan

Tripwire = S.Tripwire
REFS = [("2026_PWD_%06d_1" % n,) for n in range(120001, 120010)]
BOUND = 50


def walk(script, **extra):
    site = S.Site(script)
    budget = HostBudget("etender.example", BOUND)
    record = scan(start_cursor="A", fetch_page=site, budget=budget, clock=S.clock,
                  max_pages=BOUND, **S.target()[1], **extra)
    return site, budget, record


class GroupCheck(unittest.TestCase):
    """B03-1: a repeating next-page link stops safely with an explicit gap."""

    def assert_stopped(self, script, reason_cursor, requests):
        site, budget, record = walk(script)
        self.assertEqual(len(site.calls), requests)
        self.assertLessEqual(len(site.calls), BOUND)
        self.assertEqual((budget.spent, record["requests"]), (requests, requests))
        self.assertEqual([g["reason"] for g in record["gaps"]], ["loop_detected"])
        self.assertEqual(record["gaps"][0]["cursor"], reason_cursor)
        self.assertEqual((record["complete"], record["terminal"]), (False, False))
        return record

    def test_cyclic_link_a_b_a(self):
        record = self.assert_stopped({"A": S.rows(1, REFS[0], "B"), "B": S.rows(2, REFS[1], "A")},
                                     "A", 2)
        self.assertEqual(record["refs"], [REFS[0][0], REFS[1][0]])

    def test_self_loop_a_a(self):
        record = self.assert_stopped({"A": S.rows(1, REFS[0], "A")}, "A", 1)
        self.assertEqual(record["refs"], [REFS[0][0]])


if __name__ == "__main__":
    unittest.main()
