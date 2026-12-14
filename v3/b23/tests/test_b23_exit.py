"""B23 exit (offline): four jurisdictions, local authorities across legacy names and a district-only tender."""
from v3.b23 import exit_check as X
from v3.b23 import fixtures as F
from v3.b23.common import digest
from v3.b23.tests.base import B23Case

DEXIT = "2e6915a1d3500d2901310cc2ff0a355aed73f0159e91100e458207646b0d255a"


def run_exit(uncertain=False, complete=True, capture=None, drop_ut=False):
    return X.exit_check(F.samples(drop_ut), F.gaps(drop_ut), F.JURIS_ALIASES, F.exit_notices(uncertain), F.ALIASES,
                        F.ROSTERS, F.PAST_NAMES, F.VERIFIED, F.listed_missing(both_names=True), "2026-11-15",
                        capture or F.DISTRICT_CAPTURE, F.state_index(complete))


class TestExitB23(B23Case):
    """B23-exit Four jurisdictions verify, legacy names keep local authorities, a district-only tender is shown."""

    def test_exit_offline(self):
        out = run_exit()
        self.assertEqual(out["checks"], {"four_jurisdictions": True, "single_merged_ut": True,
                                         "legacy_names_preserved": True, "district_tender_absent": True})
        self.assertTrue(out["offline_pass"])
        self.assertEqual(out["absence"], "confirmed-absent")
        self.assertEqual([(t["division"], t["district"], t["original_spelling"]) for t in out["tenders"]],
                         [("DNHDD-PWD-DIV-SLV", "DNHDD-D-DNH", "U.T. of Dadra & Nagar Haveli"),
                          ("DNHDD-PWD-DIV-DMN", "DNHDD-D-DMN", "Daman"), ("DNHDD-PWD-DIV-DIU", "DNHDD-D-DIU", "Diu")])
        self.assertEqual(out["rollback"]["held"], [])
        self.assert_replay("b23-exit", run_exit, DEXIT)

    def test_exit_absence_needs_evidence(self):
        partial = run_exit(complete=False)
        self.assertEqual(partial["absence"], "held-insufficient-evidence")
        self.assertFalse(partial["offline_pass"])
        unsigned = run_exit(capture=dict(F.DISTRICT_CAPTURE, evidence={"kind": "aggregator-copy"}))
        self.assertEqual(unsigned["absence"], "held-insufficient-evidence")
        listed = run_exit(capture=dict(F.DISTRICT_CAPTURE, ref="JDA / 2026-27 / 32"))
        self.assertEqual(listed["absence"], "present")
        self.assertEqual(partial["checks"]["four_jurisdictions"], True)

    def test_exit_rollback_holds_uncertain_match(self):
        original = run_exit()
        out = run_exit(uncertain=True)
        self.assertEqual([(h["notice"], h["reason"]) for h in out["rollback"]["held"]],
                         [("SYN-DNHDD-X4", "unknown-district-alias")])
        self.assertEqual(out["rollback"]["held"][0]["row_digest"], digest(F.exit_notices(True)[3]))
        self.assertEqual((out["rollback"]["registry_rows"], out["rollback"]["registry_digest"]),
                         (4, digest(F.exit_notices(True))))
        self.assertEqual(out["tenders"], original["tenders"])
        self.assertTrue(out["checks"]["single_merged_ut"])
        gap = run_exit(drop_ut=True)
        self.assertEqual((gap["checks"]["four_jurisdictions"], gap["jurisdictions"]["DNHDD"]),
                         (False, "absent-without-reason"))
