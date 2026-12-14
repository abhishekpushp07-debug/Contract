"""B17 exit (offline): direct tender and change, state and municipal tenant checks and distinct digital and paper terms."""
from v3.b17 import exit_check as X
from v3.b17 import fixtures as F
from v3.b17.tests.base import B17Case

DX = "5db4cb17c410cda2815327d0a736a13c2b677cec94af3a752d93206edb6a8c55"


class TestExitB17(B17Case):
    """B17-exit The offline chain holds on synthetic inputs and every department, delegated unit and gap has one row."""

    def run_exit(self, **kwargs):
        return X.run(self.tmpdir(), **kwargs)

    def test_a_original(self):
        out = self.run_exit()
        self.assertEqual((out["verdict"], out["failed"]), ("offline-complete", []))
        self.assertEqual({k: (v["host"], v["qualified"]) for k, v in out["tenant_checks"].items()},
                         {"state": (F.STATE_HOST, True), "municipal": (F.SMC_HOST, True), "gmdc": (F.GMDC_HOST, True)})
        self.assertEqual(out["schedule"]["bid_due"], "2027-01-12T18:00:00+05:30")
        self.assertEqual(out["wind"], {"online_submission": "2026-12-17", "opening": "2026-12-21",
                                       "paper_submission": "2026-12-19"})
        self.assertEqual(out["wind_excluded"], [{"line": 6, "dates": ["2028-03-31"], "reason": "listing-end"}])
        self.assertEqual(out["envelopes"], ["price/online", "technical/physical"])
        self.assertEqual(len(out["departments"]), 28)
        self.assertEqual(out["delegated"]["guvnl_group"], ["DGVCL", "GETCO", "GSECL", "MGVCL", "PGVCL", "UGVCL"])
        self.assertEqual(out["delegated"]["institutions"]["ISS-SMIMER"], ["DIST-SRT", "ISS-SMC", "ISS-SMIMER"])
        self.assertEqual((len(out["delegated"]["forest_circles"]), out["delegated"]["offices"]),
                         (9, {"FOREST": 70, "VLC": 158}))
        self.assertIsNone(out["claim"])
        self.assertIn("directory-row-unresolved:GJ-N-05", out["claim_withheld"])
        for item, why in (("RT-smctender", "signed-exception:next-check 2027-01-11"),
                          ("FC-CIR-07", "buyer:pending-verification"), ("smctender", "channel:pending-verification"),
                          ("GJ-N-05", "register:addition"), ("GJ-H-24", "crosswalk:via-agent-unconfirmed")):
            self.assertIn(why, out["unresolved"][item])
        self.assertEqual(len(out["unresolved"]), 32)
        self.assertEqual(out["digest"], DX)

    def test_b_changed(self):
        original = self.run_exit()
        down = self.run_exit(down=F.SMC_HOST)
        self.assertEqual((down["verdict"], down["failed"]), ("limited", ["municipal_tenant"]))
        self.assertEqual(down["tenant_checks"]["state"], original["tenant_checks"]["state"])
        self.assertEqual(down["tenant_checks"]["municipal"]["reasons"], ["host-access-gap", "no-bound-trace"])
        self.assertIn("host:access-gap", down["unresolved"][F.SMC_HOST])
        merged = self.run_exit(technical_online=True)
        self.assertEqual((merged["verdict"], merged["failed"]), ("limited", ["distinct_gmdc_channels"]))
        self.assertEqual((merged["wind"], merged["departments"]), (original["wind"], original["departments"]))

    def test_a_replay(self):
        first = self.run_exit()
        ledger = self.ledger()
        self.assertEqual(ledger.put("b17-exit", first), "written")
        before = ledger.bytes()
        again = self.run_exit()
        self.assertEqual(again["digest"], first["digest"])
        self.assertEqual(ledger.put("b17-exit", again), "duplicate")
        self.assertEqual(ledger.bytes(), before)
