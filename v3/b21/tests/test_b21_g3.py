"""B21 group 3 (Himachal Pradesh): A, B and A-prime runs on synthetic PWD extracts, sections, agencies and revisions."""
from v3.b21 import checks as C
from v3.b21 import fixtures as F
from v3.b21 import himachal as P
from v3.b21.common import digest
from v3.b21.tests.base import B21Case

D11 = "6c683ad0fb3f6226cde99ac410ec96d507739c00f63ee8491f223929df31aeda"
D12 = "3bb9c78e3bc665dea9012154f5cb0a0ec3626f72349aea29353454ff32b0f8c3"
D13 = "831a2a37152e44ada82a8bda170de1799a7cd8cf59bd46d730ce1696ebc30dd6"
D14 = "8a677bb9f88379d7470dd2586d767d5fafd28acc477b9456d2fb783de0d9a56a"
D15 = "00e29a4711e7384245886c3b1b6533afa9801ce2b96b4a9ee5c3b10a0c2a197a"
DG3 = "8a7d6b99db33edd7eb474e38cf3ecf64d07fce3ca27c3917bc23f5df101b582d"


def run_11(drop=()):
    return P.pwd_omissions(F.HP_PWD_EXTRACT, F.hp_portal_extract(drop), F.HP_OFFICE_MAP)


def run_12(town="Kotlu"):
    return P.hill_section(F.hill_package(town), F.ROAD_DISTRICTS, F.TOWNS)


def run_13(same_river=False):
    return P.river_agencies(F.river_notices(same_river), F.REGISTRY)


def run_14(heading="District Kullu"):
    return [P.rural_board_notice(F.rural_notice(heading), F.REGISTRY, F.HOSTS),
            P.rural_board_notice(F.DC_NOTICE, F.REGISTRY, F.HOSTS)]


def run_15(redeliver=False):
    return P.revision_chain(F.HP_BASE, F.hp_deliveries(redeliver))


def run_g3():
    return C.group3()


class TestB21_11(B21Case):
    """B21.11 An invitation available only through the Himachal PWD remains a state portal omission."""

    def test_a_original(self):
        out = run_11()
        self.assertEqual([m["portal_id"] for m in out["matched"]],
                         ["2026_HPPWD_77012_1", "2026_HPPWD_77019_1", "2026_HPPWD_77031_1"])
        self.assertEqual((out["omissions"], out["portal_only"]), ([], ["2026_HPJSV_55102_1"]))
        self.assertEqual(digest(out), D11)

    def test_b_changed(self):
        original = run_11()
        before = digest(F.HP_PWD_EXTRACT)
        out = run_11(drop=(F.HILL_REF,))
        self.assertEqual(out["omissions"], [{"ref": "EE/Kullu-II/2026-27/11", "office_id": "HP-PWD-KULLU-2",
                                             "status": "state-portal-omission"}])
        self.assertEqual(out["matched"], [m for m in original["matched"] if m["ref"] != F.HILL_REF])
        self.assertEqual((out["portal_only"], out["pwd_rows"]), (original["portal_only"], 3))
        self.assertEqual(digest(F.HP_PWD_EXTRACT), before)
        shifted = dict(F.hp_portal_extract(), dates=["2026-11-16", "2026-11-23"])
        self.assertEqual(self.rejected(P.pwd_omissions, F.HP_PWD_EXTRACT, shifted, F.HP_OFFICE_MAP).reason,
                         "extract-dates-differ")
        partial = {k: v for k, v in F.HP_OFFICE_MAP.items() if k != "Rampur Division"}
        err = self.rejected(P.pwd_omissions, F.HP_PWD_EXTRACT, F.hp_portal_extract(), partial)
        self.assertEqual((err.reason, err.detail["office"]), ("unreconciled-office", "Rampur Division"))

    def test_a_replay(self):
        run_11(drop=(F.HILL_REF,))
        again = self.assert_replay("b21-11", run_11, D11)
        self.assertEqual(again["omissions"], [])


class TestB21_12(B21Case):
    """B21.12 Road chainage and named endpoints establish the hill section independently of a nearby town."""

    def test_a_original(self):
        out = run_12()
        sec = out["section"]
        self.assertEqual((sec["road"], sec["from_km"], sec["to_km"], sec["start_landmark"], sec["end_landmark"],
                          sec["length_km"]),
                         ("SYN-HP-MDR-37", "19.500", "27.250", "Ghati nala culvert", "Dhar chowk", "7.750"))
        self.assertEqual((out["districts"], out["worksite_basis"]), (["HP-D-KULLU"], "chainage"))
        self.assertEqual(out["nearby_town"], {"name": "Kotlu", "district": "HP-D-MANDI", "on_section": False})
        self.assertEqual(digest(out), D12)

    def test_b_changed(self):
        original = run_12()
        out = run_12(town="Bhadrol")
        self.assertEqual(out["section"], original["section"])
        self.assertEqual(out["districts"], original["districts"])
        self.assertEqual(out["nearby_town"], {"name": "Bhadrol", "district": "HP-D-KULLU", "on_section": False})
        bare = dict(F.hill_package(), schedule={"start_landmark": "Ghati nala culvert", "end_landmark": "Dhar chowk"})
        self.assertEqual(self.rejected(P.hill_section, bare, F.ROAD_DISTRICTS, F.TOWNS).reason, "no-chainage")
        flipped = F.hill_package()
        flipped["schedule"].update(from_km="27.250", to_km="19.500")
        self.assertEqual(self.rejected(P.hill_section, flipped, F.ROAD_DISTRICTS, F.TOWNS).reason, "bad-chainage")

    def test_a_replay(self):
        run_12(town="Bhadrol")
        again = self.assert_replay("b21-12", run_12, D12)
        self.assertEqual(again["nearby_town"]["name"], "Kotlu")


class TestB21_13(B21Case):
    """B21.13 A hydropower purchaser stays distinct from the water agency on the same river."""

    def test_a_original(self):
        out = run_13()
        self.assertEqual(out["histories"], {"HP-HPPCL": ["SYN-HP-HPPCL-0019", "SYN-HP-HPPCL-0021"],
                                            "HP-JSV": ["SYN-HP-JSV-0044"]})
        self.assertEqual((out["entities"], sorted(out["geography"])), (2, ["Beas", "Parbati", "Sutlej"]))
        self.assertEqual(digest(out), D13)

    def test_b_changed(self):
        original = run_13()
        out = run_13(same_river=True)
        self.assertEqual((out["histories"], out["entities"], out["kinds"]),
                         (original["histories"], 2, {"HP-HPPCL": "hydropower", "HP-JSV": "water"}))
        self.assertEqual(out["geography"]["Parbati"], ["SYN-HP-HPPCL-0019", "SYN-HP-JSV-0044"])
        self.assertEqual(out["geography"]["Sutlej"], original["geography"]["Sutlej"])
        river_only = F.river_notices() + [{"id": "SYN-HP-X-01", "contracting_entity": "Parbati river project",
                                           "river": "Parbati", "title": "Unnamed buyer (synthetic)"}]
        self.assertEqual(self.rejected(P.river_agencies, river_only, F.REGISTRY).reason, "contracting-entity-unresolved")

    def test_a_replay(self):
        run_13(same_river=True)
        again = self.assert_replay("b21-13", run_13, D13)
        self.assertEqual(again["geography"]["Parbati"], ["SYN-HP-HPPCL-0019"])


class TestB21_14(B21Case):
    """B21.14 A rural board notice hosted by a district keeps the board's issuing office."""

    def test_a_original(self):
        rural, dc = run_14()
        self.assertEqual((rural["issuer"], rural["issuer_kind"]), ("HP-RDB-KULLU", "rural-board"))
        self.assertEqual((rural["publication"]["host_owner"], rural["publication"]["heading_mentions"]),
                         ("HP-DC-KULLU", []))
        self.assertEqual(dc["issuer"], "HP-DC-KULLU")
        self.assertEqual(digest(run_14()), D14)

    def test_b_changed(self):
        original = run_14()
        rural, dc = run_14(heading=F.DC_HEADING)
        self.assertEqual(rural["issuer"], "HP-RDB-KULLU")
        self.assertEqual((rural["publication"]["heading"], rural["publication"]["heading_mentions"]),
                         (F.DC_HEADING, ["HP-DC-KULLU"]))
        self.assertEqual((rural["publication"]["url"], rural["publication"]["host_owner"]),
                         (original[0]["publication"]["url"], original[0]["publication"]["host_owner"]))
        self.assertEqual(dc, original[1])
        unsigned = dict(F.rural_notice(), attachment={"signed": False, "signature": ""})
        self.assertEqual(self.rejected(P.rural_board_notice, unsigned, F.REGISTRY, F.HOSTS).reason,
                         "unsigned-attachment")

    def test_a_replay(self):
        run_14(heading=F.DC_HEADING)
        again = self.assert_replay("b21-14", run_14, D14)
        self.assertEqual(again[0]["publication"]["heading"], "District Kullu")


class TestB21_15(B21Case):
    """B21.15 A superseded Himachal revision stays traceable when a later notice changes the terms again."""

    def test_a_original(self):
        out = run_15()
        self.assertEqual([(c["id"], c["predecessor"], c["status"]) for c in out["chain"]],
                         [("SYN-HP-REV-01", "SYN-HP-NIT-0055", "superseded"), ("SYN-HP-REV-02", "SYN-HP-REV-01", "current")])
        self.assertEqual((out["head"], out["terms"]["clause-7"], out["redelivered"]),
                         ("SYN-HP-REV-02", "Bids close 2026-12-11 15:00 IST", []))
        self.assertEqual(digest(out), D15)

    def test_b_changed(self):
        original = run_15()
        out = run_15(redeliver=True)
        self.assertEqual(out["redelivered"], ["SYN-HP-REV-01"])
        self.assertEqual((out["chain"], out["terms"], out["head"]), (original["chain"], original["terms"], original["head"]))
        self.assertEqual(out["terms"]["clause-4"], F.HP_BASE["terms"]["clause-4"])
        tampered = F.hp_deliveries() + [dict(F.HP_REVISIONS[0], file_digest="0" * 64)]
        self.assertEqual(self.rejected(P.revision_chain, F.HP_BASE, tampered).reason, "revision-digest-conflict")
        err = self.rejected(P.revision_chain, F.HP_BASE, F.hp_deliveries()[1:])
        self.assertEqual((err.reason, err.detail["expected"]), ("predecessor-mismatch", "SYN-HP-NIT-0055"))

    def test_a_replay(self):
        run_15(redeliver=True)
        again = self.assert_replay("b21-15", run_15, D15)
        self.assertEqual(again["redelivered"], [])


class TestGroupB21_3(B21Case):
    """B21-3 A road section passing a town is not necessarily in that town."""

    def test_group_check(self):
        out = run_g3()
        self.assertEqual((out["districts"], out["basis"]), (["HP-D-KULLU"], "chainage"))
        self.assertEqual(out["town"], {"name": "Kotlu", "district": "HP-D-MANDI", "on_section": False})
        self.assertNotIn(out["town"]["district"], out["districts"])
        self.assertEqual((out["hill_ref_status"], out["entities"], out["rural_issuer"]),
                         (["state-portal-omission"], 2, "HP-RDB-KULLU"))
        self.assertEqual(out["terms"]["clause-7"], "Bids close 2026-12-11 15:00 IST")
        on = C.group3(town="Seri")
        self.assertEqual((on["section"], on["districts"], on["town"]["on_section"]), (out["section"], out["districts"], True))
        self.assert_group_replay("B21-3", run_g3, DG3)
