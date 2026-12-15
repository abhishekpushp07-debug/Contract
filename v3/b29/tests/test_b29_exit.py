"""B29 exit (offline): frozen union of buyer registers, 36 jurisdictions plus central bodies, misses before and after repair."""
from v3.b29 import exit_check as X
from v3.b29 import fixtures as F
from v3.b29.common import diff, digest
from v3.b29.tests.base import B29Case

DX = "7528c463f4baae10158fcd13b2e0de08d6ea51dca1b238193d80ff76fabcc5de"


def run_exit(**changes):
    return X.run(F.exit_fixture(**changes))


class TestExitB29(B29Case):
    """B29-exit Freeze the register union, reconcile 36 jurisdictions and central bodies, show misses around repairs."""

    def test_a_original(self):
        out = run_exit()
        self.assertEqual((out["union"]["as_of"], out["union"]["count"]), ("2026-12-01", 120))
        self.assertEqual(out["union"]["by_register"], {"cabinet-index": 94, "institution-register": 5, "lgd": 7,
                                                       "roster": 6, "spending-authority": 3, "weekly-offices": 5})
        self.assertEqual(out["reconciliation"], {"rows": 37, "counts": {"State": 28, "UT": 8}, "percentage": "96.3",
                                                 "unknown": []})
        self.assertEqual(out["before"], {"score": "2 of 5", "independent_misses": ["BY-02", "BY-09", "BY-10"],
                                         "current_omissions": ["BY-13"], "ledger_misses": ["PRJ-4", "PAY-5"],
                                         "unresolved_offices": ["O6", "O8"]})
        self.assertEqual(out["after"], {"score": "2 of 5", "recovered_late": ["BY-09", "BY-10"], "misses_open": ["BY-02"],
                                        "audit_recovery": ["B5"], "unresolved_offices": [],
                                        "retests": [{"item": "BY-02", "next_check": "2027-01-15"}]})
        self.assertEqual(out["national_statement"], "limited")
        self.assertEqual(digest(out), DX)

    def test_b_changed(self):
        original = run_exit()
        out = run_exit(revert_recovery=True)
        self.assertEqual(out["before"], original["before"])
        self.assertEqual(out["after"]["recovered_late"], ["BY-09"])
        self.assertEqual(out["after"]["misses_open"], ["BY-02", "BY-10"])
        self.assertIn({"item": "BY-10", "next_check": "2027-01-15"}, out["after"]["retests"])
        self.assertEqual(out["after"]["score"], "2 of 5")
        self.assertEqual(out["after"]["unresolved_offices"], original["after"]["unresolved_offices"])
        self.assertEqual((out["union"], out["reconciliation"]), (original["union"], original["reconciliation"]))
        rollback = run_exit(revert_rename=True)
        self.assertEqual(rollback["after"]["unresolved_offices"], ["O6", "O8"])
        self.assertEqual(rollback["after"]["recovered_late"], original["after"]["recovered_late"])
        self.assertEqual(list(diff(original, rollback)), ["after"])
        cleared = run_exit(cleared="10")
        self.assertEqual(cleared["reconciliation"], {"rows": 37, "counts": {"State": 28, "UT": 8}, "percentage": None,
                                                     "unknown": ["10"]})
        self.assertEqual(cleared["national_statement"], "withheld")
        self.assertEqual((cleared["before"], cleared["after"]), (original["before"], original["after"]))

    def test_a_replay(self):
        again = self.assert_replay("b29-exit", run_exit, DX, between=lambda: run_exit(revert_recovery=True))
        self.assertEqual(again["union"]["count"], 120)
