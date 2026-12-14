"""B05 exit (offline): direct CPWD work, office and official change; second division and CPPP copy reconciled."""
from v3.b05 import exit_check as X
from v3.b05 import fixtures as F
from v3.b05.tests.base import B05Case

DEXIT = "1e98e1fec380c2eb17696af54bfa34a8f42f3ed21253b5556f345f214fc0a6f4"


def run_exit(observations=None, records=None):
    return X.exit_check(F.cpwd_tree(), observations or F.route_observations(), F.lead(), F.official_nits(),
                        F.site_records(goods=True) if records is None else records, F.round_history(), F.RECALL,
                        F.division_lists(), F.DIVISION_OBSERVED, F.ISSUE_DATES)


class TestExitB05(B05Case):
    """B05-exit Direct work, office and official change verify; second division and CPPP reconcile independently."""

    def test_exit_offline(self):
        out = run_exit()
        self.assertEqual(out["checks"], {"direct_work": True, "official_change": True, "second_division": True,
                                         "cppp_publication": True, "marketplace_not_substituted": True})
        self.assertEqual((out["direct_work"]["office"], out["direct_work"]["circle"], out["direct_work"]["lot"]),
                         ("DIV-SJHD", "DCC-3", "Package 2"))
        self.assertEqual(sorted(out["second_division"]), ["DIV-BCD2"])
        self.assertEqual(out["second_division"]["DIV-BCD2"]["state"], "Karnataka")
        self.assertEqual((out["cppp"], out["marketplace_ignored"]), (["2026_CPWD_812065_1"], ["gem"]))
        self.assertTrue(out["offline_pass"])
        self.assertEqual(out["rollback"], {"paused": [], "preserved_links": ["DIV-BCD2>BCC-1", "DIV-SJHD>DCC-3"]})
        self.assert_replay("b05-exit", run_exit, DEXIT)

    def test_exit_change_needs_official_channel(self):
        out = run_exit(observations=F.route_observations(corrigendum_shell=True))
        self.assertFalse(out["checks"]["official_change"])
        self.assertFalse(out["offline_pass"])
        self.assertEqual(out["rollback"], {"paused": ["cpwd-works"],
                                           "preserved_links": ["DIV-BCD2>BCC-1", "DIV-SJHD>DCC-3"]})

    def test_exit_marketplace_cannot_substitute(self):
        gem_only = [r for r in F.site_records(goods=True) if r["source"] == "gem"]
        out = run_exit(observations=F.route_observations(home_only=True), records=gem_only)
        self.assertEqual((out["checks"]["direct_work"], out["checks"]["cppp_publication"],
                          out["checks"]["second_division"]), (False, False, False))
        self.assertEqual(out["direct_work"]["basis"], [])
        self.assertEqual(out["marketplace_ignored"], ["gem"])
        self.assertFalse(out["offline_pass"])
        self.assertEqual(out["rollback"]["paused"], ["cpwd-works"])
