"""B09 group 4 (oil, gas and manufacturing): A, B and A-prime runs on synthetic routes, panels, packages and tenants."""
from v3.b09 import fixtures as F
from v3.b09 import oilgas as G
from v3.b09.common import digest
from v3.b09.tests.base import B09Case

D16 = "27b6e3dac4898aa785474626bc0a59f9d56717db90440d44fbc322ff7d4c83da"
D17 = "2d20d6aedcc2a6f3eb00e11f32b70308dc3643a46f53bae329d68aa553be9cc9"
D18 = "ce5e66e18d2ef3bcd50e401a286877fb9d765c4468dee3528e867cfdfb1a4095"
D19 = "4f38156acd098947236206bdf53673ef31393916cb4b95590a6a8fc3f4f728b7"
D20 = "d40c12eef5f99da1815fa92438c3c5de28ce0332f2451d07db14ab1c51afe234"
DG4 = "c4525df69d5d8c1f602466b214a71560f85ebe5cc0278fa08faa35651a37abbe"


def run_16(bpcl_pending=False, companies=None):
    return G.oil_routes(companies or F.OIL_COMPANIES, F.oil_terms(bpcl_pending), F.OIL_CHECKS, F.AT)


def run_17(indicative=False, docs=None):
    return G.document_purpose(docs or F.panel_docs(indicative))


def run_18(second_unit="Hydrocracker Unit", schedules=None):
    return G.refinery_packages(F.refinery_covers(second_unit), schedules or F.REFINERY_SCHEDULES)


def run_19(minimum=True, agreement=None):
    return G.framework_terms(agreement or F.framework(minimum))


def run_20(second=False, observations=None):
    return G.tenant_scopes(F.PLATFORM, F.platform_tenants(second), F.PLATFORM_TERMS, observations or F.PLATFORM_OBS,
                           F.platform_plans(second), F.AT)


def run_g4(indicative=False):
    return G.panel_view(F.panel_docs(indicative), F.refinery_covers(), F.REFINERY_SCHEDULES, F.framework(False),
                        (F.PLATFORM, F.platform_tenants(True), F.PLATFORM_TERMS, F.PLATFORM_OBS, F.platform_plans(True),
                         F.AT))


class TestB09_16(B09Case):
    """B09.16 Four oil and gas routes, each judged from its own terms snapshot and last good check."""

    def test_a_original(self):
        out = run_16()
        self.assertEqual({k: v["status"] for k, v in out["routes"].items()},
                         {"ONGC": "verified", "IOC": "verified", "BPCL": "verified", "GAIL": "unchecked"})
        self.assertEqual(out["routes"]["IOC"]["access_basis"], "ioc-terms")
        self.assertEqual(digest(out), D16)

    def test_b_changed(self):
        original = run_16()
        out = run_16(bpcl_pending=True)
        bpcl = out["routes"]["BPCL"]
        self.assertEqual((bpcl["status"], bpcl["access"], bpcl["last_success"]), ("pending", "no_grant", "2026-12-08"))
        self.assertEqual(out["verified"], ["IOC", "ONGC"])
        for k in ("ONGC", "IOC", "GAIL"):
            self.assertEqual(out["routes"][k], original["routes"][k])
        shared = F.OIL_COMPANIES[:3] + [dict(F.OIL_COMPANIES[3], url="https://ioc.invalid/tenders/")]
        err = self.rejected(run_16, True, shared)
        self.assertEqual((err.reason, err.detail["companies"]), ("route-shared", ["IOC", "GAIL"]))

    def test_a_replay(self):
        self.assert_replay("b09-16", run_16, D16, changed=lambda: run_16(bpcl_pending=True))


class TestB09_17(B09Case):
    """B09.17 The panel stays qualification and its future-order figure stays indicative; only PO-77 buys."""

    def test_a_original(self):
        out = run_17()
        self.assertEqual({k: v["type"] for k, v in out["documents"].items()},
                         {"EOI-12": "qualification", "PO-77": "purchase"})
        self.assertEqual((out["purchases"], out["documents"]["PO-77"]["estimate"]), (["PO-77"], "4000000"))
        self.assertIsNone(out["documents"]["EOI-12"]["indicative_future_orders"])
        self.assertEqual(digest(out), D17)

    def test_b_changed(self):
        original = run_17()
        out = run_17(indicative=True)
        panel = out["documents"]["EOI-12"]
        self.assertEqual((panel["type"], panel["indicative_future_orders"], panel["estimate"],
                          panel["purchase_opportunity"]), ("qualification", "50000000", None, False))
        self.assertEqual(out["purchases"], ["PO-77"])
        self.assertEqual(out["documents"]["PO-77"], original["documents"]["PO-77"])
        blank = F.panel_docs(True)
        blank[0]["purpose"] = ""
        err = self.rejected(run_17, docs=blank)
        self.assertEqual((err.reason, err.detail["document"]), ("purpose-unstated", "EOI-12"))

    def test_a_replay(self):
        self.assert_replay("b09-17", run_17, D17, changed=lambda: run_17(indicative=True))


class TestB09_18(B09Case):
    """B09.18 Cover fields and the matching schedule fix unit, scope and package for each turnaround job."""

    def test_a_original(self):
        out = run_18()
        self.assertEqual({k: (v["unit"], v["scope"], v["schedule"]) for k, v in out.items()},
                         {"TA-2027-CDU-04": ("Crude Distillation Unit", "Turnaround maintenance of heat exchangers",
                                             "synthetic schedule B-04"),
                          "TA-2027-HCU-02": ("Hydrocracker Unit", "Turnaround maintenance of reactor internals",
                                             "synthetic schedule B-02")})
        self.assertEqual(digest(out), D18)

    def test_b_changed(self):
        original = run_18()
        out = run_18("Diesel Hydrotreater Unit")
        second = out["TA-2027-HCU-02"]
        self.assertEqual(second["unit"], "Diesel Hydrotreater Unit")
        self.assertEqual({k: v for k, v in second.items() if k != "unit"},
                         {k: v for k, v in original["TA-2027-HCU-02"].items() if k != "unit"})
        self.assertEqual(out["TA-2027-CDU-04"], original["TA-2027-CDU-04"])
        wrong = dict(F.REFINERY_SCHEDULES, **{"TA-2027-HCU-02": dict(F.REFINERY_SCHEDULES["TA-2027-HCU-02"],
                                                                     work="Turnaround of furnace tubes")})
        err = self.rejected(run_18, "Diesel Hydrotreater Unit", wrong)
        self.assertEqual((err.reason, err.detail["package"]), ("schedule-scope-mismatch", "TA-2027-HCU-02"))

    def test_a_replay(self):
        self.assert_replay("b09-18", run_18, D18, changed=lambda: run_18("Diesel Hydrotreater Unit"))


class TestB09_19(B09Case):
    """B09.19 Ceiling and rates are kept; commitment stays empty unless a minimum clause says otherwise."""

    def test_a_original(self):
        out = run_19()
        self.assertEqual((out["ceiling"], [r["rate"] for r in out["rates"]]), ("25000000", ["4500", "6250"]))
        self.assertEqual((out["committed"]["quantity"], out["committed"]["unit"], out["commitment"]),
                         (400, "units", "explicit-minimum"))
        self.assertIsNone(out["guaranteed_value"])
        self.assertEqual(digest(out), D19)

    def test_b_changed(self):
        original = run_19()
        out = run_19(minimum=False)
        self.assertEqual((out["committed"], out["commitment"], out["guaranteed_value"]), (None, "none", None))
        self.assertEqual((out["ceiling"], out["rates"]), (original["ceiling"], original["rates"]))
        bad = dict(F.framework(False), ceiling="as per schedule")
        err = self.rejected(run_19, agreement=bad)
        self.assertEqual((err.reason, err.detail["agreement"]), ("ceiling-unreadable", "RC-SYN-2026-11"))

    def test_a_replay(self):
        self.assert_replay("b09-19", run_19, D19, changed=lambda: run_19(minimum=False))


class TestB09_20(B09Case):
    """B09.20 Grants and look histories are keyed by host, tenant and route, so a new tenant starts empty."""

    def test_a_original(self):
        out = run_20()
        ioc = out["scopes"]["etender-shared.invalid|TEN-IOC|tenders"]
        self.assertEqual((ioc["decision"], ioc["history"]), ("allow", ["2026-12-01", "2026-12-08"]))
        self.assertEqual(out["plans"], {"TEN-IOC|tenders": "allowed", "TEN-IOC|corrigenda": "allowed"})
        self.assertEqual(digest(out), D20)

    def test_b_changed(self):
        original = run_20()
        out = run_20(second=True)
        gail = out["scopes"]["etender-shared.invalid|TEN-GAIL|tenders"]
        self.assertEqual((gail["decision"], gail["reason"], gail["history"]), ("pending", "no_grant", []))
        self.assertEqual(out["plans"]["TEN-GAIL|tenders"], "refused:rights-pending")
        for k, v in original["scopes"].items():
            self.assertEqual(out["scopes"][k], v)
        self.assertNotEqual(gail["key"], out["scopes"]["etender-shared.invalid|TEN-IOC|tenders"]["key"])
        loose = F.PLATFORM_OBS + [{"id": "PO-9", "platform": F.PLATFORM, "tenant": None, "route": "tenders",
                                   "date": "2026-12-09"}]
        err = self.rejected(run_20, True, loose)
        self.assertEqual((err.reason, err.detail["observation"]), ("unscoped-observation", "PO-9"))

    def test_a_replay(self):
        self.assert_replay("b09-20", run_20, D20, changed=lambda: run_20(second=True))


class TestGroupB09_4(B09Case):
    """B09-4 With purchases and packages beside it on one platform, the panel is still qualification."""

    def test_group_scenario(self):
        out = run_g4()
        self.assertEqual(out["documents"]["EOI-12"], {"type": "qualification", "indicative_value": None})
        self.assertEqual(out["purchase_count"], 3)
        self.assertEqual(out["framework_commitment"], "none")
        self.assertEqual(out["plans"]["TEN-GAIL|tenders"], "refused:rights-pending")
        changed = run_g4(indicative=True)
        self.assertEqual(changed["documents"]["EOI-12"]["type"], "qualification")
        self.assertEqual(changed["purchase_count"], 3)
        self.assert_review("B09-4", run_g4, lambda: run_g4(True), ["documents.EOI-12.indicative_value"])
        self.assert_replay("b09-g4", run_g4, DG4, changed=lambda: run_g4(True))
