"""B09 exit (offline): a mining buyer and a utility buyer, with subsidiaries and site changes traced separately."""
from v3.b09 import exit_check as X
from v3.b09 import fixtures as F
from v3.b09.tests.base import B09Case

DEXIT = "3504fcf60edd9073fc59a73fa6eb4025c952d5c8f32c4e66b69f643c741e6e7e"


def run_exit(drop_mcl=False):
    return X.exit_check((F.exit_mining_notice(), F.mining_contract(), F.mining_contract(True), F.exit_registers()),
                        (F.power_notices()[0], F.power_packages(True), F.EXTENSIONS),
                        (F.PARENT, F.ownership(True), F.exit_checks(drop_mcl)), F.EXIT_TERMS, F.AT)


class TestExitB09(B09Case):
    """B09-exit MCL works notice and POWERGRID substation notice each stand alone; open subsidiaries are withheld."""

    def test_exit_offline(self):
        out = run_exit()
        self.assertEqual(out["checks"], {"mining_notice": True, "utility_notice": True, "subsidiary_traced": True,
                                         "site_changes_separate": True, "no_substitution": True})
        self.assertTrue(out["offline_pass"])
        self.assertEqual((out["mining"]["issuer"], out["mining"]["districts"], out["mining"]["after_change"]),
                         ("SUB-MCL", ["District K"], ["District K", "District L"]))
        self.assertEqual(out["mining"]["subsidiary_only"], {"SUB-NCL": ["SUB-NCL|NCL/SYN/2026/0307|lot 1"]})
        self.assertEqual((out["utility"]["utility"], out["utility"]["district"], out["utility"]["moved_close"]),
                         ("POWERGRID", "District S", ["NTPC-WR/Plant Sigma/PKG-07"]))
        self.assertEqual(out["rollback"], {"live": ["PSU-CIL", "SUB-MCL"], "live_count": 2,
                                           "withheld": ["JV-CIL-NTPC", "SUB-NCL"]})
        self.assert_replay("b09-exit", run_exit, DEXIT, changed=lambda: run_exit(drop_mcl=True))

    def test_exit_withholds_unverified_subsidiary(self):
        out = run_exit(drop_mcl=True)
        self.assertFalse(out["checks"]["subsidiary_traced"])
        self.assertTrue(out["checks"]["utility_notice"])
        self.assertFalse(out["offline_pass"])
        self.assertEqual(out["rollback"], {"live": ["PSU-CIL"], "live_count": 1,
                                           "withheld": ["JV-CIL-NTPC", "SUB-MCL", "SUB-NCL"]})
        blocked = F.exit_mining_notice()
        blocked["url"] = "https://mcl.invalid/archive/0012"
        err = self.rejected(X.exit_check, (blocked, F.mining_contract(), F.mining_contract(True), F.exit_registers()),
                            (F.power_notices()[0], F.power_packages(True), F.EXTENSIONS),
                            (F.PARENT, F.ownership(True), F.exit_checks()), F.EXIT_TERMS, F.AT)
        self.assertEqual((err.reason, err.detail["rights"]), ("not-permitted", "no_grant"))
