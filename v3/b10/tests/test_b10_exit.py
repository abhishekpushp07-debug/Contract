"""B10 exit (offline): reconcile buyers, sample three sectors, trace one print lead and log editions without access."""
from v3.b10 import exit_check as X
from v3.b10 import fixtures as F
from v3.b10.tests.base import B10Case

DEXIT = "a230408423285a01eec1a01487e8fa8d32358539a62b3c0e0aa371ece324c1c1"


def run_exit(registers=None, reviews=None, unit="Administration Wing", ministry=F.MINISTRY_LIST):
    return X.exit_check((ministry, F.AUTONOMOUS_LIST, F.ministry_search()),
                        (F.DEFENCE_PAGES, F.defence_terms(), F.AT, F.mes_invitations()[0], F.MES_OFFICES),
                        (F.equipment_notices()[0], F.PURCHASE_UNITS, F.INST_TERMS, F.AT),
                        (F.CG_NOTICES[0], F.cg_board(unit), F.CG_TERMS, F.AT),
                        (F.clippings(True), registers or F.issuer_registers(), F.PRINT_ISSUERS, F.web_corrections(True)),
                        (F.INACCESSIBLE, reviews or F.gap_reviews()))


class TestExitB10(B10Case):
    """B10-exit Reconciled buyers, three sampled sectors, one traced print lead and logged access gaps, offline."""

    def test_exit_offline(self):
        out = run_exit()
        self.assertEqual(out["checks"], {"reconciled": True, "three_sectors": True, "print_traced": True,
                                         "access_gaps_documented": True})
        self.assertTrue(out["offline_pass"])
        self.assertEqual(out["bodies"], 4)
        self.assertEqual([(s["sector"], s["id"], s["permission"]) for s in out["sectors"]],
                         [("defence-civil", "GE-ALPHA/2026-27/14", ["r-mes-works"]),
                          ("health-education", "IA/CPS/2026/52", ["r-inst-tenders"]),
                          ("independent-authority", "CG/ADM/2026/7", ["r-cg-tenders"])])
        self.assertEqual(out["trace"], {"citations": ["CLIP-1"], "issuer": "RWD-ALPHA", "tender_id": "RWD-A-2026-31",
                                        "register_edition": "2026-11-19", "deadline": "2026-12-17 15:00",
                                        "deadline_basis": "WEB-ISS-1"})
        self.assertEqual(out["gaps"], [["ED-HI-GAMMA", "hi", "INR 9600 per year"],
                                       ["ED-UR-DELTA", "ur", "INR 18000 per year"]])
        self.assertEqual(out["rollback"]["named"], {
            "AB-3": "autonomous-only/missing-from-search", "BDO-KAPPA:BDO-K/2026/4": "unconfirmed-lead",
            "ED-HI-GAMMA": "inaccessible: no archive for issues before 2026-12-01",
            "ED-UR-DELTA": "inaccessible: e-paper archive behind subscription", "MIN-ATT-1": "ministry-only/found"})
        self.assert_replay("b10-exit", run_exit, DEXIT, changed=lambda: run_exit(registers=F.issuer_registers(False)))

    def test_exit_withholds_unconfirmed_and_undocumented(self):
        lead = run_exit(registers=F.issuer_registers(False))
        self.assertEqual((lead["checks"]["print_traced"], lead["trace"], lead["offline_pass"]), (False, None, False))
        self.assertEqual(lead["rollback"]["named"]["RWD-ALPHA:RWD-A/2026/31"], "unconfirmed-lead")
        self.assertTrue(lead["checks"]["three_sectors"])
        gap = run_exit(reviews={"ED-HI-GAMMA": F.gap_reviews()["ED-HI-GAMMA"]})
        self.assertEqual((gap["checks"]["access_gaps_documented"], gap["gap_reason"]), (False, "gap-without-review"))
        self.assertEqual(gap["rollback"]["named"]["ED-UR-DELTA"], "inaccessible: e-paper archive behind subscription")
        board = run_exit(unit="Estate Wing")
        self.assertFalse(board["checks"]["three_sectors"])
        self.assertEqual(board["rollback"]["named"]["sector:independent-authority"], "withheld: own-board-conflict")
        undated = run_exit(ministry=dict(F.MINISTRY_LIST, edition=None))
        self.assertEqual((undated["checks"]["reconciled"], undated["roster_reason"]), (False, "undated-list"))
