"""B07 exit (offline): works and supply routes, a unit-first check, the Byculla event and the eligible-only extension."""
from v3.b07 import exit_check as X
from v3.b07 import fixtures as F
from v3.b07.tests.base import B07Case

DEXIT = "ceb625fa1833a9f5bd9a1beb4dcf3e39e59cdee42d5ec5e3cccef752cb8082c7"


def run_exit(routes=None, tenders=None, copies=None):
    return X.exit_check(F.civil_notice(), "DIV-CR-BSL", F.stores_notices(True), routes or F.exit_routes(), F.leads(),
                        F.IREPS_WINDOWS, F.IREPS_INDEX, copies or F.byculla_copies(), F.BULLETIN,
                        tenders or F.outage_tenders(True), F.OBSERVED_UNITS)


class TestExitB07(B07Case):
    """B07-exit Works and supply routes, a separate unit check, the Byculla event and no ineligible extension."""

    def test_exit_offline(self):
        out = run_exit()
        self.assertEqual(out["checks"], {"works_route": True, "supply_route": True, "unit_check": True,
                                         "byculla_event": True, "extension_eligible_only": True})
        self.assertEqual(out["works"], {"ref": "BSL-ENGG-W-31-2026", "location": "Jalgaon-Bhadli Km 412/0 to Km 419/6",
                                        "unit": "DIV-CR-BSL"})
        self.assertEqual(out["supply_units"], ["DIV-CR-BB", "WS-CR-PL"])
        self.assertEqual(out["unit_first"], ["L-HOSP", "L-WS"])
        self.assertEqual(out["byculla"], ["CR-BY|71265093|2026-11-26"])
        self.assertEqual((out["kept"]["SUR-STR-02-2026"], out["kept"]["ADI-ENGG-08-2026"]), ("opened", "outside-window"))
        self.assertTrue(out["offline_pass"])
        self.assertEqual(out["rollback"], {"disabled": [], "missing_data": ["DIV-CR-NEW"], "zero_tenders": ["DIV-CR-SUR"]})
        self.assert_replay("b07-exit", run_exit, DEXIT)

    def test_exit_failed_route_disables_only_that_route(self):
        out = run_exit(routes=F.exit_routes(stores_down=True))
        self.assertEqual((out["checks"]["supply_route"], out["checks"]["works_route"]), (False, True))
        self.assertFalse(out["offline_pass"])
        self.assertEqual(out["rollback"], {"disabled": ["ireps-stores"], "missing_data": ["DIV-CR-NEW"],
                                           "zero_tenders": ["DIV-CR-SUR"]})

    def test_exit_byculla_split_fails(self):
        split = F.byculla_copies()
        split[1]["meeting_date"] = "2026-11-27"
        out = run_exit(copies=split)
        self.assertFalse(out["checks"]["byculla_event"])
        self.assertEqual(len(out["byculla"]), 2)
        self.assertFalse(out["offline_pass"])
