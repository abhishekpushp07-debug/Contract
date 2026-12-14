"""B08 group 4 (air and water transport): A, B and A-prime runs on synthetic boards, notices, ports, waterways and ships."""
from v3.b08 import airwater as W
from v3.b08 import fixtures as F
from v3.b08.common import digest
from v3.b08.tests.base import B08Case

D16 = "4e802f39d36de21c4914e33e2d3b1d5aaa1e1dee44fc6dda260a1914c7a0832d"
D17 = "d5d89f9f4ee72420c927653b9183483cb58112f4d6349b690ba91ab06fc3da4a"
D18 = "56024491a91115c49ec530080b06344633249eb90c55a5070f4ce83974651feb"
D19 = "75d617116ec8cb9471fa103790df9800dcf9da3180e2f3c221e725cd3a7b3fda"
D20 = "50c77961e76dd6f2ffda572fb99dda134a2b4a12345e8bcd996234cc09559c94"
DG4 = "c8d08730b4d7a49f61df87935ea8ea4215de1005d61cd8a6d171d8d837ea8d1e"


def run_16(runway=False, boards=None):
    return W.board_accountability(F.AIR_REGISTRY, boards or F.airport_boards(runway))


def run_17(district=True, query="Darbhanga", terms=None):
    return W.resolve_airport_notice(query, F.airport_notices(district), terms or F.AIR_TERMS, F.AT)


def run_18(same=False):
    return W.map_port_listings(F.PORT_DIRECTORY, F.port_records(same))


def run_19(reach="Barh to Mokama"):
    return [W.read_waterway_notice(n, F.WATER_AUTHORITIES) for n in F.waterway_notices(reach)]


def run_20(same=False):
    return W.separate_opportunities(F.vessel_records(same))


def run_g4():
    return W.place_claims(["Darbhanga", "Kappa"], F.airport_notices(False), F.AIR_TERMS, F.AT, F.waterway_notices(),
                          F.WATER_AUTHORITIES, F.PORT_DIRECTORY, F.port_records(True))


class TestB08_16(B08Case):
    """B08.16 An operator's own board stays separately accountable when AAI advertises a similar runway job."""

    def test_a_original(self):
        out = run_16()
        self.assertEqual({k: (v["count"], v["last_dated"]) for k, v in out["issuers"].items()},
                         {"LEGAL-AAI": (2, "2026-11-15"), "LEGAL-OPX": (1, "2026-11-03")})
        self.assertEqual(out["similar_across_issuers"], [])
        self.assertEqual(digest(out), D16)

    def test_b_changed(self):
        original = run_16()
        out = run_16(runway=True)
        self.assertEqual((out["issuers"]["LEGAL-OPX"]["count"], out["issuers"]["LEGAL-OPX"]["last_dated"]),
                         (2, "2026-11-20"))
        self.assertIn("OPX/2026/11", out["issuers"]["LEGAL-OPX"]["records"])
        self.assertEqual(out["issuers"]["LEGAL-AAI"], original["issuers"]["LEGAL-AAI"])
        self.assertEqual(out["similar_across_issuers"], [{"refs": ["AAI/ENGG/2026/31", "OPX/2026/11"],
                                                          "issuers": ["LEGAL-AAI", "LEGAL-OPX"],
                                                          "decision": "separate-issuers"}])
        undated = F.airport_boards(True)
        undated[1]["records"][1] = dict(undated[1]["records"][1], date=None)
        self.assertEqual(self.rejected(run_16, boards=undated).reason, "undated-board-record")

    def test_a_replay(self):
        self.assert_replay("b08-16", run_16, D16, changed=lambda: run_16(runway=True))


class TestB08_17(B08Case):
    """B08.17 Darbhanga resolves to 2026_AAI_270815_1 by its work description; district needs a location citation."""

    def test_a_original(self):
        out = run_17()
        self.assertEqual((out["tender_id"], out["permission"], out["district"], out["district_status"]),
                         ("2026_AAI_270815_1", "allow", "Darbhanga", "cited"))
        self.assertEqual(out["district_basis"], "synthetic schedule p2 row 1")
        self.assertEqual(digest(out), D17)

    def test_b_changed(self):
        sibling = run_17(query="Kappa")
        out = run_17(district=False)
        self.assertEqual((out["tender_id"], out["district"], out["district_basis"], out["district_status"]),
                         ("2026_AAI_270815_1", None, None, "unattributed"))
        self.assertEqual(run_17(district=False, query="Kappa"), sibling)
        self.assertEqual(sibling["district"], "Lambda")
        closed = {"snapshots": [dict(F.AIR_TERMS["snapshots"][0], rules=[
            dict(F.AIR_TERMS["snapshots"][0]["rules"][0], action="link")])]}
        err = self.rejected(run_17, terms=closed)
        self.assertEqual((err.reason, err.detail["rights"]), ("not-permitted", "no_grant"))

    def test_a_replay(self):
        self.assert_replay("b08-17", run_17, D17, changed=lambda: run_17(district=False))


class TestB08_18(B08Case):
    """B08.18 Identical titles on a shared port platform keep the authority named in each invitation."""

    def test_a_original(self):
        out = run_18()
        self.assertEqual({k: (v["authority"], v["reason"]) for k, v in out["records"].items()},
                         {"PP-1": ("PA-ALPHA", None), "PP-2": ("PA-BETA", None),
                          "PP-3": (None, "signatory-code-mismatch")})
        self.assertEqual(out["hosts"], ["ports-platform.invalid"])
        self.assertEqual(digest(out), D18)

    def test_b_changed(self):
        original = run_18()
        out = run_18(same=True)
        self.assertEqual(out["records"]["PP-1"]["title"], out["records"]["PP-2"]["title"])
        self.assertEqual(out["by_authority"], original["by_authority"])
        self.assertEqual((out["records"]["PP-2"]["authority"], out["records"]["PP-2"]["key"]),
                         (original["records"]["PP-2"]["authority"], original["records"]["PP-2"]["key"]))
        self.assertNotEqual(out["records"]["PP-1"]["key"], out["records"]["PP-2"]["key"])
        self.assertEqual(out["records"]["PP-3"], original["records"]["PP-3"])

    def test_a_replay(self):
        self.assert_replay("b08-18", run_18, D18, changed=lambda: run_18(same=True))


class TestB08_19(B08Case):
    """B08.19 A moved dredging reach is read from the schedule while the inland authority and office stay put."""

    def test_a_original(self):
        iw1, iw2 = run_19()
        self.assertEqual((iw1["authority"], iw1["office"], iw1["waterway"], iw1["reach"]),
                         ("LEGAL-IWAI", "Regional Office Patna", "NW-1", {"from": "Barh", "to": "Mokama"}))
        self.assertEqual((iw2["waterway"], iw2["reach"]["from"]), ("NW-2", "Dhubri"))
        self.assertEqual(digest([iw1, iw2]), D19)

    def test_b_changed(self):
        original = run_19()
        iw1, iw2 = run_19("Buxar to Ballia")
        self.assertEqual(iw1["reach"], {"from": "Buxar", "to": "Ballia"})
        self.assertEqual((iw1["authority"], iw1["office"], iw1["waterway"]),
                         (original[0]["authority"], original[0]["office"], original[0]["waterway"]))
        self.assertEqual(iw2, original[1])
        err = self.rejected(run_19, None)
        self.assertEqual((err.reason, err.detail["office"]), ("reach-missing", "Regional Office Patna"))

    def test_a_replay(self):
        self.assert_replay("b08-19", run_19, D19, changed=lambda: run_19("Buxar to Ballia"))


class TestB08_20(B08Case):
    """B08.20 A vessel charter and a quay repair naming the same ship stay two opportunities with one shared asset."""

    def test_a_original(self):
        out = run_20()
        self.assertEqual({k: v["category"] for k, v in out["opportunities"].items()},
                         {"SH-1": "shipping", "PT-1": "port-maintenance"})
        self.assertEqual(out["assets"], {"IMO 9000001": ["SH-1"], "IMO 9000002": ["PT-1"]})
        self.assertEqual(digest(out), D20)

    def test_b_changed(self):
        original = run_20()
        out = run_20(same=True)
        self.assertEqual(out["count"], 2)
        self.assertEqual(out["opportunities"], original["opportunities"])
        self.assertEqual(out["assets"], {"IMO 9000001": ["PT-1", "SH-1"]})

    def test_a_replay(self):
        self.assert_replay("b08-20", run_20, D20, changed=lambda: run_20(same=True))


class TestGroupB08_4(B08Case):
    """B08-4 An airport, office or platform name never supplies a district, reach or authority by itself."""

    def test_group_scenario(self):
        out = run_g4()
        self.assertEqual(out["2026_AAI_270815_1"], {"named_place": "Darbhanga", "district": None, "basis": None})
        self.assertEqual((out["2026_AAI_900877_1"]["named_place"], out["2026_AAI_900877_1"]["district"]),
                         ("Kappa", "Lambda"))
        self.assertEqual((out["IW-1"]["named_place"], out["IW-1"]["reach"]),
                         ("Regional Office Patna", {"from": "Barh", "to": "Mokama"}))
        self.assertEqual({k: out[k]["authority"] for k in ("PP-1", "PP-2", "PP-3")},
                         {"PP-1": "PA-ALPHA", "PP-2": "PA-BETA", "PP-3": None})
        self.assertEqual(run_16(True)["similar_across_issuers"][0]["decision"], "separate-issuers")
        self.assertEqual(run_20(True)["count"], 2)
        self.assert_replay("b08-g4", run_g4, DG4)
