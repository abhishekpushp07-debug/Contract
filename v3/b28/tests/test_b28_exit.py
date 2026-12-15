"""B28 exit (offline): four state directories and local channels, then the 28-state and eight-UT reconciliation."""
from v3.b28 import exit_check as X
from v3.b28 import fixtures as F
from v3.b28.common import digest
from v3.b28.tests.base import B28Case

DX = "536aea4d29e9c75a00cefe2e6fb27be12385939c1c954a4c4970478f03ded61d"
ALLOW = {"link": "allow", "metadata": "allow"}


def run_exit(**changes):
    return X.run(F.exit_fixture(**changes))


class TestExitB28(B28Case):
    """B28-exit Verify four state directories and local channels; reconcile 28 states and eight UTs before any India-wide claim."""

    def test_a_original(self):
        out = run_exit()
        self.assertEqual((out["status"], out["unverified"], out["named_gaps"]), ("offline-verified", [], []))
        self.assertEqual({st: (v["status"], v["local_notices"]) for st, v in out["states"].items()},
                         {"MN": ("verified", 4), "MZ": ("verified", 2), "NL": ("verified", 2), "TR": ("verified", 1)})
        self.assertEqual(out["states"]["MN"]["rights"], {"directory": ALLOW, "local": ALLOW})
        self.assertEqual(out["reconciliation"], {"rows": 36, "states": "reconciled", "uts": "reconciled",
                                                 "status": "reconciled"})
        self.assertEqual((out["measured_count"], out["india_statement"]), (36, "permitted-offline"))
        self.assertEqual(digest(out), DX)

    def test_b_changed(self):
        original = run_exit()
        out = run_exit(withdraw=(("NL", "local", "link"),))
        self.assertEqual((out["unverified"], out["named_gaps"]), (["NL"], ["unverified-state:NL"]))
        self.assertEqual(out["states"]["NL"]["rights"], {"directory": ALLOW, "local": {"link": "deny", "metadata": "allow"}})
        for st in ("MN", "MZ", "TR"):
            self.assertEqual(out["states"][st], original["states"][st])
        self.assertEqual((out["india_statement"], out["measured_count"]), ("withheld", 35))
        self.assertEqual(out["reconciliation"], original["reconciliation"])
        rollback = run_exit(twice_for_missing=True, unlisted=True)
        self.assertEqual(rollback["reconciliation"]["rows"], 37)
        self.assertEqual(rollback["named_gaps"], ["missing-UT:LA", "duplicate-UT:PY", "unlisted-UT:SYN Unlisted Territory"])
        self.assertEqual(rollback["measured"], [c for c in original["measured"] if c != "LA"])
        self.assertEqual((rollback["india_statement"], rollback["status"]), ("withheld", "incomplete"))
        self.assertEqual(rollback["states"], original["states"])

    def test_a_replay(self):
        again = self.assert_replay("b28-exit", run_exit, DX,
                                   between=lambda: run_exit(withdraw=(("NL", "local", "link"),)))
        self.assertEqual(again["india_statement"], "permitted-offline")
