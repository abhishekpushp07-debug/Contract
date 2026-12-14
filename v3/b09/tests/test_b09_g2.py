"""B09 group 2 (mining and metals): A, B and A-prime runs on synthetic registers, boards, notices, sites and auctions."""
from v3.b09 import fixtures as F
from v3.b09 import mining as M
from v3.b09.common import digest
from v3.b09.tests.base import B09Case

D06 = "f24b66580f639aee05a41cf201965058344de97c7a2b9f182919db1d8621fa49"
D07 = "d6b0cf34ef7f5188cdf3bb1a89594418f61a73766c1ffa02adc4741b79647b8b"
D08 = "5bf67cf7d3ac1d4552a2865dcc445f82ab23c695181502c053a0631859b70934"
D09 = "5f37e8da3953da9e409e9b1676e9c2651b3fcea342a47e5cb5de1dbbaa166daa"
D10 = "641111b8e368de6714d167502395674fac1656943019978afba708c95c413f15"
DG2 = "95f2d252cb53346f2a653653a5101f01ea72f208254421f10bc0d17fcb96d3f5"


def run_06(omit=False, subs=None):
    return M.compare_registers(F.group_register(omit), subs or F.subsidiary_registers())


def run_07(steel_down=False, samples=None):
    return M.board_coverage(F.BOARDS, F.board_register(steel_down), F.BOARD_TERMS, samples or F.BOARD_SAMPLES, F.AT)


def run_08(sale=False, notices=None):
    return [M.classify_mining_notice(n) for n in (notices or F.mining_notices(sale))]


def run_09(second_mine=False, contract=None):
    return M.site_rows(contract or F.mining_contract(second_mine))


def run_10(ore_sale=False, rows=None):
    return M.auction_direction(rows or F.auctions(ore_sale))


def run_g2(sale=False):
    return M.mining_board_view(F.group_register(), F.subsidiary_registers(), F.mining_notices(sale),
                               [F.mining_contract()], F.auctions())


class TestB09_06(B09Case):
    """B09.06 Rows absent from the group register surface per issuer instead of disappearing."""

    def test_a_original(self):
        out = run_06()
        self.assertEqual(out["subsidiary_only"], {"NCL": ["NCL|NCL/SYN/2026/0307|lot 1"]})
        self.assertEqual(out["group_only"], ["CIL|CIL/HQ/SYN/2026/0003|lot 1"])
        self.assertEqual(len(out["matched"]), 4)
        self.assertIn("MCL|MCL/SYN/2026/0012|lot 1", out["matched"])
        self.assertEqual(digest(out), D06)

    def test_b_changed(self):
        original = run_06()
        out = run_06(omit=True)
        self.assertEqual(out["subsidiary_only"], {"MCL": ["MCL|MCL/SYN/2026/0019|lot 2"],
                                                  "NCL": ["NCL|NCL/SYN/2026/0307|lot 1"]})
        self.assertEqual(out["visible_misses"], 2)
        self.assertEqual(sorted(set(original["matched"]) - set(out["matched"])), ["MCL|MCL/SYN/2026/0019|lot 2"])
        self.assertIn("MCL|MCL/SYN/2026/0019|lot 1", out["matched"])
        self.assertEqual(out["group_only"], original["group_only"])
        self.assertEqual(out["subsidiary_dates"], original["subsidiary_dates"])
        wrong = F.subsidiary_registers()
        wrong[1]["rows"].append({"issuer": "MCL", "reference": "MCL/SYN/2026/0099", "lot": "1"})
        err = self.rejected(run_06, True, wrong)
        self.assertEqual((err.reason, err.detail["snapshot"], err.detail["issuer"]), ("issuer-mismatch", "NCL", "MCL"))

    def test_a_replay(self):
        self.assert_replay("b09-06", run_06, D06, changed=lambda: run_06(omit=True))


class TestB09_07(B09Case):
    """B09.07 Board credit needs availability, a granted decision and a dated sample, board by board."""

    def test_a_original(self):
        out = run_07()
        self.assertEqual(out["credited"], {"NMDC": 2, "STEEL-1": 1})
        self.assertEqual((out["boards"]["BRD-STL2"]["reason"], out["boards"]["BRD-STL2"]["access"]),
                         ("access-pending", "no_grant"))
        self.assertEqual(out["by_sector"], {"mining": {"NMDC": 2}, "steel": {"STEEL-1": 1, "STEEL-2": 0}})
        self.assertEqual(digest(out), D07)

    def test_b_changed(self):
        original = run_07()
        out = run_07(steel_down=True)
        s1 = out["boards"]["BRD-STL1"]
        self.assertEqual((s1["credit"], s1["reason"], s1["verified_listings"]), ("none", "board-unavailable", 0))
        self.assertEqual(out["credited"], {"NMDC": 2})
        self.assertEqual(out["by_sector"]["steel"], {"STEEL-1": 0, "STEEL-2": 0})
        self.assertEqual(out["uncredited"], ["BRD-STL1", "BRD-STL2"])
        self.assertEqual(out["boards"]["BRD-NMDC"], original["boards"]["BRD-NMDC"])
        self.assertEqual(out["boards"]["BRD-STL2"], original["boards"]["BRD-STL2"])
        cross = dict(F.BOARD_SAMPLES, **{"BRD-NMDC": {"date": "2026-12-06", "listings": [
            {"ref": "STL1/SYN/26/007", "issuer": "STEEL-1"}]}})
        err = self.rejected(run_07, True, cross)
        self.assertEqual((err.reason, err.detail["board"]), ("cross-board-listing", "BRD-NMDC"))

    def test_a_replay(self):
        self.assert_replay("b09-07", run_07, D07, changed=lambda: run_07(steel_down=True))


class TestB09_08(B09Case):
    """B09.08 Payer and scope with a cited clause decide works or sale; the shared listing page decides nothing."""

    def test_a_original(self):
        out = run_08()
        self.assertEqual([(r["id"], r["kind"], r["procurement"]) for r in out],
                         [("MCL-NIT-0012", "works", True), ("MCL-EA-0040", "sale", False),
                          ("NCL-NIT-0301", "works", True)])
        self.assertEqual(out[0]["category"], ["works", "construction", "civil", "road"])
        self.assertEqual(out[0]["basis"], F.PAY_WORKS["clause"])
        self.assertEqual(out[0]["listed_on"], out[1]["listed_on"])
        self.assertEqual(digest(out), D08)

    def test_b_changed(self):
        original = run_08()
        out = run_08(sale=True)
        self.assertEqual((out[0]["kind"], out[0]["procurement"], out[0]["category"], out[0]["basis"]),
                         ("sale", False, None, F.PAY_SALE["clause"]))
        self.assertEqual(out[1:], original[1:])
        mixed = F.mining_notices(True)
        mixed[0]["payment"] = F.PAY_WORKS
        err = self.rejected(run_08, notices=mixed)
        self.assertEqual((err.reason, err.detail["notice"]), ("direction-scope-conflict", "MCL-NIT-0012"))
        silent = F.mining_notices()
        silent[0]["payment"] = None
        self.assertEqual(self.rejected(run_08, notices=silent).reason, "payment-direction-unstated")

    def test_a_replay(self):
        self.assert_replay("b09-08", run_08, D08, changed=lambda: run_08(sale=True))


class TestB09_09(B09Case):
    """B09.09 Worksite districts come from annexure rows; the HQ district is stored apart."""

    def test_a_original(self):
        out = run_09()
        self.assertEqual([(s["role"], s["name"], s["district"]) for s in out["sites"]],
                         [("mine", "Mine Alpha OCP (synthetic)", "District K"),
                          ("plant", "Washery Delta (synthetic)", "District K")])
        self.assertEqual(out["worksite_districts"], ["District K"])
        self.assertEqual(out["hq"]["district"], "District H")
        self.assertEqual(digest(out), D09)

    def test_b_changed(self):
        original = run_09()
        out = run_09(second_mine=True)
        self.assertEqual(out["by_role"]["mine"], ["Mine Alpha OCP (synthetic)", "Mine Epsilon UG (synthetic)"])
        self.assertEqual(out["worksite_districts"], ["District K", "District L"])
        self.assertNotIn("District H", out["worksite_districts"])
        self.assertEqual(out["sites"][:2], original["sites"])
        self.assertEqual(out["hq"], original["hq"])
        bare = F.mining_contract(True)
        bare["annexure"] = []
        err = self.rejected(run_09, contract=bare)
        self.assertEqual((err.reason, err.detail["contract"]), ("no-site-annexure", "MCL-NIT-0012"))

    def test_a_replay(self):
        self.assert_replay("b09-09", run_09, D09, changed=lambda: run_09(second_mine=True))


class TestB09_10(B09Case):
    """B09.10 Who pays decides the direction; enterprise-receives auctions leave the purchase tally."""

    def test_a_original(self):
        out = run_10()
        self.assertEqual((out["purchase_count"], out["purchases"], out["sales"]),
                         (2, ["EA-LUMPS", "RA-BELTS"], ["EA-FINES"]))
        self.assertEqual(digest(out), D10)

    def test_b_changed(self):
        original = run_10()
        out = run_10(ore_sale=True)
        self.assertEqual((out["purchase_count"], out["purchases"], out["sales"]),
                         (1, ["RA-BELTS"], ["EA-FINES", "EA-LUMPS"]))
        self.assertEqual(out["auctions"]["EA-LUMPS"]["direction"], "outbound-sale")
        for k in ("EA-FINES", "RA-BELTS"):
            self.assertEqual(out["auctions"][k], original["auctions"][k])
        silent = F.auctions(True)
        silent[1]["terms"] = {"payer": None, "clause": "synthetic term without a payer"}
        err = self.rejected(run_10, rows=silent)
        self.assertEqual((err.reason, err.detail["notice"]), ("payment-direction-unstated", "EA-LUMPS"))

    def test_a_replay(self):
        self.assert_replay("b09-10", run_10, D10, changed=lambda: run_10(ore_sale=True))


class TestGroupB09_2(B09Case):
    """B09-2 On a mixed sales-and-tenders board, sale rows never reach the works list or purchase tally."""

    def test_group_scenario(self):
        out = run_g2()
        self.assertEqual(out["works"], ["MCL-NIT-0012", "NCL-NIT-0301"])
        self.assertEqual(out["sales"], ["EA-FINES", "MCL-EA-0040"])
        self.assertFalse(set(out["works"]) & set(out["sales"]))
        self.assertEqual(out["procurement_count"], 4)
        self.assertEqual(out["sites"], {"MCL-NIT-0012": ["District K"]})
        self.assertEqual(out["register_misses"], {"NCL": ["NCL|NCL/SYN/2026/0307|lot 1"]})
        changed = run_g2(sale=True)
        self.assertNotIn("MCL-NIT-0012", changed["works"])
        self.assertIn("MCL-NIT-0012", changed["sales"])
        self.assertEqual(changed["procurement_count"], 3)
        self.assert_review("B09-2", run_g2, lambda: run_g2(True),
                           ["procurement_count", "sales", "sites.MCL-NIT-0012", "works"])
        self.assert_replay("b09-g2", run_g2, DG2, changed=lambda: run_g2(True))
