"""B30 exit (offline): 13 chains with comparisons, 36 audits, named buyer gaps, trial edition apart from approval."""
from v3.b30 import exit_check as X
from v3.b30 import fixtures as F
from v3.b30.common import digest
from v3.b30.tests.base import B30Case

DX = "420aa33ee0c856f3d06bbedf7730761f9c1691f5f45024a0fcea9b074ea96dda"


class TestExitB30(B30Case):
    """B30-exit Pass all chains, comparisons and audits, reconcile gaps, keep the trial edition distinct from approval."""

    def run_exit(self, **change):
        return X.run(F.exit_fixture(**change), self.tmpdir() / "store.sqlite")

    def test_a_original(self):
        out = self.run_exit()
        self.assertEqual(set(out["families"].values()), {"pass"})
        self.assertEqual(len(out["families"]), 13)
        self.assertEqual(out["jurisdictions"], {"scheduled": 36, "audited": 36, "unaudited": [],
                                                "blocked_primary": ["LA", "LD"]})
        self.assertEqual(out["gaps"], {"named": 3, "open": []})
        self.assertEqual((out["named_gaps"], out["full_approval"]), ([], "eligible-offline"))
        self.assertEqual((out["trial_edition"]["label"], out["trial_edition"]["counts_as_approval"]),
                         ("limited-trial", False))
        self.assertEqual((out["approval_recorded"], out["deployment"]), (False, "none"))
        self.assertEqual(out["rollback"]["served"], "SYN-ED-NHAI-0001")
        self.assertTrue(out["rollback"]["reproduced"])
        self.assertEqual([s["state"] for s in out["rollback"]["stale"]], ["stale"])
        self.assertEqual(digest(out), DX)

    def test_b_changed(self):
        original = self.run_exit()
        out = self.run_exit(drop_comparison=[("B19", "vendor_first")])
        self.assertEqual(out["named_gaps"], ["family:B19:vendor-first-comparison"])
        self.assertEqual((out["families"]["B19"], out["full_approval"]), ("fail", "withheld"))
        self.assertEqual({k: v for k, v in out["families"].items() if k != "B19"},
                         {k: v for k, v in original["families"].items() if k != "B19"})
        for field in ("trial_edition", "jurisdictions", "gaps", "rollback"):
            self.assertEqual(out[field], original[field])
        gap = self.run_exit(open_gap=("SYN Gujarat port board",))
        self.assertEqual(gap["named_gaps"], ["buyer-gap-open:SYN Gujarat port board"])
        trial = self.run_exit(snapshot=F.TRIAL)
        self.assertEqual((trial["named_gaps"], trial["full_approval"]),
                         (["acceptance:trial-snapshot-not-approval"], "withheld"))
        self.assertEqual(trial["trial_edition"], original["trial_edition"])

    def test_a_replay(self):
        again = self.assert_replay("b30-exit", self.run_exit, DX)
        self.assertEqual(again["full_approval"], "eligible-offline")
