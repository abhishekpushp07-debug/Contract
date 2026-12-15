"""B05 group 5 (central completeness): A, B and A-prime runs on synthetic boards, lists, mirrors and gaps."""
from v3.b05 import central as C
from v3.b05 import fixtures as F
from v3.b05.common import digest
from v3.b05.tests.base import B05Case

D21 = "293f69e74cbb54e067b5b3182f3d528430186b9668fee634c32dc7a45f882ca8"
D22 = "368b063039e079e06cb4da6013b5b7d98ca84ab3548da369a5df7226047400be"
D23 = "716a71a5cc3e46c5686fde3ff2d957b1ba1eefacd2fd91e36014dd32bbec8671"
D24 = "ec07917c0bd0ab80c62e4a0e595d869763d81b1dc2f71f141ed46980e25782cc"
D25 = "1a830e290af124d31062b5c968117bf5db2249791c07902b9dcfa563bd809f5a"
DG5 = "720a665461d86e4c04c8cead4df4c254fd6fac4e74d957efa0876baccbccdef8"
R = "%d/EE/SJHD/2026-27"


def run_21(drop=()):
    return C.reconcile_board(F.department_board(), F.cppp_results(drop), F.PERIOD)


def run_22(illustrative=False):
    return C.ministry_count(F.ministry_documents(illustrative))


def run_23(swap=False):
    return C.reconcile_divisions(F.cpwd_tree(), F.division_lists(swap), F.DIVISION_OBSERVED, F.ISSUE_DATES)


def run_24(republish=False):
    return C.merge_mirrors(F.mirror_records(republish))


def run_25(close=None, fields=None):
    return C.gap_request(F.office_observations(close), F.GAP_MONTHS, fields or F.GAP_FIELDS)


def run_g5():
    board = run_21()
    observed = {"OFF-CPWD": board["both"] + [o["ref"] for o in board["board_only"]] + board["cppp_only"]}
    return {"departments": C.department_gaps(F.DEPARTMENTS, observed), "request": run_25()}


class TestB05_21(B05Case):
    """B05.21 A board invitation missing on CPPP appears in the dated reconciliation as a named omission."""

    def test_a_original(self):
        out = run_21()
        self.assertEqual(out["both"], [R % 61, R % 62, R % 63])
        self.assertEqual((out["board_only"], out["cppp_only"], out["outside_period"]), ([], [R % 64], [R % 58]))
        self.assertEqual(digest(out), D21)

    def test_b_changed(self):
        original = run_21()
        out = run_21(drop=(R % 62,))
        self.assertEqual(out["board_only"], [{"ref": R % 62, "url": F.BOARD + "/nit-62.pdf", "office": "DIV-SJHD",
                                              "observed_at": "2026-09-01T10:00Z", "status": "missing-on-cppp"}])
        self.assertEqual(out["both"], [R % 61, R % 63])
        self.assertEqual(out["frozen"]["board_digest"], original["frozen"]["board_digest"])
        self.assertNotEqual(out["frozen"]["cppp_digest"], original["frozen"]["cppp_digest"])
        self.assertEqual(out["cppp_only"], original["cppp_only"])

    def test_a_replay(self):
        self.assert_replay("b05-21", run_21, D21)


class TestB05_22(B05Case):
    """B05.22 A threshold circular adds no open opportunity to the ministry count."""

    def test_a_original(self):
        out = run_22()
        self.assertEqual((out["open_opportunities"], out["tenders"]), (2, ["NIT_61_EE_SJHD.pdf", "NIT_63_EE_SJHD.pdf"]))
        self.assertEqual([(c["circular_no"], c["policy_date"], c["topics"]) for c in out["circulars"]],
                         [("SYN-PPD/2026/19", "12.08.2026", ["threshold"])])
        self.assertEqual(digest(out), D22)

    def test_b_changed(self):
        original = run_22()
        out = run_22(illustrative=True)
        self.assertEqual(out["open_opportunities"], 2)
        self.assertEqual(out["tenders"], original["tenders"])
        self.assertEqual(out["circulars"][0]["missing"], ["invitation", "issuer"])
        self.assertEqual(out["circulars"][0]["circular_no"], "SYN-PPD/2026/19")

    def test_a_replay(self):
        self.assert_replay("b05-22", run_22, D22)


class TestB05_23(B05Case):
    """B05.23 Two divisions in different states are each compared against their own dated office list."""

    def test_a_original(self):
        out = run_23()
        self.assertEqual(out["DIV-SJHD"], {"list": "SYN-LIST-SJHD-2026-08", "state": "Delhi", "dated": "2026-09-01",
                                           "listed": 4, "missing": [R % 62], "unlisted": []})
        self.assertEqual((out["DIV-BCD2"]["state"], out["DIV-BCD2"]["missing"]), ("Karnataka", []))
        self.assertEqual(digest(out), D23)

    def test_b_changed(self):
        ledger = self.ledger()
        self.assertEqual(ledger.put("divisions-2026-08", run_23()), "written")
        receipt = ledger.bytes()
        swapped = F.division_lists(swap=True)
        self.assertEqual([len(l["ids"]) for l in swapped], [4, 4])
        err = self.rejected(run_23, swap=True)
        self.assertEqual((err.reason, err.detail), ("list-office-mismatch", {"divisions": ["DIV-BCD2", "DIV-SJHD"]}))
        one_state = F.division_lists()
        one_state[1]["state"] = "Delhi"
        self.assertEqual(self.rejected(C.reconcile_divisions, F.cpwd_tree(), one_state, F.DIVISION_OBSERVED,
                                       F.ISSUE_DATES).reason, "same-state")
        self.assertEqual(ledger.bytes(), receipt)

    def test_a_replay(self):
        self.assert_replay("b05-23", run_23, D23)


class TestB05_24(B05Case):
    """B05.24 A ministry mirror of a divisional invitation adds a citation, not an opportunity."""

    def test_a_original(self):
        out = run_24()
        self.assertEqual(out["count"], 2)
        first = [o for o in out["opportunities"].values() if o["nit"] == R % 61][0]
        self.assertEqual((first["original"], [c["source"] for c in first["citations"]]),
                         (F.BOARD + "/nit-61.pdf", ["office", "ministry"]))
        self.assertEqual(out["mirrors_without_original"], [])
        self.assertEqual(digest(out), D24)

    def test_b_changed(self):
        original = run_24()
        out = run_24(republish=True)
        self.assertEqual(out["count"], 2)
        key = [k for k, o in out["opportunities"].items() if o["nit"] == R % 61][0]
        self.assertEqual([c["url"] for c in out["opportunities"][key]["citations"]][-1],
                         "https://mohua.gov.invalid/tenders/cpwd-61-republished")
        self.assertEqual(len(out["opportunities"][key]["citations"]), 3)
        other = [k for k, o in out["opportunities"].items() if o["nit"] == R % 63][0]
        self.assertEqual(out["opportunities"][other], original["opportunities"][other])

    def test_a_replay(self):
        self.assert_replay("b05-24", run_24, D24)


class TestB05_25(B05Case):
    """B05.25 The unsent export request names unresolved offices, missing periods and public fields."""

    def test_a_original(self):
        out = run_25()
        self.assertEqual((out["status"], out["sent"], out["recipient"]), ("draft-unsent", False, None))
        self.assertEqual([(o["office"], o["missing"]) for o in out["offices"]],
                         [("DIV-ANNEX", [["2026-04", "2026-09"]]), ("DIV-BCD2", [["2026-06", "2026-07"]]),
                          ("DIV-NDD4", [["2026-05", "2026-06"], ["2026-08", "2026-09"]])])
        self.assertEqual((out["fields"], out["verified"]), (F.GAP_FIELDS, ["DIV-SJHD"]))
        self.assertEqual(digest(out), D25)

    def test_b_changed(self):
        original = run_25()
        out = run_25(close=("DIV-BCD2", "2026-07"))
        self.assertEqual(out["offices"][1], {"office": "DIV-BCD2", "missing": [["2026-06", "2026-06"]], "months": 1})
        self.assertEqual(out["offices"][0], original["offices"][0])
        self.assertEqual(out["offices"][2], original["offices"][2])
        self.assertEqual((out["status"], out["sent"]), ("draft-unsent", False))
        err = self.rejected(run_25, fields=F.GAP_FIELDS + ["bidder_contact"])
        self.assertEqual((err.reason, err.detail), ("non-public-field", {"fields": ["bidder_contact"]}))

    def test_a_replay(self):
        self.assert_replay("b05-25", run_25, D25)


class TestGroupB05_5(B05Case):
    """B05-5 Departments nobody observed are listed by ID as gaps, never dropped from the count."""

    def test_group(self):
        out = run_g5()
        self.assertEqual(out["departments"]["observed"], {"OFF-CPWD": 4})
        self.assertEqual(out["departments"]["gaps"], [
            {"department": "OFF-DOE", "name": "Directorate of Estates", "reason": "unobserved"},
            {"department": "OFF-LDO", "name": "Land and Development Office", "reason": "unobserved"}])
        self.assertTrue(out["departments"]["named"])
        self.assertEqual(out["departments"]["coverage"], "1 of 3 observed")
        self.assertEqual(out["request"]["offices"][0]["office"], "DIV-ANNEX")
        self.assert_replay("b05-g5", run_g5, DG5)
