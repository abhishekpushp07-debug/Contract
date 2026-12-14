"""B03 exit (offline): account for every window row, pass both identity controls, then score AAI or report its gap."""
from v3.b03 import exit_check as E
from v3.b03 import fixtures as F
from v3.b03.tests.base import B03Case

DEXIT = "65f8b758cccc8f8613547f521e679573de0667f19bae633ab0a33ba73d34fd5a"
PARENTS = {k: v for k, v in F.VSSC_PARENTS.items() if k != "E01/12"}


def run_exit(window=None, history=None):
    return E.exit_check(window or F.exit_window(), F.vssc_extension(), PARENTS,
                        [F.byculla_meeting(), F.byculla_meeting("recompressed")], F.aai_rows(), history,
                        F.PREVIOUS_PARTITION, "PART-2026-03-W1-r2")


class TestExitB03(B03Case):
    """B03-exit Every row is accounted for, both identity controls hold and the AAI gap is reported."""

    def test_exit_offline(self):
        out = run_exit()
        self.assertEqual(out["rows"]["counts"], {"accepted": 3, "excluded": 3, "duplicate": 1, "unresolved": 1})
        self.assertEqual((out["rows"]["rows"], out["window_accounted"], out["rows"]["ledger_match"]), (8, True, True))
        self.assertEqual(out["one_document_two_notices"], {"files": 1, "pass": True,
                                                           "parents": ["SYN-VSSC-INV-E02-41", "SYN-VSSC-INV-E03-49"]})
        self.assertEqual(out["two_documents_one_event"], {"events": 1, "documents": 2, "invitations": 1, "pass": True})
        self.assertEqual(out["aai"], {"status": "unavailable", "detail": "independent-history-absent"})
        self.assertTrue(out["offline_pass"])
        self.assertEqual(out["partition"], {"serving": "PART-2026-03-W1-r2", "held": None})
        self.assert_replay("b03-exit", run_exit, DEXIT)

    def test_exit_scores_aai_when_history_exists(self):
        out = run_exit(history=F.aai_history(F.aai_rows()))
        self.assertEqual(out["aai"], {"status": "compared", "detail": "143/145"})

    def test_exit_gap_detected(self):
        rows, records, ledger = F.exit_window()
        rows[7].pop("exclusion_code")
        out = run_exit((rows, records, ledger))
        self.assertEqual(out["rows"]["unclassified"], ["X-08"])
        self.assertFalse(out["window_accounted"])
        self.assertFalse(out["offline_pass"])
        self.assertEqual(out["partition"], {"serving": "PART-2026-03-W1-r1", "held": "PART-2026-03-W1-r2"})
