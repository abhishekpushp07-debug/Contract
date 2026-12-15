"""B25 exit (offline): four jurisdictions, distinct systems and institutions, package numbering and buyer ownership."""
from v3.b25 import exit_check as E
from v3.b25 import fixtures as F
from v3.b25.common import digest
from v3.b25.tests.base import B25Case

DEXIT = "213f46bf7225cbd8ce2b74d83df8248c34f7a76b206bae0c7123910ff46d42cb"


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
        self.assertEqual((out["institution_conflicts"], out["unreconciled"]), ([], []))
        self.assertEqual(out["rollback"]["paused"], [])
        self.assert_replay("b25-exit", run_exit, DEXIT, between=lambda: run_exit(goa_shell=True))

    def test_exit_shell_and_cross_signatory_fail(self):
        shell = run_exit(goa_shell=True)
        self.assertEqual((shell["checks"]["four_jurisdictions"], shell["systems"]["GA"]), (False, []))
        self.assertFalse(shell["offline_pass"])
        cross = run_exit(cross_signatory=True)
        self.assertEqual([(h["package"], h["reason"]) for h in cross["held"]], [("XP2", "unregistered-signatory")])
        self.assertEqual(cross["held"][0]["row_digest"], digest(F.exit_packages(True)[1]))
        self.assertFalse(cross["checks"]["buyer_ownership_reconciled"])
        self.assertTrue(cross["checks"]["package_numbering_reconciled"])

    def test_exit_shared_host_fails_distinct_systems(self):
        routes = dict(F.EXIT_ROUTES, TS=[dict(F.EXIT_ROUTES["TS"][0], host="ap-eproc.invalid")])
        out = E.exit_check(routes, F.exit_records(), F.WINDOW, F.EXIT_ROSTERS, F.EXIT_DIRECTORIES,
                           F.exit_packages(), F.ADAPTERS, F.adapter_observations())
        self.assertEqual((out["systems"]["TS"], out["systems"]["AP"]), (["ap-eproc.invalid"], ["ap-eproc.invalid"]))
        self.assertFalse(out["checks"]["distinct_state_systems"])
        self.assertTrue(out["checks"]["four_jurisdictions"])
        self.assertFalse(out["offline_pass"])

    def test_exit_institution_conflicts_fail(self):
        def run(state, name, body):
            rosters = dict(F.EXIT_ROSTERS, **{state: dict(F.EXIT_ROSTERS[state], **{name: body})})
            directories = dict(F.EXIT_DIRECTORIES, **{state: F.EXIT_DIRECTORIES[state] + [{"name": name}]})
            return E.exit_check(F.EXIT_ROUTES, F.exit_records(), F.WINDOW, rosters, directories, F.exit_packages(),
                                F.ADAPTERS, F.adapter_observations())
        twice = run("TS", "Synthetic AP Roads and Buildings Department",
                    {"id": "AP-RNB", "control": "state", "kind": "works"})
        self.assertEqual(twice["institution_conflicts"],
                         [{"state": "AP+TS", "id": "AP-RNB", "reason": "state-department-in-two-jurisdictions"}])
        self.assertFalse(twice["checks"]["institutions_separated"])
        union = run("TS", "Synthetic Bengaluru Central Research Institute",
                    {"id": "IN-RI-BLR", "control": "state", "kind": "research"})
        self.assertEqual(union["institution_conflicts"],
                         [{"state": "TS", "id": "IN-RI-BLR", "reason": "outside-body-counted-as-state"}])
        self.assertEqual((union["institutions"]["KA"]["outside"], union["checks"]["institutions_separated"]),
                         (["IN-RI-BLR"], False))
        self.assertFalse(union["offline_pass"])

    def test_exit_package_numbering_fails(self):
        def run(packages):
            return E.exit_check(F.EXIT_ROUTES, F.exit_records(), F.WINDOW, F.EXIT_ROSTERS, F.EXIT_DIRECTORIES,
                                packages, F.ADAPTERS, F.adapter_observations())
        base = F.exit_packages()
        borrowed = run(base[:1] + [dict(base[1], tender_id="SYN-KPPP-2026-PWD-0418")] + base[2:])
        self.assertEqual(borrowed["unreconciled"], [{"package": "XP2", "reason": "no-invitation-in-own-state"}])
        self.assertFalse(borrowed["checks"]["package_numbering_reconciled"])
        padded = run([dict(base[0], project="PRJ-0118")] + base[1:])
        self.assertEqual(padded["unreconciled"], [{"package": "XP1", "reason": "numbering-differs-from-invitation"}])
        self.assertEqual(padded["lot_keys"][2], "KA|KA-PWD|PRJ-0118|2")
        self.assertFalse(padded["offline_pass"])
        spaced = run(base[:3] + [dict(base[3], project="SYN-GA-PWD / WD-VI / 2026-27 / 33")])
        self.assertEqual((spaced["unreconciled"], spaced["checks"]["package_numbering_reconciled"]), ([], True))
        self.assertEqual(spaced["lot_keys"], run(base)["lot_keys"])

    def test_exit_rollback_pauses_only_affected_adapter(self):
        original = run_exit()
        out = run_exit(ap_changed=True)
        self.assertEqual(out["rollback"], {"paused": ["ad-ap-eproc"], "unobserved": [],
                                           "running": ["ad-ga-eproc", "ad-ka-kppp", "ad-ts-eproc"]})
        self.assertEqual({a["platform"] for a in F.ADAPTERS if a["id"] in ("ad-ap-eproc", "ad-ts-eproc")},
                         {"shared-eproc-v1"})
        self.assertEqual({k: v for k, v in out.items() if k != "rollback"},
                         {k: v for k, v in original.items() if k != "rollback"})
