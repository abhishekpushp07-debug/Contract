"""B22 exit (offline): four UT local footprints, national offices in the same cities, two similar titles from
different issuers, and the rollback that quarantines uncertain locations and unknown issuers."""
from v3.b22 import exit_check as E
from v3.b22 import fixtures as F
from v3.b22.common import digest
from v3.b22.tests.base import B22Case

DEXIT = "51a3e721fe31e97d856be28bc709d30ea6261816fc6bf42fb8b899a9f8ad72c4"
DROLLBACK = "83754a16acead03ed747201e7d3852af114a17ec8657db99e3d1d334b87569a5"


class TestExitB22(B22Case):
    """B22-exit Offline exit on synthetic registers and samples; real per-area evidence remains field work."""

    def run_exit(self, ledger=None, uncertain=False):
        return E.exit_check(F.exit_parts(uncertain), F.registry(), F.UT_AREAS, F.UT_CITIES, F.AUTHORITIES,
                            ledger or self.ledger())

    def test_exit_offline(self):
        out, receipt = self.run_exit()
        self.assertEqual(receipt, "written")
        self.assertTrue(out["offline_pass"])
        self.assertEqual(out["footprint"], {"CH": ["ch:eng", "gov:MCC"], "DL": ["dl:djb", "gov:MCD"],
                                            "JK": ["gov:MC-ANT", "jk:pwd"], "LA": ["la:pwd", "lahdc-k:works"]})
        self.assertEqual(out["national_same_city"], {"CH": ["in:cpwd-chd"], "DL": ["in:cpwd-nd3", "in:ndmc"],
                                                     "JK": ["in:cpwd-sxr"], "LA": ["in:cpwd-leh"]})
        self.assertEqual(out["other_governments_in_city"]["CH"], ["gov:PB"])
        self.assertEqual(sorted(out["titles"]), ["gov:MCD|2026_MCD_300990_1", "in:ndmc|2026_NDMC_302001_1"])
        self.assertEqual(out["gap_log"], {"CH": ["ch:edu"], "DL": ["dl:doe"], "JK": ["jk:jsd-wd04"], "LA": ["la:ped"]})
        self.assertEqual(digest(out), DEXIT)

    def test_exit_rollback(self):
        original, _ = self.run_exit()
        out, receipt = self.run_exit(uncertain=True)
        self.assertEqual(receipt, "written")
        self.assertFalse(out["offline_pass"])
        self.assertEqual({k for k, v in out["checks"].items() if not v}, {"issuers_verified", "locations_certain"})
        self.assertEqual(out["quarantine"], {"issuers": ["X-LA4"], "locations": ["X-JK4"]})
        for key in ("footprint", "national_same_city", "gap_log", "titles"):
            self.assertEqual(out[key], original[key])
        self.assertEqual(digest(out), DROLLBACK)

    def test_exit_replay(self):
        ledger = self.ledger()
        first, r1 = self.run_exit(ledger)
        before = ledger.bytes()
        again, r2 = self.run_exit(ledger)
        self.assertEqual((r1, r2), ("written", "duplicate"))
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(ledger.bytes(), before)
        self.assertEqual(len(ledger.rows()), 1)
