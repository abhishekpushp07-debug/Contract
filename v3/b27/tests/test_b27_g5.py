"""B27 group 5 (regional): A, B and A-prime runs on hierarchies, NEC postings, boundaries, goods and gaps."""
from v3.b27 import checks as C
from v3.b27 import fixtures as F
from v3.b27 import regional as X
from v3.b27.common import digest
from v3.b27.tests.base import B27Case

D21 = "372390cda5b27ba75120668a4aef3e0d58cb77fe593fe3431dc192c1d9c47a77"
D22 = "9013482aeaf55678b24e539bd3d124d3c25d1b722d2601786b790080988d374c"
D23 = "35e000015327ec9001343c0aa12429f21f3f4521281b9dcc91577baf7f26a58e"
D24 = "5cfe4fdb06e7c25fe6b0038bc63e6c97225f6bc2cbd268de6bc28c58e12a44bf"
D25 = "ff862be77519d58915d89f44d410a52732cd4f23fc64d7ee4d1d32fb33556dbf"
DG5 = "4c4863b1106a7b64ed6877a3f8353057cc4f483700df5cc58193ecf44da35480"


def run_21(attach=False):
    return X.hierarchies(F.HIER_INVITATIONS, F.hier_links(attach))


def run_22(second_state=False):
    return X.nec_invitations(F.NEC_POSTINGS, F.nec_annexes(second_state))


def run_23(notice_date="2026-11-05"):
    return [X.site_district("SYN-SITE-KM31", notice_date, F.BOUNDARY_VERSIONS),
            X.site_district("SYN-SITE-KM05", "2026-11-05", F.BOUNDARY_VERSIONS)]


def run_24(consignee="Synthetic PHE Stores Division Nagaon"):
    return [X.classify_order(F.goods_order(consignee), F.NE_ROSTER), X.classify_order(F.WORKS_ORDER, F.NE_ROSTER)]


def run_25(second=False):
    return X.unverified_counts(F.gap_checks(second))


def run_g5():
    return C.group5()


class TestB27_21(B27Case):
    """B27.21 Hosting edges sit beside purchasing chains and never move a council's root."""

    def test_a_original(self):
        out = run_21()
        self.assertEqual(out["purchasing"], {"AS-INV-AC-11": ["AS-INV-AC-11", "AS-AC-HILLS-PWD", "AS-AC-HILLS"],
                                             "AS-INV-DC-04": ["AS-INV-DC-04", "AS-DC-HILL", "AS-GOV"]})
        self.assertEqual(out["roots"], {"AS-AC-HILLS": ["AS-INV-AC-11"], "AS-GOV": ["AS-INV-DC-04"]})
        self.assertEqual(out["hosting"]["AS-INV-AC-11"], ["BOARD-AC-HILLS"])
        self.assertEqual(digest(out), D21)

    def test_b_changed(self):
        original = run_21()
        out = run_21(attach=True)
        self.assertEqual(out["hosting"]["AS-INV-AC-11"], ["BOARD-AC-HILLS", "BOARD-DC-HILL"])
        self.assertEqual((out["purchasing"], out["roots"], out["purchaser"]),
                         (original["purchasing"], original["roots"], original["purchaser"]))
        self.assertEqual(out["hosting"]["AS-INV-DC-04"], original["hosting"]["AS-INV-DC-04"])
        rebind = F.hier_links() + [{"from": "AS-INV-AC-11", "to": "AS-DC-HILL", "kind": "purchasing"}]
        err = self.rejected(X.hierarchies, F.HIER_INVITATIONS, rebind)
        self.assertEqual((err.reason, err.detail["parents"]), ("multiple-purchasing-parents",
                                                               ["AS-AC-HILLS-PWD", "AS-DC-HILL"]))

    def test_a_replay(self):
        again = self.assert_replay("b27-21", run_21, D21, between=lambda: run_21(attach=True))
        self.assertEqual(list(again["roots"]), ["AS-AC-HILLS", "AS-GOV"])


class TestB27_22(B27Case):
    """B27.22 Postings of one NEC reference fold into one record whose states come only from cited annex rows."""

    def test_a_original(self):
        out = run_22()
        first = out["invitations"][0]
        self.assertEqual(out["count"], 2)
        self.assertEqual((first["nec_ref"], first["states"]), ("SYN/NEC/PLG/2026-27/08", ["AS"]))
        self.assertEqual([p["portal"] for p in first["postings"]], ["as-portal.invalid", "ml-portal.invalid"])
        self.assertEqual(out["invitations"][1]["unsupported"], [{"state": "NL", "place": "Synthetic hill road",
                                                                 "annex_row": 2}])
        self.assertEqual(digest(out), D22)

    def test_b_changed(self):
        original = run_22()
        out = run_22(second_state=True)
        first = out["invitations"][0]
        self.assertEqual(out["count"], 1 + 1)
        self.assertEqual(first["states"], ["AS", "ML"])
        self.assertEqual(first["locations"][1], {"state": "ML", "place": "Synthetic Jowai link road", "annex_row": 2})
        self.assertEqual(first["postings"], original["invitations"][0]["postings"])
        self.assertEqual(out["invitations"][1], original["invitations"][1])
        empty = dict(F.nec_annexes(), **{"SYN/NEC/PLG/2026-27/08": []})
        err = self.rejected(X.nec_invitations, F.NEC_POSTINGS, empty)
        self.assertEqual((err.reason, err.detail), ("no-location-annex", {"nec_ref": "SYN/NEC/PLG/2026-27/08"}))

    def test_a_replay(self):
        again = self.assert_replay("b27-22", run_22, D22, between=lambda: run_22(second_state=True))
        self.assertEqual(again["count"], 2)


class TestB27_23(B27Case):
    """B27.23 A pre-transfer notice date maps the site through the older boundary; today's map is reported apart."""

    def test_a_original(self):
        out, sibling = run_23()
        self.assertEqual((out["district"], out["version"]), ("AR-D-NEW", "SYN-AR-BND-V2"))
        self.assertEqual(out["current"], {"district": "AR-D-NEW", "version": "SYN-AR-BND-V2"})
        self.assertEqual(sibling["district"], "AR-D-PARENT")
        self.assertEqual(digest(run_23()), D23)

    def test_b_changed(self):
        original = run_23()
        out, sibling = run_23("2024-08-31")
        self.assertEqual((out["district"], out["version"]), ("AR-D-PARENT", "SYN-AR-BND-V1"))
        self.assertEqual(out["current"], original[0]["current"])
        self.assertEqual(sibling, original[1])
        on_day = X.site_district("SYN-SITE-KM31", "2024-09-01", F.BOUNDARY_VERSIONS)
        self.assertEqual(on_day["district"], "AR-D-NEW")
        self.assertEqual(self.rejected(X.site_district, "SYN-SITE-KM31", "2018-12-31", F.BOUNDARY_VERSIONS).reason,
                         "no-boundary-version")

    def test_a_replay(self):
        again = self.assert_replay("b27-23", run_23, D23, between=lambda: run_23("2024-08-31"))
        self.assertEqual(again[0]["district"], "AR-D-NEW")


class TestB27_24(B27Case):
    """B27.24 Priced supply lines plus a delivery duty set the class; a works-division consignee is a destination."""

    def test_a_original(self):
        goods, works = run_24()
        self.assertEqual((goods["class"], goods["value"]), ("goods", 2068000.0))
        self.assertEqual(goods["destination"], {"office": "AS-PHE-STORES-NGN", "kind": "stores-division"})
        self.assertEqual(works["class"], "works")
        self.assertEqual(digest(run_24()), D24)

    def test_b_changed(self):
        original = run_24()
        goods, works = run_24("Synthetic PWD Works Division Nagaon")
        self.assertEqual((goods["class"], goods["value"]), ("goods", original[0]["value"]))
        self.assertEqual(goods["destination"], {"office": "AS-PWD-WORKS-NGN", "kind": "works-division"})
        self.assertEqual(works, original[1])
        unpriced = dict(F.goods_order(), lines=[{"item": "Ductile iron pipes 100 mm", "qty": 1200, "unit": "m"}])
        self.assertEqual(X.classify_order(unpriced, F.NE_ROSTER)["class"], "unclassified")

    def test_a_replay(self):
        again = self.assert_replay("b27-24", run_24, D24, between=lambda: run_24("Synthetic PWD Works Division Nagaon"))
        self.assertEqual(again[0]["class"], "goods")


class TestB27_25(B27Case):
    """B27.25 Gap tally: one per unreachable route, one per jurisdiction touched, repeats ignored."""

    def test_a_original(self):
        out = run_25()
        self.assertEqual(out["channels"], {"total": 2, "routes": ["AR-R-DB-NEW", "ML-R-ADC-GH"]})
        self.assertEqual(out["areas"], {"total": 2, "jurisdictions": ["AR-D-NEW", "ML-ADC-GH"]})
        self.assertEqual(digest(out), D25)

    def test_b_changed(self):
        original = run_25()
        out = run_25(second=True)
        self.assertEqual(out["channels"]["total"], 3)
        self.assertEqual(out["areas"], original["areas"])
        self.assertEqual(out["by_area"]["AR-D-NEW"], ["AR-R-DB-NEW", "AR-R-PWD-NEW"])
        self.assertEqual(out["by_area"]["ML-ADC-GH"], original["by_area"]["ML-ADC-GH"])
        clash = F.gap_checks() + [{"route": "AR-R-DB-NEW", "jurisdiction": "AR-D-PARENT", "status": "timeout"}]
        self.assertEqual(self.rejected(X.unverified_counts, clash).reason, "route-jurisdiction-conflict")

    def test_a_replay(self):
        again = self.assert_replay("b27-25", run_25, D25, between=lambda: run_25(second=True))
        self.assertEqual(again["channels"]["total"], 2)


class TestGroupB27_5(B27Case):
    """B27-5 A North Eastern Council invitation stays one record with one purchaser across several states."""

    def test_group_check(self):
        out = run_g5()
        self.assertEqual((out["records"], out["nec_08_states"]), (2, ["AS", "ML"]))
        self.assertEqual(out["nec_08_postings"], ["as-portal.invalid", "ml-portal.invalid"])
        self.assertEqual((out["purchasing_root"], out["hosts"]), (["NEC"], ["as-portal.invalid", "ml-portal.invalid"]))
        self.assertEqual((out["ar_site_district"], out["class"]), ("AR-D-NEW", "works"))
        self.assertEqual((out["gap_channels"], out["gap_areas"]), (3, ["AR-D-NEW", "ML-ADC-GH", "NEC"]))
        single = C.group5(second_state=False)
        self.assertEqual((single["records"], single["nec_08_states"]), (2, ["AS"]))
        self.assert_group_replay("B27-5", run_g5, DG5, between=lambda: C.group5(second_state=False))
