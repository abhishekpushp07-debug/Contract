import _b03_1_support as S  # arms the tripwire before live code loads
import copy
from datetime import UTC, datetime
import unittest

from live.scan import (HostBudget, ScanRefused, canonical, cursor_digest, freeze_plan, persist,
                       resume_sync)

Tripwire = S.Tripwire
A = [f"2026_PWD_{n}_1" for n in range(123001, 123009)]
M = "2026_PWD_123500_1"
rows = S.rows


def interrupted():
    """First pass: the host budget ends after two pages. Returns record and raw cursors."""
    site = S.Site({"c1": rows(1, A[0:3], "c2"), "c2": rows(2, A[3:6], "c3"),
                   "c3": rows(3, A[6:8], None)})
    book = {}
    return S.run(site, limit=2, book=book), book


def later_site():
    # M was published into page 2 while the scan was interrupted.
    return S.Site({"c1": rows(1, A[0:3], "c2"), "c2": rows(2, [A[3], M, A[4]], "c3"),
                   "c3": rows(3, A[5:8], None)})


def stable_site():
    return S.Site({"c1": rows(1, A[0:3], "c2"), "c2": rows(2, [A[3], M, A[4]], "c3"),
                   "c3": rows(3, A[5:8], None)})


class Resume(unittest.TestCase):
    def test_reread_recovers_inserted_without_duplicates(self):
        previous, book = interrupted()
        self.assertEqual((previous["refs"], previous["complete"], previous["terminal"]),
                         (A[:6], False, False))
        site = later_site()
        record = S.again(previous, site, book=book)
        self.assertEqual(site.log, [("c2", "resume", 1), ("c3", "walk", 1), ("c1", "head", 1),
                                    ("c2", "verify", 1), ("c3", "verify", 1)])
        self.assertEqual(record["inserted"], [M])
        self.assertEqual(record["new_refs"], [M] + A[6:8])
        self.assertEqual(record["refs"], A[:6] + [M] + A[6:8])
        self.assertEqual(len(record["refs"]), len(set(record["refs"])))
        self.assertEqual(record["overlap"], [A[5]])
        # A resume flag blocks completion until a later clean pass.
        self.assertEqual(record["flags"], ["resume_last_changed@2"])
        self.assertEqual((record["gaps"], record["deferred"], record["complete"], record["terminal"],
                          record["requests"], record["resumes"]), ([], [], False, True, 7, 1))
        self.assertEqual([(p["page"], p["last"]) for p in record["pages"]],
                         [(1, A[2]), (2, A[4]), (3, A[7])])
        # The later clean pass recovers nothing new and completes.
        clean = S.again(record, stable_site(), book=book)
        self.assertEqual((clean["new_refs"], clean["refs"], clean["flags"], clean["gaps"],
                          clean["complete"], clean["resumes"]),
                         ([], record["refs"], [], [], True, 2))

    def test_static_listing_resumes_to_complete(self):
        previous, book = interrupted()
        site = S.Site({"c1": rows(1, A[0:3], "c2"), "c2": rows(2, A[3:6], "c3"),
                       "c3": rows(3, A[6:8], None)})
        record = S.again(previous, site, book=book)
        self.assertEqual((record["new_refs"], record["complete"], record["requests"]), (A[6:8], True, 7))

    def test_untrusted_reread_keeps_confirmed_state_and_adds_gap(self):
        for previous, book in (interrupted(), (None, None)):
            if previous is None:  # a terminal previous record as well
                site = S.Site({"c1": rows(1, A[0:3], "c2"), "c2": rows(2, A[3:6], None)})
                book = {}
                previous = S.run(site, book=book)
                self.assertTrue(previous["terminal"])
            before = canonical(previous)
            for answer, reason in (((S.mk(2, [], None, "unknown")), "resume_unknown"),
                                   (S.mk(2, [], "c3", "unknown", "empty_unproven"),
                                    "resume_unknown:empty_unproven"),
                                   (S.mk(9, A[3:6], "c3"), "resume_page_discontinuity"),
                                   (OSError("reset"), "resume_fetch_failed:OSError")):
                site = S.Site({"c2": answer})
                record = S.again(previous, site, book=book)
                self.assertEqual(site.calls, ["c2"])
                self.assertEqual((record["refs"], record["pages"], record["new_refs"],
                                  record["complete"], record["terminal"]),
                                 (previous["refs"], previous["pages"], [], False,
                                  previous["terminal"]))
                self.assertEqual([g["reason"] for g in record["gaps"]][-1], reason)
            site = S.Site({})
            record = S.again(previous, site, limit=0, book=book)
            self.assertEqual((site.calls, record["deferred"][-1]["reason"], record["terminal"]),
                             ([], "host_budget", previous["terminal"]))
            self.assertEqual(canonical(previous), before)

    def test_repeated_failed_resumes_do_not_grow_the_record(self):
        previous, book = interrupted()
        record = previous
        for _ in range(3):
            record = S.again(record, S.Site({"c2": OSError("reset")}), book=book)
        self.assertEqual(len(record["gaps"]), len(previous["gaps"]) + 1)
        self.assertEqual(record["pages"], previous["pages"])

    def test_missing_cursor_book_is_a_gap(self):
        previous, _ = interrupted()
        site = S.Site({})
        record = S.again(previous, site, book={})
        self.assertEqual([g["reason"] for g in record["gaps"]][-1], "resume_cursor_unavailable")
        self.assertEqual((site.calls, record["refs"], record["complete"]), ([], previous["refs"], False))

    def test_resume_never_walks_a_confirmed_cursor_again(self):
        cyc = S.Site({"a": rows(1, A[0:2], "b"), "b": rows(2, A[2:4], "a")})
        book = {}
        previous = S.run(cyc, start="a", book=book)
        self.assertEqual([g["reason"] for g in previous["gaps"]], ["loop_detected"])
        site = S.Site({"b": rows(2, A[2:4], "a")})
        record = S.again(previous, site, book=book)
        self.assertEqual(site.calls, ["b"])  # the reread only; "a" is never fetched again
        self.assertEqual([g["reason"] for g in record["gaps"]], ["loop_detected"])
        self.assertEqual((record["complete"], record["terminal"]), (False, False))

    def test_moved_boundary_requires_restart_at_the_base(self):
        site = S.Site({"c1": rows(1, A[0:3], "c2"), "c2": [rows(2, A[3:6], "c3"), rows(2, [M] + A[3:5], "c3")],
                       "c3": rows(3, A[5:8], None)})
        book = {}
        previous = S.run(site, book=book)
        self.assertIn("boundary_moved", [g["reason"] for g in previous["gaps"]])
        probe = S.Site({})
        record = S.again(previous, probe, book=book)
        again = S.again(record, probe, book=book)
        self.assertEqual(probe.calls, [])
        self.assertEqual([g["reason"] for g in record["gaps"]][-1], "restart_required")
        self.assertEqual((record["complete"], len(again["gaps"]), again["resumes"]),
                         (False, len(record["gaps"]), previous["resumes"]))

    def test_tampered_or_foreign_record_refused(self):
        previous, book = interrupted()
        site = later_site()
        plan, _ = S.target()
        other = freeze_plan(dict(S.spec(), low_volume_max=5))
        for bad in (dict(previous, refs=previous["refs"][:-1]), dict(previous, pages=[]),
                    dict(previous, extra=1), {}, None, "x"):
            with self.assertRaises(ScanRefused):
                S.again(bad, site, book=book)
        # A validly frozen but different plan must not accept this record.
        with self.assertRaises(ScanRefused):
            resume_sync(other, other["sha256"], previous, site, HostBudget(S.HOST, 5), S.clock,
                        cursor_book=book)
        tampered = copy.deepcopy(plan)
        tampered["events"].append("opened")
        for call in (lambda: resume_sync(tampered, plan["sha256"], previous, site, HostBudget("h", 5), S.clock),
                     lambda: resume_sync(plan, None, previous, site, HostBudget("h", 5), S.clock),
                     lambda: resume_sync(plan, "0" * 64, previous, site, HostBudget("h", 5), S.clock),
                     lambda: S.again(previous, site, book=book, overlap=99),
                     lambda: S.again(previous, site, book=book, max_pages=0),
                     lambda: resume_sync(plan, plan["sha256"], previous, site, object(), S.clock),
                     lambda: resume_sync(plan, plan["sha256"], previous, site, HostBudget(S.HOST, 5),
                                         lambda: datetime(2027, 1, 1, tzinfo=UTC)),
                     lambda: resume_sync(plan, plan["sha256"], previous, site, HostBudget(S.HOST, 5),
                                         lambda: datetime(2026, 4, 2))):
            with self.assertRaises(ScanRefused):
                call()
        self.assertEqual(site.calls, [])

    def test_replay_is_byte_identical_and_written_once(self):
        store = {}
        outputs = []
        for _ in range(2):
            previous, book = interrupted()
            outputs.append(S.again(previous, later_site(), book=book))
        self.assertEqual(canonical(outputs[0]).encode(), canonical(outputs[1]).encode())
        self.assertEqual([persist(store, r) for r in outputs], [True, False])
        self.assertEqual(len(store), 1)
        self.assertNotIn('"c2"', canonical(outputs[0]))


if __name__ == "__main__":
    unittest.main()
