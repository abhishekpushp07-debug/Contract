"""B25 exit (offline): four jurisdictions, distinct systems and institutions, package numbering and buyer ownership."""
from v3.b25 import exit_check as E
from v3.b25 import fixtures as F
from v3.b25.common import digest
from v3.b25.tests.base import B25Case

DEXIT = "718be769a57e84ccef6c092a309891ba5f0ba9d9c297552fc78dec6e4508bdae"


def run_exit(goa_shell=False, cross_signatory=False, ap_changed=False):
    return E.exit_check(F.EXIT_ROUTES, F.exit_records(goa_shell), F.WINDOW, F.EXIT_ROSTERS, F.EXIT_DIRECTORIES,
                        F.exit_packages(cross_signatory), F.ADAPTERS, F.adapter_observations(ap_changed))


class TestExitB25(B25Case):
    """B25-exit Distinct state systems and institutions in four jurisdictions; numbering and ownership reconcile."""

    def test_exit_offline(self):
        out = run_exit()
        self.assertEqual(out["checks"], {"four_jurisdictions": True, "distinct_state_systems": True,
                                         "institutions_separated": True, "package_numbering_reconciled": True,
                                         "buyer_ownership_reconciled": True})
        self.assertTrue(out["offline_pass"])
        self.assertEqual(out["systems"], {"KA": ["kppp.invalid"], "AP": ["ap-eproc.invalid"],
                                          "TS": ["ts-eproc.invalid"], "GA": ["ga-eproc.invalid"]})
        self.assertEqual(out["institutions"]["GA"], {"state_total": 3, "outside": ["GA-CCP", "IN-PORT-MRM"]})
        self.assertEqual(out["lot_keys"], ["AP|AP-WRD|IRR/PKG-23/2008|1", "GA|GA-PWD|SYN-GA-PWD/WD-VI/2026-27/33|1",
                                           "KA|KA-PWD|PRJ-118|2", "TS|TS-RNB|PRJ-118|2"])
        self.assertEqual(out["rollback"]["paused"], [])
        self.assert_replay("b25-exit", run_exit, DEXIT)

    def test_exit_shell_and_cross_signatory_fail(self):
        shell = run_exit(goa_shell=True)
        self.assertEqual((shell["checks"]["four_jurisdictions"], shell["systems"]["GA"]), (False, []))
        self.assertFalse(shell["offline_pass"])
        cross = run_exit(cross_signatory=True)
        self.assertEqual([(h["package"], h["reason"]) for h in cross["held"]], [("XP2", "unregistered-signatory")])
        self.assertEqual(cross["held"][0]["row_digest"], digest(F.exit_packages(True)[1]))
        self.assertFalse(cross["checks"]["buyer_ownership_reconciled"])
        self.assertTrue(cross["checks"]["package_numbering_reconciled"])

    def test_exit_rollback_pauses_only_affected_adapter(self):
        original = run_exit()
        out = run_exit(ap_changed=True)
        self.assertEqual(out["rollback"], {"paused": ["ad-ap-eproc"], "unobserved": [],
                                           "running": ["ad-ga-eproc", "ad-ka-kppp", "ad-ts-eproc"]})
        self.assertEqual({a["platform"] for a in F.ADAPTERS if a["id"] in ("ad-ap-eproc", "ad-ts-eproc")},
                         {"shared-eproc-v1"})
        self.assertEqual({k: v for k, v in out.items() if k != "rollback"},
                         {k: v for k, v in original.items() if k != "rollback"})
