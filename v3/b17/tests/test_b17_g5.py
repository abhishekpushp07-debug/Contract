"""B17 group 5 (Gujarat omissions): A, B and A-prime runs on synthetic registers, windows, audits, outages and exceptions."""
import tempfile
from copy import deepcopy

from v3.b17 import accounts as A
from v3.b17 import fixtures as F
from v3.b17 import omissions as M
from v3.b17.common import Ledger, digest
from v3.b17.tests.base import B17Case

D21 = "80758c323b7ce1a248a4b8db257f877294028e619ca5931191675218571f3f1f"
D22 = "cb4acd89dcc2c73b1556e415628c849d6be094948ee40ccae67bc57b2d5a5d5f"
D23 = "1aa5886ee08c742973de7ba945fdf084bf8b7f68f7c998841e7a506e2348d5db"
D24 = "e2441178217080efb60459cb56aef019a1362c9e1aac3286532891bd5750f9a1"
D25 = "556ab6fa5c5fb66a838f0bf75cf71769cc0b84140fc9b9a6600cb426be3065a9"
DG5 = "ad88d5c006a9ba27765cf021c3be57badf5b9441465abdc2ed72d3f7a95fbe5c"
ON = "2026-12-14"


def run_21(department_scan=None):
    return M.coverage(F.COVERAGE_REGISTERS, F.coverage_checks(department_scan), F.COVERAGE_EXCEPTIONS)


def run_22(repeat_4_as_5=False):
    return [M.window_complete(w) for w in F.listing_windows(repeat_4_as_5)]


def run_23(second_timeout=False):
    return M.quiet_audit(F.quiet_pairs(second_timeout))


def run_24(events=None, times=1):
    with tempfile.TemporaryDirectory() as tmp:
        rec = M.Recovery(tmp, F.PRIOR_RECORDS)
        runs = [rec.catch_up(events or F.outage_events(), F.LAST_SUCCESS, F.OUTAGE, F.CATCH_UP_AT, F.OVERLAP_MINUTES)
                for _ in range(times)]
        return {"runs": runs, "records": rec.records(), "alerts": rec.alerts.keys()}


def run_25(drop_next_review=None, directory=None, exceptions=None):
    return M.approve(F.REQUIRED_ROUTES, exceptions or F.signed_exceptions(drop_next_review),
                     directory or F.DIRECTORY_STATE, ON)


def run_g5(drop_circle=None):
    offices = A.register_offices(F.office_rows(), F.OFFICE_BASELINE)
    circles = sorted(k.split(":", 1)[1] for k in offices["offices"] if k.startswith("FOREST:CIR-"))
    cov = M.coverage(F.COVERAGE_REGISTERS, F.coverage_checks(drop_circle=drop_circle), F.COVERAGE_EXCEPTIONS)
    totals = M.statewide_totals(cov)
    routes = [{"id": "RT-FC-" + c, "status": "covered" if cov["buyer"]["rows"]["FC-" + c]["state"] == "evidence"
               else "gap"} for c in circles]
    # Every other pending row also blocks: departments as directory rows (as exit_check does), the rest as gap routes.
    routes += [{"id": "RT-" + i, "status": "gap"} for dim in ("buyer", "local_body", "channel")
               for i in totals[dim]["pending"] if not i.startswith("FC-")]
    directory = dict(F.DIRECTORY_STATE, unresolved_rows=totals["department"]["pending"])
    return {"circles": circles, "totals": totals,
            "forest_department": cov["department"]["rows"]["GJ-H-07"]["state"],
            "forest_quiet": M.quiet_audit(F.quiet_pairs())["GJ-H-07"]["decision"],
            "approval": M.approve(routes, {}, directory, ON)}


class TestB17_21(B17Case):
    """B17.21 Four denominators each show evidence, pending or exception per row; a department scan never covers its buyers."""

    def test_a_original(self):
        out = run_21()
        self.assertEqual({d: v["denominator"] for d, v in out.items()},
                         {"department": 8, "buyer": 14, "local_body": 6, "channel": 6})
        self.assertEqual(out["department"]["counts"], {"evidence": 5, "exception": 1, "pending-verification": 2})
        self.assertEqual(out["buyer"]["rows"]["B-SMC"], {"state": "evidence", "last_success": "2026-12-04",
                                                         "evidence": "SYN-CHK-B-SMC-2026-12-04"})
        self.assertEqual(out["department"]["rows"]["GJ-N-02"]["state"], "exception")
        self.assertEqual(out["buyer"]["rows"]["B-GMDC"], {"state": "pending-verification"})
        states = {r["state"] for v in out.values() for r in v["rows"].values()}
        self.assertEqual(states, {"evidence", "exception", "pending-verification"})
        self.assertEqual(digest(out), D21)

    def test_b_changed(self):
        original = run_21()
        out = run_21(department_scan="GJ-H-11")
        self.assertEqual(out["department"]["rows"]["GJ-H-11"], {"state": "evidence", "last_success": "2026-12-11",
                                                                "evidence": "SYN-CHK-GJ-H-11-2026-12-11"})
        self.assertEqual(out["department"]["counts"], {"evidence": 6, "exception": 1, "pending-verification": 1})
        self.assertEqual(out["buyer"]["rows"]["B-GMDC"], {"state": "pending-verification"})
        for dim in ("buyer", "local_body", "channel"):
            self.assertEqual(out[dim], original[dim])

    def test_a_replay(self):
        again = self.assert_replay("b17-21", run_21, D21)
        self.assertEqual(again["buyer"]["counts"]["evidence"], 11)


class TestB17_22(B17Case):
    """B17.22 Continuity is checked before totals: a missing middle page, repeated last page and partial download all fail."""

    def test_a_original(self):
        out = run_22()
        self.assertEqual([(w["window"], w["state"], w["total"]) for w in out],
                         [("W49", "complete", 47), ("W50", "complete", 23)])
        bad = {k: M.window_complete(w) for k, w in F.injected_windows().items()}
        self.assertEqual({k: (v["state"], v["total"]) for k, v in bad.items()},
                         {k: ("incomplete", None) for k in ("missing-middle", "repeated-last", "partial-download")})
        self.assertEqual(bad["missing-middle"]["problems"], [{"reason": "missing-page", "cursors": [3]}])
        self.assertEqual(bad["repeated-last"]["problems"], [{"reason": "page-cursor-mismatch", "cursor": 6, "page_no": 5},
                                                            {"reason": "repeated-page", "cursor": 6, "same_as": 5}])
        self.assertEqual([p["reason"] for p in bad["partial-download"]["problems"]], ["partial-download"])
        self.assertEqual(digest(out), D22)

    def test_b_changed(self):
        original = run_22()
        out = run_22(repeat_4_as_5=True)
        self.assertEqual((out[0]["state"], out[0]["total"]), ("incomplete", None))
        self.assertEqual(out[0]["problems"], [{"reason": "page-cursor-mismatch", "cursor": 5, "page_no": 4},
                                              {"reason": "repeated-page", "cursor": 5, "same_as": 4}])
        self.assertEqual(out[1], original[1])

    def test_a_replay(self):
        again = self.assert_replay("b17-22", run_22, D22)
        self.assertEqual(again[0]["total"], 47)


class TestB17_23(B17Case):
    """B17.23 Zero activity needs a dated second check; a timeout is an access failure, not a valid empty result."""

    def test_a_original(self):
        out = run_23()
        self.assertEqual({d: v["decision"] for d, v in out.items()},
                         {"GJ-H-07": "zero-activity", "GJ-H-24": "activity-found-by-second-check",
                          "GJ-H-13": "pending-second-check", "GJ-H-02": "pending-second-check",
                          "GJ-H-12": "access-failure-primary"})
        self.assertEqual((out["GJ-H-07"]["primary_count"], out["GJ-H-07"]["second_count"], out["GJ-H-07"]["second_at"]),
                         (0, 0, "2026-12-02"))
        self.assertEqual(out["GJ-H-02"]["note"], "second-check-period-mismatch")
        self.assertEqual(digest(out), D23)

    def test_b_changed(self):
        original = run_23()
        out = run_23(second_timeout=True)
        self.assertEqual(out["GJ-H-07"], {"period": "2026-11", "primary_count": 0, "second_count": None,
                                          "second_kind": "archive", "second_at": "2026-12-02",
                                          "decision": "access-failure-unverified"})
        self.assertEqual({k: v for k, v in out.items() if k != "GJ-H-07"},
                         {k: v for k, v in original.items() if k != "GJ-H-07"})

    def test_a_replay(self):
        again = self.assert_replay("b17-23", run_23, D23)
        self.assertEqual(again["GJ-H-07"]["decision"], "zero-activity")


class TestB17_24(B17Case):
    """B17.24 Catch-up resumes before the last success, backfills the outage, reconciles amendments and never re-alerts."""

    def test_a_original(self):
        out = run_24()
        run = out["runs"][0]
        self.assertEqual(run["window"], ["2026-12-05T07:30:00+05:30", "2026-12-06T18:00:00+05:30"])
        self.assertEqual(run["replayed"], ["E-R1", "E-N3", "E-N4", "E-N5"])
        self.assertEqual(run["alerts_sent"], ["notice|GJ-N3", "notice|GJ-N4", "notice|GJ-N5"])
        self.assertEqual((run["gap"], run["held"]), ("cleared", []))
        self.assertEqual({k: out["records"][k] for k in ("GJ-R1", "GJ-R2")}, F.PRIOR_RECORDS)
        orphan = F.outage_events() + [{"id": "E-A9", "kind": "amendment", "ref": "GJ-R9", "number": 1,
                                       "at": "2026-12-06T09:00", "fields": {}}]
        self.assertEqual(run_24(events=orphan)["runs"][0]["gap"], "open")
        self.assertEqual(digest(out), D24)

    def test_b_changed(self):
        original = run_24()
        rec = M.Recovery(self.tmpdir(), F.PRIOR_RECORDS)
        args = (F.outage_events(amendment_inside=True), F.LAST_SUCCESS, F.OUTAGE, F.CATCH_UP_AT, F.OVERLAP_MINUTES)
        first = rec.catch_up(*args)
        alerts, records = rec.alerts.bytes(), rec.records()
        second = rec.catch_up(*args)
        self.assertEqual(first["alerts_sent"], ["notice|GJ-N3", "notice|GJ-N4", "amendment|GJ-R2|1", "notice|GJ-N5"])
        self.assertEqual((second["alerts_sent"], second["gap"]), ([], "cleared"))
        self.assertEqual((rec.alerts.bytes(), rec.records()), (alerts, records))
        self.assertEqual(records["GJ-R2"]["fields"], {"bid_due": "2026-12-21T18:00"})
        self.assertEqual(records["GJ-R2"]["amendments"], [1])
        self.assertEqual(records["GJ-R1"], original["records"]["GJ-R1"])
        self.assertEqual({k: v for k, v in records.items() if k != "GJ-R2"},
                         {k: v for k, v in original["records"].items() if k != "GJ-R2"})

    def test_a_replay(self):
        again = self.assert_replay("b17-24", run_24, D24)
        self.assertEqual(again["runs"][0]["gap"], "cleared")


class TestB17_25(B17Case):
    """B17.25 Each open gap has an owner, next check and evidence; the all-departments claim waits on any unresolved row."""

    def test_a_original(self):
        out = run_25()
        self.assertEqual((out["claim"], out["withheld"]), ("all-departments-with-signed-exceptions", []))
        self.assertEqual([(g["route"], g["next_check"]) for g in out["open_gaps"]],
                         [("RT-smctender", "2027-01-11"), ("RT-ahm-archive", "2026-12-28")])
        self.assertTrue(all(g["owner"] and g["evidence"] for g in out["open_gaps"]))
        stale = run_25(directory=dict(F.DIRECTORY_STATE, current=False))
        self.assertEqual((stale["claim"], stale["withheld"]), (None, ["directory-not-current"]))
        row = run_25(directory=dict(F.DIRECTORY_STATE, unresolved_rows=["GJ-N-05"]))
        self.assertEqual(row["withheld"], ["directory-row-unresolved:GJ-N-05"])
        overdue = deepcopy(F.signed_exceptions())
        overdue["RT-ahm-archive"]["next_review"] = "2026-12-01"
        self.assertEqual(run_25(exceptions=overdue)["routes"]["RT-ahm-archive"],
                         {"state": "unresolved", "missing": ["next_review-overdue"]})
        self.assertEqual(digest(out), D25)

    def test_b_changed(self):
        original = run_25()
        out = run_25(drop_next_review="RT-smctender")
        self.assertEqual(out["routes"]["RT-smctender"], {"state": "unresolved", "missing": ["next_review"]})
        self.assertEqual((out["claim"], out["withheld"]), (None, ["route-unresolved:RT-smctender"]))
        self.assertEqual({k: v for k, v in out["routes"].items() if k != "RT-smctender"},
                         {k: v for k, v in original["routes"].items() if k != "RT-smctender"})
        self.assertEqual(out["open_gaps"], original["open_gaps"][1:])

    def test_a_replay(self):
        again = self.assert_replay("b17-25", run_25, D25)
        self.assertEqual(len(again["open_gaps"]), 2)


class TestGroupB17_5(B17Case):
    """B17-5 A missing forest circle stays visible in statewide totals and blocks the claim; replay is unchanged."""

    def test_group_check(self):
        out = run_g5()
        self.assertEqual(len(out["circles"]), 9)
        self.assertEqual(out["totals"]["buyer"], {"denominator": 14, "evidence": 11, "exception": 0,
                                                  "pending": ["B-GCRI", "B-GMDC", "FC-CIR-07"], "complete": False})
        self.assertEqual((out["forest_department"], out["forest_quiet"]), ("evidence", "zero-activity"))
        self.assertEqual(out["approval"]["routes"]["RT-FC-CIR-07"], {"state": "unresolved",
                                                                     "missing": ["signed", "owner", "next_review",
                                                                                 "evidence"]})
        others = ["directory-row-unresolved:GJ-H-11", "directory-row-unresolved:GJ-H-24",
                  "route-unresolved:RT-B-GCRI", "route-unresolved:RT-B-GMDC", "route-unresolved:RT-ISS-VMC",
                  "route-unresolved:RT-smctender"]
        self.assertEqual((out["approval"]["claim"], out["approval"]["withheld"]),
                         (None, others[:2] + ["route-unresolved:RT-FC-CIR-07"] + others[2:]))
        every = run_g5(drop_circle="none")
        self.assertEqual((every["approval"]["claim"], every["totals"]["buyer"]["pending"]),
                         (None, ["B-GCRI", "B-GMDC"]))
        self.assertNotIn("route-unresolved:RT-FC-CIR-07", every["approval"]["withheld"])
        self.assertEqual(every["approval"]["withheld"], others)
        self.assertEqual(every["approval"]["routes"]["RT-FC-CIR-07"], {"state": "covered"})
        self.assertEqual(digest(out), DG5)
        ledger = Ledger(self.tmpdir() / "g5.jsonl")
        self.assertEqual(ledger.put("b17-g5", out), "written")
        before = ledger.bytes()
        self.assertEqual(ledger.put("b17-g5", run_g5()), "duplicate")
        self.assertEqual(ledger.bytes(), before)
