from live.tests import _b03_1_support as S  # arms the tripwire before live code loads
import copy
import unittest

from live.scan import HostBudget, ScanRefused, canonical, persist, scan, verify_record

Tripwire = S.Tripwire
A = [f"2026_PWD_{n}_1" for n in range(123001, 123009)]
N = "2026_PWD_123999_1"


def quiet_site():
    return S.Site({"c1": S.rows(1, A[0:3], "c2"), "c2": S.rows(2, A[3:6], "c3"),
                   "c3": S.rows(3, A[6:8], None)})


def inserting_site():
    # N is published after page 1 was read: later pages shift down by one row.
    return S.Site({"c1": [S.rows(1, A[0:3], "c2"), S.rows(1, [N] + A[0:2], "c2")],
                   "c2": S.rows(2, A[2:5], "c3"), "c3": S.rows(3, A[5:8], None)})


def run(site, limit=10, **extra):
    _, args = S.target()
    return scan(start_cursor="c1", fetch_page=site, budget=HostBudget("etender.example", limit),
                clock=S.clock, **args, **extra)


class Traverse(unittest.TestCase):
    def test_overlap_catches_boundary_insertion_once(self):
        site = inserting_site()
        record = run(site)
        self.assertEqual(record["refs"], A + [N])
        self.assertEqual(record["overlap"], [A[2]])
        self.assertEqual(record["inserted"], [N])
        self.assertEqual(record["flags"], ["head_first_changed", "head_last_changed"])
        self.assertEqual([(p["page"], p["first"], p["last"]) for p in record["pages"]],
                         [(1, A[0], A[2]), (2, A[2], A[4]), (3, A[5], A[7])])
        self.assertEqual(site.calls, ["c1", "c2", "c3", "c1"])
        self.assertEqual((record["requests"], record["terminal"], record["complete"]),
                         (4, True, True))
        self.assertEqual((record["gaps"], record["deferred"]), ([], []))
        self.assertEqual(record["started_at"], "2026-04-02T04:30:00Z")
        self.assertEqual(len(record["refs"]), len(set(record["refs"])))
        verify_record(record)

    def test_quiet_scan_complete_without_flags(self):
        record = run(quiet_site())
        self.assertEqual((record["refs"], record["overlap"], record["inserted"], record["flags"]),
                         (A, [], [], []))
        self.assertTrue(record["complete"])

    def test_host_budget_defers_pages_with_reason(self):
        budget_site = quiet_site()
        budget = HostBudget("etender.example", 2)
        _, args = S.target()
        record = scan(start_cursor="c1", fetch_page=budget_site, budget=budget, clock=S.clock, **args)
        self.assertEqual(record["deferred"], [dict(page=3, cursor="c3", reason="host_budget")])
        self.assertEqual(record["gaps"], [dict(page=3, cursor="c3", reason="deferred_host_budget")])
        self.assertEqual((record["refs"], record["complete"], record["terminal"], budget.spent),
                         (A[:6], False, False, 2))
        self.assertEqual(budget_site.calls, ["c1", "c2"])
        # Terminal page read but no request left to re-read the head: not complete.
        site = quiet_site()
        record = run(site, limit=3)
        self.assertEqual(record["deferred"], [dict(page=1, cursor="c1", reason="host_budget")])
        self.assertFalse(record["complete"])

    def test_page_bound_defers(self):
        record = run(quiet_site(), max_pages=2)
        self.assertEqual(record["deferred"], [dict(page=3, cursor="c3", reason="page_limit")])

    def test_moved_boundary_becomes_gap_with_no_extra_state(self):
        # Page 2 repeats two rows but the window allows one: refuse, do not guess.
        site = S.Site({"c1": S.rows(1, A[0:3], "c2"), "c2": S.rows(2, A[1:4], "c3")})
        record = run(site, overlap=1)
        self.assertEqual(record["gaps"], [dict(page=2, cursor="c2", reason="boundary_moved")])
        self.assertEqual((record["refs"], record["overlap"], record["complete"]), (A[:3], [], False))
        self.assertEqual(len(record["pages"]), 1)
        self.assertEqual(site.calls, ["c1", "c2"])
        # A repeat that is not at the page head is also a moving boundary.
        site = S.Site({"c1": S.rows(1, A[0:3], "c2"), "c2": S.rows(2, [A[3], A[0]], None)})
        self.assertEqual(run(site)["gaps"][0]["reason"], "boundary_moved")

    def test_uncertain_pages_become_gaps(self):
        for answer, reason in (((2, (), "c3", "empty_unproven"), "empty_unproven"),
                               ((2, (), None, "unknown"), "unknown"),
                               (S.rows(5, A[3:6], "c3"), "page_discontinuity"),
                               (OSError("reset"), "fetch_failed:OSError")):
            site = S.Site({"c1": S.rows(1, A[0:3], "c2"), "c2": answer})
            record = run(site)
            self.assertEqual(record["gaps"][0]["reason"], reason)
            self.assertFalse(record["complete"])

    def test_changed_plan_and_unplanned_scope_refused(self):
        plan, args = S.target()
        tampered = copy.deepcopy(plan)
        tampered["events"].append("opened")
        site, budget = quiet_site(), HostBudget("etender.example", 5)
        for change in (dict(plan=tampered), dict(expected_plan="0" * 64), dict(office="OTHER-OFFICE"),
                       dict(group="2026-04-09/works"), dict(event="opened")):
            with self.assertRaises(ScanRefused):
                scan(start_cursor="c1", fetch_page=site, budget=budget, clock=S.clock,
                     **dict(args, **change))
        with self.assertRaises(ScanRefused):
            run(site, overlap=99)
        self.assertEqual((site.calls, budget.spent), ([], 0))

    def test_replay_is_byte_identical_and_written_once(self):
        store = {}
        outputs = [run(inserting_site()) for _ in range(2)]
        self.assertEqual(canonical(outputs[0]).encode(), canonical(outputs[1]).encode())
        self.assertEqual([persist(store, r) for r in outputs], [True, False])
        self.assertEqual(len(store), 1)
        with self.assertRaises(ScanRefused):
            persist(store, dict(outputs[0], refs=[]))


if __name__ == "__main__":
    unittest.main()
