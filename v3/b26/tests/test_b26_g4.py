"""B26 group 4 (Lakshadweep): A, B and A-prime runs on imprints, delivery legs, power orders, councils and sailings."""
from v3.b26 import fixtures as F
from v3.b26 import lakshadweep as L
from v3.b26.common import diff, digest
from v3.b26.tests.base import B26Case

D16 = "2d3e265a5c475bbea981048af769f8b161ef7c29c27639315fd19df7148cf8ad"
D17 = "51cfab1472526b06ce79b7eb08a74ed1e4634000cecc2363534b5e837d8af8aa"
D18 = "5a718496f6e0a51b42107b26d4d760e7580c933aca31e779d6b43cb4cb430304"
D19 = "760a3f5e7efaa5afe2ce3d4f32b77030bdcfbd7d4473fd79337b02586e16a2a0"
D20 = "d347997747350f7496e39eaa242016b0e394db7bad24031c943920e896f95191"
DG4 = "9e966487685cd3e6d1bc45bd7616223047a1cae14891fc973c3e2dd2a885537b"
KOCHI = "SYN Kochi Procurement Cell"
MANGALURU = "SYN Mangaluru Purchase Unit"
DEPOT = "SYN Mainland Transit Depot, Kozhikode"


def run_16(agent=KOCHI):
    return L.read_posting(F.ld_posting(agent), F.LD_OFFICES, F.LD_MANDATES)


def run_17(depot_first=False):
    return L.delivery_destination(F.ld_delivery(depot_first), F.LD_ISLANDS)


def run_18(carrier="MV SYN Coral, SYN Shipping Service"):
    return L.attribute_order(F.ld_power_order(carrier))


def run_19(second=False):
    return L.council_notices(F.ld_district_page(second), F.LD_COUNCILS)


def run_20(changes=()):
    return L.apply_date_changes(F.ld_timetable(), list(changes))


def run_g4(depot_first=True, agent=KOCHI):
    return L.group_check(F.ld_posting(agent), F.ld_delivery(depot_first), F.ld_power_order(), F.LD_OFFICES,
                         F.LD_MANDATES, F.LD_ISLANDS)


class TestB26_16(B26Case):
    """B26.16 The dated imprint fixes the island publishing office apart from any mainland procurement agent."""

    def test_a_original(self):
        out = run_16()
        self.assertEqual(out["publisher"], {"id": "SYN-LD-DPSA", "island": "Kavaratti",
                                            "name": "SYN Directorate of Port, Shipping and Aviation, Kavaratti"})
        self.assertEqual(out["published_on"], "2026-11-05")
        self.assertEqual(out["agent"], {"name": KOCHI, "mandate": "MAND-01", "status": "linked"})
        self.assertEqual(digest(out), D16)

    def test_b_changed(self):
        original = run_16()
        out = run_16(MANGALURU)
        self.assertEqual(out["agent"], {"name": MANGALURU, "mandate": "MAND-02", "status": "linked"})
        self.assertEqual((out["publisher"], out["published_on"], out["ref"]),
                         (original["publisher"], original["published_on"], original["ref"]))
        stray = run_16("SYN Chennai Indent Agent")
        self.assertEqual(stray["agent"], {"name": "SYN Chennai Indent Agent", "mandate": None,
                                          "status": "unlinked-no-mandate"})
        self.assertEqual(stray["publisher"], original["publisher"])
        posting = F.ld_posting()
        posting["imprint"] = "Published by SYN Directorate of Port, Shipping and Aviation, Kavaratti"
        err = self.rejected(L.read_posting, posting, F.LD_OFFICES, F.LD_MANDATES)
        self.assertEqual((err.reason, err.detail), ("imprint-undated-or-unreadable", {"ref": "SYN-DPSA/STR/19/2026-27"}))

    def test_a_replay(self):
        again = self.assert_replay("b26-16", run_16, D16, between=lambda: run_16(MANGALURU))
        self.assertEqual(again["publisher"]["id"], "SYN-LD-DPSA")


class TestB26_17(B26Case):
    """B26.17 Consignee island, not the first-listed depot, fixes the destination."""

    def test_a_original(self):
        out = run_17()
        self.assertEqual((out["destination_island"], out["origin"]), ("Kavaratti", "SYN Wharf, Kochi"))
        self.assertEqual([(l["seq"], l["from"], l["to"]) for l in out["legs"]],
                         [(1, "SYN Wharf, Kochi", "SYN Jetty, Kavaratti")])
        self.assertEqual(digest(out), D17)

    def test_b_changed(self):
        original = run_17()
        out = run_17(depot_first=True)
        self.assertEqual((out["destination_island"], out["consignee"]),
                         (original["destination_island"], original["consignee"]))
        self.assertEqual(out["origin"], DEPOT)
        self.assertEqual([(l["seq"], l["from"]) for l in out["legs"]], [(1, DEPOT), (2, "SYN Wharf, Kochi")])
        self.assertEqual({k: v for k, v in out["legs"][1].items() if k != "seq"},
                         {k: v for k, v in original["legs"][0].items() if k != "seq"})
        schedule = F.ld_delivery(True)
        schedule["consignee"] = {"name": DEPOT, "island": "", "port": "SYN Wharf, Kochi"}
        err = self.rejected(L.delivery_destination, schedule, F.LD_ISLANDS)
        self.assertEqual((err.reason, err.detail), ("final-consignee-island-missing", {"ref": "SYN-DHS/MED/23/2026-27"}))

    def test_a_replay(self):
        again = self.assert_replay("b26-17", run_17, D17, between=lambda: run_17(depot_first=True))
        self.assertEqual(again["destination_island"], "Kavaratti")


class TestB26_18(B26Case):
    """B26.18 Power equipment carried by a shipping service stays attributed to the ordering electricity department."""

    def test_a_original(self):
        out = run_18()
        self.assertEqual((out["buyer"], out["destination"], out["carrier_is_buyer"]),
                         ("SYN Electricity Department, Kavaratti", "Minicoy", False))
        self.assertEqual(out["carrier"], {"name": "MV SYN Coral, SYN Shipping Service", "schedule": "SYN-SAIL/NOV/2026"})
        self.assertEqual(digest(out), D18)

    def test_b_changed(self):
        original = run_18()
        out = run_18("MV SYN Lagoon, SYN Port Department")
        self.assertEqual(out["carrier"]["name"], "MV SYN Lagoon, SYN Port Department")
        self.assertEqual((out["buyer"], out["item"], out["destination"], out["ref"]),
                         (original["buyer"], original["item"], original["destination"], original["ref"]))
        order = F.ld_power_order()
        order["requisition"]["indenting_department"] = ""
        err = self.rejected(L.attribute_order, order)
        self.assertEqual((err.reason, err.detail), ("indenting-department-missing", {"ref": "SYN-ED/LKD/GEN/08/2026-27"}))

    def test_a_replay(self):
        again = self.assert_replay("b26-18", run_18, D18, between=lambda: run_18("MV SYN Lagoon, SYN Port Department"))
        self.assertEqual(again["buyer"], "SYN Electricity Department, Kavaratti")


class TestB26_19(B26Case):
    """B26.19 A council notice on a district page keeps its council issuer and island scope."""

    def test_a_original(self):
        out = run_19()
        self.assertEqual([(n["id"], n["issuer"], n["scope"]) for n in out["notices"]],
                         [("DN-1", "SYN-LD-VDP-AGATTI", ["Agatti"])])
        self.assertEqual(out["notices"][0]["host"], "SYN District Collectorate, Lakshadweep")
        self.assertEqual(digest(out), D19)

    def test_b_changed(self):
        original = run_19()
        out = run_19(second=True)
        self.assertEqual(out["notices"][0], original["notices"][0])
        self.assertEqual((out["notices"][1]["issuer"], out["notices"][1]["scope"]), ("SYN-LD-VDP-MINICOY", ["Minicoy"]))
        self.assertEqual(out["issuers"], ["SYN-LD-VDP-AGATTI", "SYN-LD-VDP-MINICOY"])
        page = F.ld_district_page(True)
        page["notices"][1]["islands"] = ["Minicoy", "Agatti"]
        err = self.rejected(L.council_notices, page, F.LD_COUNCILS)
        self.assertEqual((err.reason, err.detail), ("island-outside-council", {"notice": "DN-2", "islands": ["Agatti"]}))

    def test_a_replay(self):
        again = self.assert_replay("b26-19", run_19, D19, between=lambda: run_19(second=True))
        self.assertEqual(again["issuers"], ["SYN-LD-VDP-AGATTI"])


class TestB26_20(B26Case):
    """B26.20 A postponed sailing leaves the submission deadline intact unless bidders get an explicit extension."""

    def test_a_original(self):
        out = run_20()
        self.assertEqual(out["bid"], {"submission_deadline": "2026-12-09T15:00", "opening": "2026-12-10T11:00"})
        self.assertEqual((out["sailing"]["departs"], out["log"]), ("2026-12-15T18:00", []))
        self.assertEqual(digest(out), D20)

    def test_b_changed(self):
        original = run_20()
        out = run_20(F.ld_changes(3))
        self.assertEqual(out["sailing"]["departs"], "2026-12-18T18:00")
        self.assertEqual(out["bid"], original["bid"])
        self.assertEqual(out["log"], [{"section": "sailing", "field": "departs", "from": "2026-12-15T18:00",
                                       "to": "2026-12-18T18:00", "notice": None}])
        extended = run_20(F.ld_changes(3, extension=True))
        self.assertEqual(extended["bid"], {"submission_deadline": "2026-12-12T15:00", "opening": "2026-12-13T11:00"})
        err = self.rejected(run_20, [{"clause": "bid-timetable", "field": "submission_deadline",
                                      "value": "2026-12-12T15:00"}])
        self.assertEqual((err.reason, err.detail), ("bid-date-without-extension", {"field": "submission_deadline"}))
        err = self.rejected(run_20, [{"clause": "general", "field": "departs", "value": "2026-12-18T18:00"}])
        self.assertEqual((err.reason, err.detail), ("unclassified-date", {"clause": "general", "field": "departs"}))

    def test_a_replay(self):
        again = self.assert_replay("b26-20", run_20, D20, between=lambda: run_20(F.ld_changes(3)))
        self.assertEqual(again["bid"]["submission_deadline"], "2026-12-09T15:00")


class TestGroupB26_4(B26Case):
    """B26-4 A mainland supply depot does not determine the final worksite."""

    def test_group_check(self):
        out = run_g4()
        self.assertEqual((out["worksite"], out["origin"], out["publisher"]), ("Kavaratti", DEPOT, "SYN-LD-DPSA"))
        self.assertEqual(out["mainland_points"], [DEPOT, "SYN Wharf, Kochi"])
        self.assertEqual(out["power_order"], {"buyer": "SYN Electricity Department, Kavaratti", "destination": "Minicoy",
                                              "carrier": "MV SYN Coral, SYN Shipping Service"})
        direct = run_g4(depot_first=False)
        self.assertEqual(direct["worksite"], out["worksite"])
        self.assertEqual(sorted(diff(direct, out)), ["mainland_points", "origin"])
        moved = run_g4(agent=MANGALURU)
        self.assertEqual((moved["worksite"], moved["publisher"]), ("Kavaratti", "SYN-LD-DPSA"))
        self.assertEqual(sorted(diff(out, moved)), ["agent"])
        again = self.assert_replay("b26-g4", run_g4, DG4, between=lambda: run_g4(depot_first=False))
        self.assertEqual(again["worksite"], "Kavaratti")
