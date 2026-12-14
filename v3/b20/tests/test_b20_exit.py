"""B20 exit (offline): every Bihar district start, a direct eProc2 notice and change, BSPTCL and Muzaffarpur cases,
UP, MP and Chhattisgarh register audits, and the rollback that withholds only failed channels."""
from v3.b20 import exit_check as X
from v3.b20 import fixtures as F
from v3.b20.common import digest
from v3.b20.tests.base import B20Case

DEXIT = "bc6351d88919621ed9288fba95fbf30b4a0278fae15e2ade0678eb9eccd0145f"


class TestExitB20(B20Case):
    """B20-exit Offline exit on synthetic captures; real windows, notices and registers remain field evidence."""

    def run_exit(self, ledger=None, **kwargs):
        return X.exit_check(F.exit_parts(**kwargs), ledger or self.ledger())

    def test_exit_offline(self):
        out, receipt = self.run_exit()
        self.assertEqual(receipt, "written")
        self.assertEqual(out["checks"], {"bihar_38_districts": True, "direct_eproc2_chain": True,
                                         "buyer_site_not_eproc2_coverage": True, "bsptcl_case": True,
                                         "muzaffarpur_case": True, "up_registers_audited": True,
                                         "mp_registers_audited": True, "cg_registers_audited": True})
        self.assertTrue(out["offline_pass"])
        self.assertEqual(out["districts"], {"count": 38, "checks": 76, "available": 38, "counts": {
            "current": {"board": 38}, "archive": {"board": 37, "unavailable": 1}}})
        self.assertEqual(out["bsptcl"]["nit46_deadline"], "2026-12-21T15:00")
        self.assertEqual((out["up_outside_state"], out["mp_records"], out["cg_route_gaps"]),
                         (["LDA/EE-5/2026-27/121"], 2, []))
        self.assertEqual(out["withheld"], ["district:Sheohar:archive:unavailable"])
        self.assertEqual(digest(out), DEXIT)

    def test_exit_rollback(self):
        original, _ = self.run_exit()
        out, receipt = self.run_exit(deny_amendment="AMD-02", silent_archive="Muzaffarpur")
        self.assertEqual(receipt, "written")
        self.assertFalse(out["offline_pass"])
        self.assertEqual({k for k, v in out["checks"].items() if not v}, {"direct_eproc2_chain", "muzaffarpur_case"})
        self.assertEqual(out["withheld"], ["district:Muzaffarpur:archive:returns-current",
                                           "district:Sheohar:archive:unavailable", "eproc2:amendments:denied",
                                           "eproc2:direct-chain"])
        self.assertEqual(out["available_districts"], original["available_districts"])
        self.assertEqual(len(out["available_districts"]), 38)
        self.assertEqual(out["eproc2"]["change_coverage"], "unproven")
        for key in ("bsptcl", "up_outside_state", "mp_records", "cg_route_gaps", "local_omissions"):
            self.assertEqual(out[key], original[key])

    def test_exit_replay(self):
        ledger = self.ledger()
        first, r1 = self.run_exit(ledger)
        before = ledger.bytes()
        again, r2 = self.run_exit(ledger)
        self.assertEqual((r1, r2), ("written", "duplicate"))
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(ledger.bytes(), before)
        self.assertEqual(len(ledger.rows()), 1)
