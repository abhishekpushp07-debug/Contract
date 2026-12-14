"""B01 exit (offline): reconcile 28 states, eight UTs and the central roster, then check every priority route."""
from v3.b01 import coverage as C
from v3.b01 import fixtures as F
from v3.b01 import graph as G
from v3.b01 import local as L
from v3.b01 import national as N
from v3.b01.tests.base import B01Case

DEXIT = "f6568db926c7532749151f8ce8077496fc6eb139adb09ce037d3960d43f722de"


def run_exit(issues=None):
    jurisdictions = L.load_jurisdictions(F.jurisdictions())
    cabinet = N.freeze_cabinet_index(F.cabinet_scan(), F.cabinet_amendments())
    priority = C.freeze_priority(F.priority_manifest())
    panel, targets = F.rehearsal()
    rehearsal = C.rehearse_outage(panel, targets, F.OUTAGE_AT)
    queue = C.investigation_queue(issues or F.issues(), F.TODAY)
    matrix = G.amendment_matrix(*F.exit_matrix())
    return C.exit_reconcile(jurisdictions, cabinet, priority, rehearsal, queue, matrix)


class TestExitB01(B01Case):
    """B01-exit Each priority route has an alternative channel, a gap owner and its own amendment test."""

    def test_exit_offline(self):
        out = run_exit()
        self.assertEqual((out["states"], out["uts"], out["central_entries"]), (28, 8, 94))
        self.assertEqual(out["complete"], sorted(C.PRIORITY))
        self.assertEqual(out["incomplete"], [])
        self.assertEqual(out["routes"]["GEM"], {"alternative": "gem:independent", "gap_owner": "desk:gem",
                                                "amendment": "unknown", "missing": []})
        self.assertEqual(sorted(t for t, r in out["routes"].items() if r["amendment"] == "established"),
                         ["BIHAR-EPROC2", "CPWD"])
        self.assert_replay("b01-exit", run_exit, DEXIT)

    def test_exit_gap_detected(self):
        issues = [i for i in F.issues() if i["issue_id"] != "I-R-UP"]
        out = run_exit(issues)
        self.assertEqual(out["incomplete"], ["UP"])
        self.assertEqual(out["routes"]["UP"]["missing"], ["gap-owner"])
        self.assertEqual(len(out["complete"]), 12)
