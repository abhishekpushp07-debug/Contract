"""B06 group 5 (GeM field audit): A, B and A-prime runs on synthetic NPL readings, registers, PINs and scope checks."""
from v3.b06 import field_audit as A
from v3.b06 import fixtures as F
from v3.b06.common import Rejected, digest
from v3.b06.tests.base import B06Case

D21 = "afc7f3bd5d32031e9709949077ea9a27e3c378ee059bfd67823d3a912e5f45dd"
D22 = "c860a103ddc7ce4b8e58f77e29e264ef1c92e7931af80f5469698b8224885b2f"
D23 = "5da5e6b7774e659b6fb423e66a0ccc824c38a7c23760110f105818ecff2570a7"
D24 = "2f9fef2f982f96d9b4fc0d7e971676534de1645430a11f4d55f0c6d90f3a7a23"
D25 = "02a6908527a3fa910d0e5c7a924d9e24ae89576a1e15a49672028bd73085f4c6"
DG5 = "def9c0e4358f9faf70603c3e197385147ee5df4db9bfd20dcd3032e9f6b1381a"
B1, B2 = F.NPL_DISPUTED
C1, C2 = F.NPL_CONTROLS


def run_21(pdf_first=False):
    return A.compare_readings(F.npl_readings(pdf_first=pdf_first))


def run_22(neighbour=False):
    return [A.reconcile_local(n, F.local_registers(neighbour)) for n in F.LOCAL_NOTICES]


def run_23(split=False):
    return A.geography(F.geo_bid(split), F.PINS)


def run_24(twelve_hour=False):
    compared = A.compare_readings(F.npl_readings(twelve_hour=twelve_hour))
    res = A.resolve(compared, A.control_evidence(compared, F.NPL_CONTROLS))
    return {"controls": {b: compared[b] for b in F.NPL_CONTROLS}, "disputed": res["disputed"], "refused": res["refused"]}


def run_25(extra=()):
    return A.scope_matrix(F.GEM_CATEGORIES, F.SCOPE_ROUTES, F.SCOPE_CHECKS + list(extra), F.BUYER_EXAMPLES)


class TestB06_21(B06Case):
    """B06.21 Both NPL list-versus-PDF discrepancies on 28 Dec 2026 stay disputed whatever the ingestion order."""

    def test_a_original(self):
        out = run_21()
        self.assertEqual((out[B1]["state"], out[B1]["values"]),
                         ("disputed", ["2026-12-28T13:00+05:30", "2026-12-28T16:00+05:30"]))
        self.assertEqual((out[B2]["state"], out[B2]["values"]),
                         ("disputed", ["2026-12-28T16:00+05:30", "2026-12-28T18:00+05:30"]))
        self.assertEqual(sorted(out[B1]["readings"]), ["npl-list", "npl-pdf"])
        self.assertEqual(out[B1]["resolution"], "pending-primary-verification")
        self.assertEqual(digest(out), D21)

    def test_b_changed(self):
        original, flipped = run_21(), run_21(pdf_first=True)
        self.assertEqual(F.npl_readings(pdf_first=True)[0]["source"], "npl-pdf")
        self.assertEqual(flipped[B1], original[B1])
        self.assertEqual(flipped[B2], original[B2])
        self.assertEqual(flipped[B1]["readings"], {"npl-list": "2026-12-28T13:00+05:30",
                                                   "npl-pdf": "2026-12-28T16:00+05:30"})
        self.assertEqual({b: flipped[b] for b in F.NPL_CONTROLS}, {b: original[b] for b in F.NPL_CONTROLS})
        again = F.npl_readings() + [dict(F.npl_readings()[0], raw="28-12-2026 16:00")]
        with self.assertRaises(Rejected) as caught:
            A.compare_readings(again)
        self.assertEqual((caught.exception.reason, caught.exception.detail["bid"]), ("same-source-conflict", B1))

    def test_a_replay(self):
        self.assert_replay("b06-21", run_21, D21)


class TestB06_22(B06Case):
    """B06.22 A municipal GeM notice is matched only through that council's own dated register."""

    def test_a_original(self):
        out = run_22()
        self.assertEqual([(r["notice"], r["status"], r["authority"], r["code"]) for r in out],
                         [("N-RMC", "reconciled", "SYN-ULB-0412", "ULB-0412"),
                          ("N-SDB", "reconciled", "SYN-DB-0090", "DB-0090")])
        self.assertEqual(digest(out), D22)

    def test_b_changed(self):
        original, out = run_22(), run_22(neighbour=True)
        self.assertEqual((out[0]["status"], out[0]["authority"]), ("reconciled", "SYN-ULB-0412"))
        self.assertEqual(out[0]["rejected_candidates"], [{"authority": "SYN-ULB-0413",
                                                          "failed": ["bid-not-on-register", "office-differs"]}])
        self.assertEqual(out[1], original[1])
        loose = dict(F.LOCAL_NOTICES[0], bid="GEM/2026/B/9900529")
        self.assertEqual(A.reconcile_local(loose, F.local_registers(True))["status"], "unresolved")
        early = dict(F.LOCAL_NOTICES[0], on="2020-01-15")
        self.assertIn("code-not-valid-on-date",
                      A.reconcile_local(early, F.local_registers())["rejected_candidates"][0]["failed"])

    def test_a_replay(self):
        self.assert_replay("b06-22", run_22, D22)


class TestB06_23(B06Case):
    """B06.23 A delivery district that differs from headquarters stays with its consignee and items."""

    def test_a_original(self):
        out = run_23()
        self.assertEqual(out["office_district"], "Patna")
        self.assertEqual([(l["line"], l["district"], l["differs_from_office"]) for l in out["lines"]],
                         [("I-1", "Patna", False), ("I-2", "Patna", False)])
        self.assertEqual(digest(out), D23)

    def test_b_changed(self):
        original, out = run_23(), run_23(split=True)
        self.assertEqual(out["office_district"], original["office_district"])
        self.assertEqual(out["lines"][1], {"line": "I-2", "clause": "D-2", "consignee": "SYN-CON-PUR", "pin": "854301",
                                           "district": "Purnia", "differs_from_office": True})
        self.assertEqual(out["lines"][0], original["lines"][0])
        bad = F.geo_bid()
        bad["deliveries"][0]["pin"] = "08000"
        with self.assertRaises(Rejected) as caught:
            A.geography(bad, F.PINS)
        self.assertEqual(caught.exception.reason, "invalid-pin")

    def test_a_replay(self):
        self.assert_replay("b06-23", run_23, D23)


class TestB06_24(B06Case):
    """B06.24 NPL control bids that agree stay quiet, and their agreement settles neither open dispute."""

    def test_a_original(self):
        out = run_24()
        self.assertEqual({b: v["state"] for b, v in out["controls"].items()}, {C1: "agree", C2: "agree"})
        self.assertEqual(out["disputed"], [B1, B2])
        self.assertEqual([r["reason"] for r in out["refused"]], ["not-primary-verification"] * 2)
        self.assertEqual(digest(out), D24)

    def test_b_changed(self):
        original, out = run_24(), run_24(twelve_hour=True)
        self.assertEqual(F.npl_readings(twelve_hour=True)[5]["raw"], "22-12-2026 03:00 PM")
        self.assertEqual(out["controls"][C1], original["controls"][C1])
        self.assertEqual(out["controls"][C1]["values"], ["2026-12-22T15:00+05:30"])
        self.assertEqual(out["controls"][C2], original["controls"][C2])
        self.assertEqual((out["disputed"], out["refused"]), (original["disputed"], original["refused"]))
        coarse = A.compare_readings([dict(F.npl_readings()[4]), dict(F.npl_readings()[5], raw="22/12/2026")])
        self.assertEqual(coarse[C1]["state"], "precision-mismatch")
        with self.assertRaises(Rejected) as caught:
            A.compare_readings([dict(F.npl_readings()[4], zone=None)])
        self.assertEqual(caught.exception.reason, "zone-missing")

    def test_a_replay(self):
        self.assert_replay("b06-24", run_24, D24)


class TestB06_25(B06Case):
    """B06.25 An inaccessible GeM category stays an explicit scope gap despite buyer-side examples."""

    def test_a_original(self):
        out = run_25()
        self.assertEqual(out["cells"]["Office Furniture|gem-bid-search"],
                         {"state": "covered", "last_check": "2026-12-08", "last_success": "2026-12-08", "reason": None})
        self.assertEqual([(g["cell"], g["state"]) for g in out["gaps"]],
                         [("Manpower Outsourcing Services|gem-bid-search", "blocked"),
                          ("Manpower Outsourcing Services|gem-ra-search", "absent"),
                          ("Office Furniture|gem-ra-search", "untested")])
        self.assertEqual(digest(out), D25)

    def test_b_changed(self):
        original, out = run_25(), run_25([F.filter_disabled()])
        self.assertEqual(out["cells"]["Office Furniture|gem-bid-search"],
                         {"state": "blocked", "last_check": "2026-12-12", "last_success": "2026-12-08",
                          "reason": "category-filter-disabled"})
        gap = [g for g in out["gaps"] if g["cell"] == "Office Furniture|gem-bid-search"]
        self.assertEqual(gap, [{"cell": "Office Furniture|gem-bid-search", "state": "blocked", "last_check": "2026-12-12",
                                "buyer_examples": ["SYN-BUYER-DOC-201"]}])
        for cell in ("Laboratory Chemicals|gem-bid-search", "Laboratory Chemicals|gem-ra-search"):
            self.assertEqual(out["cells"][cell], original["cells"][cell])
        self.assertEqual(len(out["gaps"]), len(original["gaps"]) + 1)

    def test_a_replay(self):
        self.assert_replay("b06-25", run_25, D25)


def run_g5():
    compared = A.compare_readings(F.npl_readings(pdf_first=True, twelve_hour=True))
    borrowed = [{"bid": B1, "kind": "matching-control", "value": compared[C1]["values"][0]},
                {"bid": B2, "kind": "matching-control", "value": compared[C2]["values"][0]}]
    return A.resolve(compared, A.control_evidence(compared, F.NPL_CONTROLS) + borrowed)


class TestGroupB06_5(B06Case):
    """B06-5 Agreement on the control bids is no evidence for settling the disputed NPL times."""

    def test_group_check(self):
        out = run_g5()
        self.assertEqual(out["disputed"], [B1, B2])
        self.assertEqual({b: out["bids"][b]["state"] for b in F.NPL_CONTROLS}, {C1: "agree", C2: "agree"})
        self.assertEqual(len(out["refused"]), 4)
        self.assertEqual({r["reason"] for r in out["refused"]}, {"not-primary-verification"})
        self.assertEqual(out["bids"][B2]["values"], ["2026-12-28T16:00+05:30", "2026-12-28T18:00+05:30"])
        self.assert_replay("b06-g5", run_g5, DG5)
