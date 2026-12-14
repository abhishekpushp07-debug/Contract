from live.tests import _b03_1_support as S  # arms the tripwire before live code loads
import unittest

from live.scan import HostBudget, canonical, persist, scan

Tripwire = S.Tripwire
A = [f"NIT-{n:02d}/2026-27" for n in range(1, 10)]


def run(site, limit=50, **extra):
    _, args = S.target()
    return scan(start_cursor="a", fetch_page=site, budget=HostBudget("etender.example", limit),
                clock=S.clock, **args, **extra)


def cycle():
    return S.Site({"a": S.rows(1, A[0:2], "b"), "b": S.rows(2, A[2:4], "a")})


class Loops(unittest.TestCase):
    def test_repeated_next_link_stops_with_explicit_gap(self):
        site = cycle()
        record = run(site)
        self.assertEqual(site.calls, ["a", "b"])
        self.assertEqual(record["gaps"], [dict(page=3, cursor="a", reason="loop_detected")])
        self.assertEqual((record["refs"], record["terminal"], record["complete"],
                          record["requests"], record["head_reconciled"]),
                         (A[:4], False, False, 2, False))
        self.assertEqual([p["page"] for p in record["pages"]], [1, 2])

    def test_self_loop_and_longer_cycle(self):
        site = S.Site({"a": S.rows(1, A[0:2], "a")})
        record = run(site)
        self.assertEqual(site.calls, ["a"])
        self.assertEqual(record["gaps"], [dict(page=2, cursor="a", reason="loop_detected")])
        site = S.Site({"a": S.rows(1, A[0:2], "b"), "b": S.rows(2, A[2:4], "c"),
                       "c": S.rows(3, A[4:6], "b")})
        record = run(site)
        self.assertEqual(site.calls, ["a", "b", "c"])
        self.assertEqual(record["gaps"], [dict(page=4, cursor="b", reason="loop_detected")])

    def test_moving_boundary_with_fresh_cursors_is_not_success(self):
        # Every link is new, but the rows never advance: a moving boundary, not progress.
        site = S.Site({"a": S.rows(1, A[0:4], "b"), "b": S.rows(2, A[0:4], "c")})
        record = run(site)
        self.assertEqual(record["gaps"], [dict(page=2, cursor="b", reason="boundary_moved")])
        self.assertFalse(record["complete"])
        self.assertEqual(site.calls, ["a", "b"])

    def test_endless_fresh_chain_is_bounded(self):
        class Endless:
            calls = 0

            def __call__(self, cursor):
                from live.scan import PageView
                self.calls += 1
                n = int(cursor)
                return PageView(n, (f"2026_PWD_{n:06d}_1",), str(n + 1), "rows")

        site = Endless()
        record = scan(start_cursor="1", fetch_page=site, budget=HostBudget("etender.example", 1000),
                      clock=S.clock, max_pages=7, **S.target()[1])
        self.assertEqual(site.calls, 7)
        self.assertEqual(record["deferred"], [dict(page=8, cursor="8", reason="page_limit")])
        self.assertFalse(record["complete"])

    def test_mutation_never_becomes_success_and_replay_is_identical(self):
        # Breaking the cycle (b ends the list) yields a complete scan; keeping it never does.
        broken = S.Site({"a": S.rows(1, A[0:2], "b"), "b": S.rows(2, A[2:4], None)})
        self.assertTrue(run(broken)["complete"])
        store = {}
        one, two = run(cycle()), run(cycle())
        self.assertEqual(canonical(one).encode(), canonical(two).encode())
        self.assertEqual([persist(store, r) for r in (one, two)], [True, False])
        self.assertEqual(len(store), 1)
        self.assertFalse(one["complete"])


if __name__ == "__main__":
    unittest.main()
