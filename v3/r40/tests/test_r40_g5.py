"""R40 group 5 (final evidence): A, B and A-prime runs on a synthetic calendar, registry, audit cutoff and report."""
from datetime import date, timedelta
import tempfile
import unittest

from v3.r40 import evidence as E
from v3.r40.core import PrivateRecord, Rejected, digest, no_send

AUDIT = {"start": "2026-11-23", "days": 14, "complete": True, "synthetic": True}
DAYS = [(date(2026, 12, 7) + timedelta(days=i)).isoformat() for i in range(7)]
GAPS = [{"id": "GAP-1", "day": DAYS[2], "source": "brpnnl", "reason": "two missed correction windows"}]


def runs(simulated_day=None):
    rows = []
    for d in DAYS:
        if d == simulated_day:
            rows.append({"day": d, "kind": "simulated", "evidence": "SIM-" + d, "simulated": True})
        else:  # fixture rows only exercise the join; they are not real operating evidence
            rows.append({"day": d, "kind": "real", "evidence": "SYN-RUN-" + d, "synthetic": True})
    return rows


class TestR40_21(unittest.TestCase):
    """R40.21 Seven consecutive real days follow the 14-day audit; a simulated day breaks the run."""

    def test_a_original(self):
        got = E.operating_period(AUDIT, runs(), GAPS)
        self.assertEqual((got["first_day"], got["longest_real_run"], got["qualified"], got["not_counted"]),
                         ("2026-12-07", 7, True, []))
        self.assertEqual(got["calendar"][2], {"day": DAYS[2], "state": "real", "checks": ["SYN-RUN-" + DAYS[2]],
                                              "gaps": ["GAP-1"]})

    def test_b_changed(self):
        first = E.operating_period(AUDIT, runs(), GAPS)
        got = E.operating_period(AUDIT, runs(simulated_day=DAYS[3]), GAPS)
        self.assertEqual(got["calendar"][3], {"day": DAYS[3], "state": "simulated_only", "checks": [], "gaps": []})
        self.assertEqual((got["longest_real_run"], got["qualified"], got["not_counted"]), (3, False, [DAYS[3]]))
        self.assertEqual(got["calendar"][2], first["calendar"][2])  # sibling day unchanged
        with self.assertRaises(Rejected) as bad:
            E.operating_period(dict(AUDIT, complete=False), runs(), GAPS)
        self.assertEqual(bad.exception.reason, "audit_incomplete")

    def test_a_replay(self):
        first = E.operating_period(AUDIT, runs(), GAPS)
        self.test_b_changed()  # B in between: A' must not see it
        again = E.operating_period(AUDIT, list(reversed(runs())), GAPS)
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(len(again["calendar"]), 7)


REGISTRY = [{"id": "F-roads", "kind": "family", "priority": "high", "status": "blocked"},
            {"id": "F-water", "kind": "family", "priority": "high", "status": "sparse"},
            {"id": "D-Saharsa", "kind": "district", "priority": "high", "status": "failed"}]
OUTCOMES = [{"id": "F-roads", "status": "blocked"}, {"id": "F-water", "status": "covered"},
            {"id": "D-Saharsa", "status": "open"}]


class TestR40_22(unittest.TestCase):
    """R40.22 A blocked priority family without an outcome row stays listed as unresolved."""

    def test_a_original(self):
        got = E.scorecard(REGISTRY, OUTCOMES)
        self.assertEqual([(r["id"], r["final"]) for r in got["rows"]],
                         [("D-Saharsa", "open"), ("F-roads", "blocked"), ("F-water", "covered")])
        self.assertEqual(got["unresolved"], ["D-Saharsa", "F-roads"])

    def test_b_changed(self):
        first = E.scorecard(REGISTRY, OUTCOMES)
        got = E.scorecard(REGISTRY, [o for o in OUTCOMES if o["id"] != "F-roads"])
        self.assertEqual(got["rows"][1], {"id": "F-roads", "kind": "family", "prior": "blocked", "final": "unresolved",
                                          "outcome_row": False})
        self.assertEqual((len(got["rows"]), got["unresolved"]), (3, ["D-Saharsa", "F-roads"]))
        self.assertEqual(got["rows"][2], first["rows"][2])  # sibling family unchanged

    def test_a_replay(self):
        first = E.scorecard(REGISTRY, OUTCOMES)
        self.test_b_changed()  # B in between: A' must not see it
        again = E.scorecard(list(reversed(REGISTRY)), OUTCOMES)
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(len(again["rows"]), 3)


CUTOFF = "2026-12-13T23:59:59Z"
PUBLISHED = {"N1": "2026-12-10T05:00:00Z", "N2": "2026-12-11T06:00:00Z"}
FOUND = {"N1": "2026-12-10T05:20:00Z"}
BACKFILL = {"kind": "real", "evidence": "SYN-BACKFILL-N2", "synthetic": True}


class TestR40_23(unittest.TestCase):
    """R40.23 A backfill after the cutoff links a repair without changing the frozen timings and counts."""

    def test_a_original(self):
        got = E.FrozenAudit(CUTOFF, PUBLISHED, FOUND).report()
        self.assertEqual(got["frozen"]["counts"], {"expected": 2, "found": 1, "missing": 1})
        self.assertEqual((got["frozen"]["missing"], got["frozen"]["discoveries"]["N1"]["delay_seconds"]), (["N2"], 1200))

    def test_b_changed(self):
        first = E.FrozenAudit(CUTOFF, PUBLISHED, FOUND).report()
        audit = E.FrozenAudit(CUTOFF, PUBLISHED, FOUND)
        self.assertTrue(audit.repair("N2", "2026-12-15T09:00:00Z", BACKFILL))
        got = audit.report()
        self.assertEqual((got["frozen"], got["frozen_digest"]), (first["frozen"], first["frozen_digest"]))
        self.assertEqual(got["repairs"], [{"notice": "N2", "found_at": "2026-12-15T09:00:00Z",
                                           "evidence": "SYN-BACKFILL-N2"}])
        self.assertEqual(got["still_missing"], [])
        self.assertEqual(got["frozen"]["discoveries"]["N1"], first["frozen"]["discoveries"]["N1"])  # sibling
        for args, reason in ((("N2", "2026-12-13T08:00:00Z", BACKFILL), "repair_before_cutoff"),
                             (("N1", "2026-12-15T09:00:00Z", BACKFILL), "not_a_frozen_miss")):
            with self.assertRaises(Rejected) as bad:
                audit.repair(*args)
            self.assertEqual(bad.exception.reason, reason)

    def test_a_replay(self):
        first = E.FrozenAudit(CUTOFF, PUBLISHED, FOUND)
        self.test_b_changed()  # B in between: A' must not see it
        again = E.FrozenAudit(CUTOFF, dict(reversed(PUBLISHED.items())), FOUND)
        self.assertEqual(digest(again.report()), digest(first.report()))
        again.repair("N2", "2026-12-15T09:00:00Z", BACKFILL)
        self.assertFalse(again.repair("N2", "2026-12-15T09:00:00Z", BACKFILL))
        self.assertEqual(len(again.repairs), 1)


REV = "synthetic-final-revision"


def results(**override):
    rows = {c: {"check": c, "revision": REV, "result": "pass"} for c in E.REQUIRED}
    for check, value in override.items():
        rows[check] = dict(rows[check], result=value)
    return list(rows.values())


class TestR40_24(unittest.TestCase):
    """R40.24 A failing type check leaves recovery verification incomplete despite a clean build."""

    def test_a_original(self):
        got = E.verification_gate(REV, results())
        self.assertEqual((got["status"], got["failing"], got["missing"], got["other_revision"]),
                         ("complete", [], [], []))

    def test_b_changed(self):
        got = E.verification_gate(REV, results(typecheck="fail"))
        self.assertEqual((got["status"], got["failing"]), ("incomplete", ["typecheck"]))
        self.assertEqual(got["results"], {"regressions": "pass", "typecheck": "fail", "clean_build": "pass"})
        other = E.verification_gate(REV, [dict(r, revision="older") if r["check"] == "clean_build" else r
                                          for r in results()])
        self.assertEqual((other["status"], other["other_revision"]), ("incomplete", ["clean_build"]))
        self.assertEqual(E.verification_gate(REV, results()[:2])["missing"], ["clean_build"])

    def test_a_replay(self):
        first = E.verification_gate(REV, results())
        self.test_b_changed()  # B in between: A' must not see it
        again = E.verification_gate(REV, list(reversed(results())))
        self.assertEqual(digest(again), digest(first))
        with self.assertRaises(Rejected):
            E.verification_gate(REV, results() + results()[:1])


MATRIX = [{"scope": "BRPNNL corrections (synthetic)", "claim": "verified",
           "live_citation": {"kind": "real", "evidence": "SYN-LIVE-2"}},
          {"scope": "BSBCCL works notices (synthetic)", "claim": "verified",
           "live_citation": {"kind": "real", "evidence": "SYN-LIVE-1"}},
          {"scope": "UPSIDC notices (synthetic)", "claim": "pending_live_example"}]
APPROVALS = [{"name": "R40 phase decision", "granted": False}, {"name": "deployment", "granted": False},
             {"name": "independent V3 review", "granted": False}, {"name": "synthetic granted step", "granted": True}]


class TestR40_25(unittest.TestCase):
    """R40.25 The owner report separates verified scope, pending live examples and outstanding approvals."""

    def test_a_original(self):
        with no_send() as calls:
            got = E.owner_report(MATRIX, APPROVALS)
        self.assertEqual([v["scope"] for v in got["verified"]], ["BRPNNL corrections (synthetic)",
                                                                 "BSBCCL works notices (synthetic)"])
        self.assertEqual(got["pending_live"], [{"scope": "UPSIDC notices (synthetic)", "reason": "pending_live_example"}])
        self.assertEqual(got["outstanding_approvals"], ["R40 phase decision", "deployment", "independent V3 review"])
        self.assertEqual((got["sent"], got["deployment_authorised"], calls), (False, False, {}))

    def test_b_changed(self):
        first = E.owner_report(MATRIX, APPROVALS)
        changed = [dict(r, live_citation=None) if r["scope"].startswith("BSBCCL") else r for r in MATRIX]
        got = E.owner_report(changed, APPROVALS)
        self.assertEqual(got["verified"], first["verified"][:1])  # sibling scope still verified
        self.assertEqual(got["pending_live"][0], {"scope": "BSBCCL works notices (synthetic)",
                                                  "reason": "missing_live_citation"})
        self.assertEqual(len(got["pending_live"]), 2)

    def test_a_replay(self):
        first = E.owner_report(MATRIX, APPROVALS)
        self.test_b_changed()  # B in between: A' must not see it
        again = E.owner_report(list(reversed(MATRIX)), APPROVALS)
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(len(again["verified"]), 2)


class TestGroupR40_5(unittest.TestCase):
    """R40-5 A simulated event never qualifies a missing live example in any of the five controls."""

    SIM = {"kind": "simulated", "evidence": "SIM-1", "simulated": True}
    SIM_AS_REAL = {"kind": "real", "evidence": "SIM-2", "simulated": True}

    def scenario(self, root):
        period = E.operating_period(AUDIT, runs(simulated_day=DAYS[3]) + [dict(self.SIM_AS_REAL, day=DAYS[3])], GAPS)
        card = E.scorecard(REGISTRY, [o for o in OUTCOMES if o["id"] != "F-roads"] +
                           [{"id": "F-roads", "status": "covered", "simulated": True}])
        audit = E.FrozenAudit(CUTOFF, PUBLISHED, FOUND)
        refused = []
        for ev in (self.SIM, self.SIM_AS_REAL):
            try:
                audit.repair("N2", "2026-12-15T09:00:00Z", ev)
            except Rejected as exc:
                refused.append(exc.reason)
        gate = E.verification_gate(REV, [dict(r, simulated=True) if r["check"] == "clean_build" else r
                                         for r in results()])
        report = E.owner_report([dict(r, live_citation=self.SIM_AS_REAL) if r["scope"].startswith("BSBCCL") else r
                                 for r in MATRIX], APPROVALS)
        result = {"period": [period["qualified"], period["calendar"][3]["state"]],
                  "scorecard": [card["unresolved"], card["ignored_simulated"]], "repairs": refused,
                  "still_missing": audit.report()["still_missing"], "gate": [gate["status"], gate["missing"]],
                  "report": [[v["scope"] for v in report["verified"]], report["pending_live"]]}
        rec = PrivateRecord(root)
        wrote = (rec.write("r40-5-diff", result),
                 rec.write("r40-5-review", {"check": "R40-5", "result": digest(result), "reviewer": "pending"}))
        return result, wrote

    def test_group(self):
        with tempfile.TemporaryDirectory() as root:
            result, wrote = self.scenario(root)
            self.assertEqual(result["period"], [False, "simulated_only"])
            self.assertEqual(result["scorecard"], [["D-Saharsa", "F-roads"], ["F-roads"]])
            self.assertEqual((result["repairs"], result["still_missing"]),
                             (["simulated_repair", "simulated_repair"], ["N2"]))
            self.assertEqual(result["gate"], ["incomplete", ["clean_build"]])
            self.assertEqual(result["report"][0], ["BRPNNL corrections (synthetic)"])
            self.assertEqual(result["report"][1][0], {"scope": "BSBCCL works notices (synthetic)",
                                                      "reason": "missing_live_citation"})
            self.assertEqual(wrote, (True, True))
            again, rewrote = self.scenario(root)
            self.assertEqual(digest(again), digest(result))
            self.assertEqual(rewrote, (False, False))


if __name__ == "__main__":
    unittest.main()
