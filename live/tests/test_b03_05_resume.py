from live.tests import _b03_1_support as S  # arms the tripwire before live code loads
import copy
import unittest

from live.scan import HostBudget, ScanRefused, canonical, persist, resume, scan

Tripwire = S.Tripwire
A = [f"2026_PWD_{n}_1" for n in range(123001, 123009)]
M = "2026_PWD_123500_1"


def interrupted():
    """First pass: the host budget ends after two pages."""
    site = S.Site({"c1": S.rows(1, A[0:3], "c2"), "c2": S.rows(2, A[3:6], "c3"),
                   "c3": S.rows(3, A[6:8], None)})
    _, args = S.target()
    return scan(start_cursor="c1", fetch_page=site, budget=HostBudget("etender.example", 2),
                clock=S.clock, **args)


def later_site():
    # M was published into page 2 while the scan was interrupted.
    return S.Site({"c1": S.rows(1, A[0:3], "c2"), "c2": S.rows(2, [A[3], M, A[4]], "c3"),
                   "c3": S.rows(3, A[5:8], None)})


def go(previous, site, limit=10):
    plan, args = S.target()
    return resume(plan, plan["sha256"], previous, site, HostBudget("etender.example", limit), S.clock)


class Resume(unittest.TestCase):
    def test_reread_recovers_inserted_without_duplicates(self):
        previous = interrupted()
        self.assertEqual((previous["refs"], previous["complete"]), (A[:6], False))
        site = later_site()
        record = go(previous, site)
        self.assertEqual(site.calls, ["c2", "c3", "c1"])  # reread, continue, head check
        self.assertEqual(record["inserted"], [M])
        self.assertEqual(record["new_refs"], [M] + A[6:8])
        self.assertEqual(record["refs"], A[:6] + [M] + A[6:8])
        self.assertEqual(len(record["refs"]), len(set(record["refs"])))
        self.assertEqual(record["overlap"], [A[5]])
        self.assertEqual(record["flags"], ["resume_last_changed"])
        self.assertEqual((record["gaps"], record["deferred"], record["complete"],
                          record["requests"], record["resumes"]), ([], [], True, 5, 1))
        self.assertEqual([(p["page"], p["last"]) for p in record["pages"]],
                         [(1, A[2]), (2, A[4]), (3, A[7])])
        # A second resume with an unchanged listing yields nothing new.
        again = go(record, later_site())
        self.assertEqual((again["new_refs"], again["refs"], again["complete"]),
                         ([], record["refs"], True))

    def test_untrusted_reread_keeps_confirmed_state_and_adds_gap(self):
        previous = interrupted()
        before = canonical(previous)
        for answer, reason in (((2, (), None, "unknown"), "resume_unknown"),
                               ((2, (), "c3", "empty_unproven"), "resume_empty_unproven"),
                               (S.rows(9, A[3:6], "c3"), "resume_page_discontinuity"),
                               (OSError("reset"), "resume_fetch_failed:OSError")):
            site = S.Site({"c2": answer})
            record = go(previous, site)
            self.assertEqual(site.calls, ["c2"])
            self.assertEqual((record["refs"], record["pages"], record["new_refs"], record["complete"]),
                             (previous["refs"], previous["pages"], [], False))
            self.assertEqual(record["gaps"][-1]["reason"], reason)
        site = S.Site({})
        record = go(previous, site, limit=0)
        self.assertEqual((site.calls, record["deferred"][-1]["reason"]), ([], "host_budget"))
        self.assertEqual(canonical(previous), before)

    def test_tampered_or_foreign_record_refused(self):
        previous = interrupted()
        site = later_site()
        for bad in (dict(previous, refs=previous["refs"][:-1]),
                    dict(previous, pages=[])):
            with self.assertRaises(ScanRefused):
                go(bad, site)
        plan, args = S.target()
        other = copy.deepcopy(plan)
        other["events"].append("opened")
        for call in (lambda: resume(other, plan["sha256"], previous, site, HostBudget("h", 5), S.clock),
                     lambda: resume(plan, "0" * 64, previous, site, HostBudget("h", 5), S.clock)):
            with self.assertRaises(ScanRefused):
                call()
        self.assertEqual(site.calls, [])

    def test_replay_is_byte_identical_and_written_once(self):
        store = {}
        outputs = [go(interrupted(), later_site()) for _ in range(2)]
        self.assertEqual(canonical(outputs[0]).encode(), canonical(outputs[1]).encode())
        self.assertEqual([persist(store, r) for r in outputs], [True, False])
        self.assertEqual(len(store), 1)


if __name__ == "__main__":
    unittest.main()
