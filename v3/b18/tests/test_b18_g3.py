"""B18 group 3 (district and campus notices): A, B and A-prime runs on synthetic routes, boards, IDs and PDFs."""
from v3.b18 import fixtures as F
from v3.b18 import local as L
from v3.b18.common import digest
from v3.b18.tests.base import B18Case

D11 = "0fd6794ca11e731fa6a68009a3b8a5e40fe9c53b16e5451dcfd17f9a76f1efb7"
D12 = "36419a1b1c288f706419e3e0d260937b099ca07c96f73abf08830fd7e9da378e"
D13 = "df5d1aa863c549b62ca45698d7af6082df2283ba64d57940ac9c55bd2db23513"
D14 = "3322063198385d2f7cea227fc90f36f65ef032a02acbb747b40b79ee4173268c"
D15 = "bf85d9e0aadd0bda884af769bebc18d8e1e75fd7b01af7dee8437932c419b3ef"
DG3 = "f23f9746366c568adab6418f70d75033112d6274cb031cbc6de2a076834f0fcd"
AS_OF = "2026-12-01T10:00+05:30"
KPTCL_IDS = ["GEM/2024/B/4812345", "GEM/2024/B/4812391", "GEM/2024/B/4876012", "GEM/2024/B/4901537"]


def run_11(police_to_ballari=False):
    return L.check_routes(F.district_routes(police_to_ballari), F.district_notices(), F.BRANCH_OFFICE)


def run_12(bwssb_to_dma=False, as_of="2026-12-14"):
    return L.expand_urban(F.urban_menu(bwssb_to_dma), F.URBAN_PAGES, F.RENAMES, as_of)


def run_13(transpose=False, register=F.GEM_REGISTER):
    return L.match_gem_ids(F.escom_notices(transpose), register, F.SUPPLIER_NAMES)


def run_14(campus="Kalaburgi"):
    return L.read_campus_notice(F.vtu_pdf(campus), F.VTU_LISTING)


def run_15(nirmithi_current=False):
    return L.classify_listings(*F.vjn_lists(nirmithi_current), AS_OF)


def run_g3(routes=None):
    return L.vijayanagara_check(routes or F.district_routes(), F.district_notices(), F.BRANCH_OFFICE,
                                *F.vjn_lists(), AS_OF)


class TestB18_11(B18Case):
    """B18.11 93 district branch routes; Vijayanagara is verified on its own notice, never through Ballari's."""

    def test_a_original(self):
        out = run_11()
        self.assertEqual((out["verified"], out["unverified"], len(out["routes"])), (93, [], 93))
        vjn = out["routes"]["Vijayanagara|office"]
        self.assertEqual((vjn["state"], vjn["via"]), ("verified", "own-board"))
        self.assertEqual(vjn["tried"][0], {"source": "district-directory", "url": "https://ballari.ka-synth.invalid/notices",
                                           "named": False, "shared_with": ["Ballari"]})
        self.assertEqual(out["routes"]["Ballari|office"]["tried"][0]["shared_with"], ["Vijayanagara"])
        self.assertEqual(digest(out), D11)

    def test_b_changed(self):
        original = run_11()
        out = run_11(police_to_ballari=True)
        self.assertEqual((out["verified"], out["unverified"]), (92, ["Vijayanagara|police"]))
        self.assertEqual(out["routes"]["Vijayanagara|police"]["tried"],
                         [{"source": "district-directory", "url": "https://police-ballari.ka-synth.invalid/notices",
                           "named": False, "shared_with": ["Ballari"]}])
        self.assertEqual(out["routes"]["Ballari|police"]["state"], "verified")
        self.assertEqual(out["routes"]["Vijayanagara|office"], original["routes"]["Vijayanagara|office"])
        same = [k for k in original["routes"] if k not in ("Vijayanagara|police", "Ballari|police")]
        self.assertEqual([out["routes"][k] for k in same], [original["routes"][k] for k in same])

    def test_a_replay(self):
        again = self.assert_replay("b18-11", run_11, D11)
        self.assertEqual(again["verified"], 93)


class TestB18_12(B18Case):
    """B18.12 BWSSB, BDA, BMRCL and KUWSDB keep separate notice routes; GBA verifies on the older domain by rename order."""

    def test_a_original(self):
        out = run_12()
        self.assertEqual({b: v["state"] for b, v in out["boards"].items()},
                         {"DMA": "verified", "BWSSB": "verified", "BDA": "verified", "BMRCL": "verified",
                          "KUWSDB": "verified", "GBA": "verified-via-rename", "MCC": "verified"})
        self.assertEqual((out["boards"]["GBA"]["url"], out["boards"]["GBA"]["order"]),
                         ("https://bbmp.ka-synth.invalid/tenders", "SYN-UDD-RENAME-2025-01"))
        self.assertEqual(len({v["url"] for v in out["boards"].values()}), 7)
        self.assertEqual(out["failed"], [])
        self.assertEqual(digest(out), D12)

    def test_b_changed(self):
        original = run_12()
        out = run_12(bwssb_to_dma=True)
        self.assertEqual(out["boards"]["BWSSB"], {"url": "https://dma.ka-synth.invalid/",
                                                  "issuer": "Directorate of Municipal Administration",
                                                  "page_type": "homepage", "state": "issuer-mismatch-not-a-tender-page",
                                                  "order": None, "shares_route_with": []})
        self.assertEqual(out["failed"], ["BWSSB"])
        for board in ("DMA", "BDA", "BMRCL", "KUWSDB", "GBA", "MCC"):
            self.assertEqual(out["boards"][board], original["boards"][board])
        self.assertEqual(run_12(as_of="2025-01-01")["boards"]["GBA"]["state"], "issuer-mismatch")

    def test_a_replay(self):
        again = self.assert_replay("b18-12", run_12, D12)
        self.assertEqual(again["failed"], [])


class TestB18_13(B18Case):
    """B18.13 KPTCL's four GeM IDs are matched one by one; an unmatched ID is logged on its own."""

    def test_a_original(self):
        out = run_13()
        kptcl = out["suppliers"]["KPTCL"]["gem"]
        self.assertEqual([(r["id"], r["state"]) for r in kptcl], [(i, "matched") for i in KPTCL_IDS])
        self.assertEqual(out["unresolved"], [])
        self.assertEqual({s: v["state"] for s, v in out["suppliers"].items() if v["state"] != "observed"},
                         {"HESCOM": "no-notices-observed", "GESCOM": "no-notices-observed"})
        self.assertEqual(out["suppliers"]["BESCOM"]["direct"], ["SYN-BESCOM-T-31"])
        self.assertEqual(digest(out), D13)

    def test_b_changed(self):
        original = run_13()
        out = run_13(transpose=True)
        self.assertEqual(out["unresolved"], [{"supplier": "KPTCL", "id": "GEM/2024/B/4901573",
                                              "state": "unresolved-not-found"}])
        self.assertEqual(out["suppliers"]["KPTCL"]["gem"][:3], original["suppliers"]["KPTCL"]["gem"][:3])
        for s in ("BESCOM", "MESCOM", "HESCOM", "GESCOM", "CESC"):
            self.assertEqual(out["suppliers"][s], original["suppliers"][s])
        moved = dict(F.GEM_REGISTER, **{KPTCL_IDS[0]: {"buyer": "Some Other Buyer", "title": "Relay panels"}})
        self.assertEqual(run_13(register=moved)["unresolved"][0]["state"], "unresolved-buyer-differs")

    def test_a_replay(self):
        again = self.assert_replay("b18-13", run_13, D13)
        self.assertEqual(len(again["suppliers"]["KPTCL"]["gem"]), 4)


class TestB18_14(B18Case):
    """B18.14 T-752, the third call and the Kalaburgi campus come from the PDF with pages; the listing URL is kept."""

    def test_a_original(self):
        out = run_14()
        self.assertEqual(out, {"reference": "T-752", "reference_page": 1, "call": {"ordinal": 3, "page": 1},
                               "campus": {"city": "Kalaburgi", "page": 2}, "letterhead_city": "Belagavi",
                               "note": None, "listing_url": F.VTU_LISTING, "state": "recovered"})
        med = L.read_campus_notice(F.MEDICAL_PDF, F.MEDICAL_LISTING)
        self.assertEqual((med["reference"], med["call"]["ordinal"], med["campus"]["city"]), ("T-19", 1, "Mandya"))
        self.assertEqual(digest(out), D14)

    def test_b_changed(self):
        original = run_14()
        out = run_14("Belagavi")
        self.assertEqual((out["campus"], out["note"], out["state"]),
                         ({"city": "Belagavi", "page": 2}, "campus-equals-letterhead-city", "needs-review"))
        for key in ("reference", "reference_page", "call", "letterhead_city", "listing_url"):
            self.assertEqual(out[key], original[key])
        self.assertEqual(L.read_campus_notice(F.MEDICAL_PDF, F.MEDICAL_LISTING)["state"], "recovered")
        self.assertEqual(self.rejected(L.read_campus_notice, ["no header"], F.VTU_LISTING).reason, "no-header-reference")

    def test_a_replay(self):
        again = self.assert_replay("b18-14", run_14, D14)
        self.assertEqual(again["campus"]["city"], "Kalaburgi")


class TestB18_15(B18Case):
    """B18.15 The health EOI is open and the Nirmithi Kendra quotation is recovered as closed history wherever it is listed."""

    def test_a_original(self):
        out = run_15()
        self.assertEqual(out["open"], ["VJN-HEALTH-EOI-2026-07", "VJN-ZP-T-2026-41"])
        self.assertEqual(out["notices"]["VJN-NK-Q-2025-03"], {
            "type": "quotation", "list": "archive", "published": "2025-08-01", "deadline": "2025-08-14T15:00+05:30",
            "status": "closed", "flag": None, "archived": "2025-09-01"})
        self.assertEqual(out["notices"]["VJN-HEALTH-EOI-2026-07"]["deadline"], "2026-12-18T17:00+05:30")
        self.assertEqual(out["flags"], [])
        self.assertEqual(digest(out), D15)

    def test_b_changed(self):
        original = run_15()
        out = run_15(nirmithi_current=True)
        nk = out["notices"]["VJN-NK-Q-2025-03"]
        self.assertEqual((nk["list"], nk["status"], nk["flag"]), ("current", "closed", "listed-current-deadline-passed"))
        self.assertEqual(out["open"], original["open"])
        self.assertEqual(out["notices"]["VJN-HEALTH-EOI-2026-07"], original["notices"]["VJN-HEALTH-EOI-2026-07"])
        self.assertEqual(out["notices"]["VJN-DC-T-2025-11"], original["notices"]["VJN-DC-T-2025-11"])

    def test_a_replay(self):
        again = self.assert_replay("b18-15", run_15, D15)
        self.assertEqual(again["flags"], [])


class TestGroupB18_3(B18Case):
    """B18-3 Vijayanagara is verified through its own board; without it the shared Ballari link proves nothing."""

    def test_group_check(self):
        out = run_g3()
        self.assertEqual((out["state"], out["via"], out["ballari_link_named_vijayanagara"]), ("verified", "own-board", False))
        self.assertEqual(out["own_board_notices"], ["VJN-HEALTH-EOI-2026-07", "VJN-ZP-T-2026-41"])
        self.assertEqual(out["historical"], ["VJN-DC-T-2025-11", "VJN-NK-Q-2025-03"])
        no_board = [r for r in F.district_routes() if r["source"] != "own-board"]
        without = run_g3(no_board)
        self.assertEqual((without["state"], without["via"]), ("unverified", None))
        self.assertEqual(without["ballari"], {"office": "verified", "panchayat": "verified", "police": "verified"})
        self.assertEqual(out["record"], {"visibility": "private", "review": "pending-v3-reviewer"})
        self.assert_replay("b18-g3", run_g3, DG3)
