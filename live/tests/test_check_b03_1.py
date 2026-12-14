import _b03_1_support as S  # arms the tripwire before live code loads
import unittest

from live.scan import cursor_digest

Tripwire = S.Tripwire
BOUND = 50


class GroupCheck(unittest.TestCase):
    """B03-1: a repeating next-page link stops safely with an explicit gap."""

    def assert_stopped(self, script, cursor, requests):
        site = S.Site(script)
        record = S.run(site, limit=BOUND, start="A", max_pages=BOUND)
        self.assertEqual(len(site.calls), requests)
        self.assertLessEqual(len(site.calls), BOUND)
        self.assertEqual(record["requests"], requests)
        self.assertEqual([g["reason"] for g in record["gaps"]], ["loop_detected"])
        self.assertEqual(record["gaps"][0]["cursor_sha256"], cursor_digest(cursor))
        self.assertEqual((record["complete"], record["terminal"]), (False, False))
        return record

    def test_cyclic_link_a_b_a(self):
        record = self.assert_stopped({"A": S.rows(1, ["2026_PWD_120001_1"], "B"),
                                      "B": S.rows(2, ["2026_PWD_120002_1"], "A")}, "A", 2)
        self.assertEqual(record["refs"], ["2026_PWD_120001_1", "2026_PWD_120002_1"])

    def test_self_loop_a_a(self):
        record = self.assert_stopped({"A": S.rows(1, ["2026_PWD_120001_1"], "A")}, "A", 1)
        self.assertEqual(record["refs"], ["2026_PWD_120001_1"])

    def test_cyclic_link_with_session_id_variant(self):
        self.assert_stopped({"A": S.rows(1, ["2026_PWD_120001_1"], "B"),
                             "B": S.rows(2, ["2026_PWD_120002_1"], "A;jsessionid=7F3A")}, "A", 2)


if __name__ == "__main__":
    unittest.main()
