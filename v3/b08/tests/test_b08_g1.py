"""B08 group 1 (road authority map): A, B and A-prime runs on synthetic ministry, NHAI, NHIDCL, PWD and bid-link inputs."""
from v3.b08 import fixtures as F
from v3.b08 import roads as R
from v3.b08.common import digest
from v3.b08.tests.base import B08Case

D01 = "872576cd94ce225cf6a6c662e4aa2060eae9eba01fe32504c9aa432677b95c95"
D02 = "63deda80b2444a03434dff2798218bd7184e556b392f20d39618bd46128b89ff"
D03 = "65fc7e56a9bbbd9fc4e301b30a39dabe60c628f0aeb58ef62c3178663dd0c63f"
D04 = "a526ba302fcb2d220acac8183d1b68a170e79df0aef93d5aae7939c425f22ab3"
D05 = "8c7fa4108125f8e9a257286d2c614e9d10fb1adf37a1694704e9655b23d703d7"
DG1 = "26b15dc0dc65836a60df3d6badd83e8b396ce5b3a80806703d669286bdeaf40a"


def run_01(board_only=False, delegations=None):
    return R.map_morth(F.MORTH_OFFICES, F.AGENCIES, delegations or F.DELEGATIONS, F.morth_notices(board_only))


def run_02(switch=False, links=None, corridor=F.CORRIDOR):
    return R.corridor_roles(F.NHAI_OFFICES, links or F.corridor_links(switch), corridor, F.ROLE_DATES)


def run_03(drop=False, agency="NHIDCL", rules=None):
    return R.agency_routes(agency, F.portal_routes(drop), rules or F.AMENDMENT_RULES)


def run_04(road="SH-12", party=F.PWD_PARTY):
    return [R.read_pwd_nit(n, F.PWD_BUYERS) for n in F.pwd_nits(road, party)]


def run_05(package="Package-III"):
    return [R.join_bid_link(F.BID_NOTICES[0], F.bid_target(package)), R.join_bid_link(F.BID_NOTICES[1], F.HOMEPAGE)]


def run_g1(board_only=True, road="NH-327A"):
    return R.authority_view((F.AGENCIES, F.MORTH_OFFICES, F.DELEGATIONS, F.morth_notices(board_only)),
                            (F.pwd_nits(road), F.PWD_BUYERS),
                            [(F.BID_NOTICES[0], F.bid_target()), (F.BID_NOTICES[1], F.HOMEPAGE)], [F.PORTAL_ROW],
                            (F.NHAI_OFFICES, F.corridor_links(), F.CORRIDOR), (F.portal_routes(), F.AMENDMENT_RULES))


class TestB08_01(B08Case):
    """B08.01 A ministry listing of an agency-signed contract keeps the agency as contracting authority."""

    def test_a_original(self):
        out = run_01()
        self.assertEqual({k: (v["contracting_authority"], v["publisher"]) for k, v in out.items()},
                         {"N-01": ("AG-NHIDCL", "board:NHIDCL"), "N-02": ("MORTH-HQ", "board:MoRTH"),
                          "N-03": ("unknown", "board:MoRTH")})
        self.assertEqual((out["N-01"]["office_link"], out["N-01"]["delegation"]),
                         ("MORTH-RO-GHY", "synthetic delegation order D-14/2025 para 2"))
        self.assertEqual(digest(out), D01)

    def test_b_changed(self):
        original = run_01()
        out = run_01(board_only=True)
        self.assertEqual((out["N-01"]["contracting_authority"], out["N-01"]["publisher"]), ("AG-NHIDCL", "board:MoRTH"))
        self.assertEqual(out["N-01"]["authority_basis"], original["N-01"]["authority_basis"])
        self.assertEqual(out["N-01"]["office_link"], "MORTH-RO-GHY")
        self.assertEqual((out["N-02"], out["N-03"]), (original["N-02"], original["N-03"]))
        undated = [dict(F.DELEGATIONS[0], **{"from": None})]
        err = self.rejected(run_01, True, undated)
        self.assertEqual((err.reason, err.detail["agency"]), ("undated-delegation", "AG-NHIDCL"))

    def test_a_replay(self):
        self.assert_replay("b08-01", run_01, D01, changed=lambda: run_01(board_only=True))


class TestB08_02(B08Case):
    """B08.02 PIU, subsidiary and concessionaire keep separate dated roles when the concession changes hands."""

    def test_a_original(self):
        out = run_02()
        for day in F.ROLE_DATES:
            self.assertEqual(out["on"][day], {"project-office": ["NHAI-PIU-AGR"], "subsidiary": ["SUB-IHMCL"],
                                              "concessionaire": ["CONC-A"]})
        self.assertEqual(out["office_chain"], {"NHAI-PIU-AGR": ["NHAI-PIU-AGR", "NHAI-RO-LKO", "NHAI-HQ"]})
        self.assertEqual(len(out["history"]), 3)
        self.assertEqual(digest(out), D02)

    def test_b_changed(self):
        original = run_02()
        out = run_02(switch=True)
        self.assertEqual(out["on"]["2025-01-15"]["concessionaire"], ["CONC-A"])
        self.assertEqual(out["on"]["2026-01-15"]["concessionaire"], ["CONC-B"])
        for day in F.ROLE_DATES:
            for role in ("project-office", "subsidiary"):
                self.assertEqual(out["on"][day][role], original["on"][day][role])
        self.assertEqual(out["office_chain"], original["office_chain"])
        self.assertEqual([(h["party"], h["to"]) for h in out["history"] if h["role"] == "concessionaire"],
                         [("CONC-A", "2025-06-30"), ("CONC-B", None)])
        self.assertEqual(run_02(True, corridor="COR-NH27-KJ"), run_02(corridor="COR-NH27-KJ"))
        overlap = F.corridor_links(True)
        overlap[2] = dict(overlap[2], to=None)
        self.assertEqual(self.rejected(run_02, links=overlap).reason, "overlapping-concession")
        both = F.corridor_links() + [dict(F.corridor_links()[1], party="CONC-A")]
        self.assertEqual(self.rejected(run_02, links=both).reason, "role-collision")

    def test_a_replay(self):
        self.assert_replay("b08-02", run_02, D02, changed=lambda: run_02(switch=True))


class TestB08_03(B08Case):
    """B08.03 An NHIDCL invitation needs its own filtered correction route on a portal shared with NHAI."""

    def test_a_original(self):
        out = run_03()
        self.assertEqual({e: r["status"] for e, r in out["events"].items()},
                         {"invitation": "verified", "corrigendum": "verified", "result": "verified"})
        self.assertEqual(out["events"]["corrigendum"]["instruction"], "synthetic NHIDCL NIT clause 5.3 (corrigenda)")
        self.assertEqual(out["events"]["corrigendum"]["shared_portal_routes"], ["r-nhai-cor"])
        self.assertTrue(out["invitations_watch_ready"])
        self.assertEqual(digest(out), D03)

    def test_b_changed(self):
        original = run_03()
        out = run_03(drop=True)
        row = out["events"]["corrigendum"]
        self.assertEqual((row["route"], row["status"], row["reason"]), (None, "missing-own-route", "no-agency-filter"))
        self.assertEqual(row["shared_portal_routes"], ["r-nhai-cor", "r-nhidcl-cor"])
        self.assertEqual((out["invitations_watch_ready"], out["hold"]), (False, "correction-route-missing"))
        self.assertEqual(out["events"]["invitation"], original["events"]["invitation"])
        self.assertEqual(run_03(True, "NHAI"), run_03(False, "NHAI"))
        self.assertTrue(run_03(True, "NHAI")["invitations_watch_ready"])
        same = dict(F.AMENDMENT_RULES, NHIDCL={"route": "r-nhidcl-cor", "citation": F.LISTING_PAGE})
        self.assertEqual(self.rejected(run_03, rules=same).reason, "instruction-not-separate")

    def test_a_replay(self):
        self.assert_replay("b08-03", run_03, D03, changed=lambda: run_03(drop=True))


class TestB08_04(B08Case):
    """B08.04 Re-designating a PWD road as a national highway leaves the named state buyer intact."""

    def test_a_original(self):
        out = run_04()
        self.assertEqual([(r["buyer"], r["project"]["road_number"], r["project"]["highway_owner"]) for r in out],
                         [("PWD-STA-RD2", "SH-12", "state"), ("PWD-STA-RD5", "MDR-41", "state")])
        self.assertEqual(digest(out), D04)

    def test_b_changed(self):
        original = run_04()
        out = run_04(road="NH-327A")
        self.assertEqual(out[0]["buyer"], "PWD-STA-RD2")
        self.assertEqual(out[0]["printed_party"], original[0]["printed_party"])
        self.assertEqual(out[0]["project"], {"road_number": "NH-327A", "road_class": "NH",
                                             "highway_owner": "national:MoRTH"})
        self.assertEqual(out[1], original[1])
        err = self.rejected(run_04, "NH-327A", None)
        self.assertEqual((err.reason, err.detail["nit"]), ("no-contracting-party", "PWD-NIT-17"))

    def test_a_replay(self):
        self.assert_replay("b08-04", run_04, D04, changed=lambda: run_04(road="NH-327A"))


class TestB08_05(B08Case):
    """B08.05 A bid link joins only a detail record of the same package; a homepage link verifies nothing."""

    def test_a_original(self):
        joined, home = run_05()
        self.assertEqual((joined["status"], joined["tender_id"], joined["transaction_verified"]),
                         ("joined", "2026_NHAI_900301_1", True))
        self.assertEqual((home["status"], home["reason"], home["transaction_verified"]),
                         ("link-unmatched", "homepage-only", False))
        self.assertEqual(digest([joined, home]), D05)

    def test_b_changed(self):
        ledger = self.ledger()
        self.assertEqual(ledger.put("b08-05", run_05()), "written")
        receipt = ledger.bytes()
        err = self.rejected(run_05, "Package-IV")
        self.assertEqual((err.reason, err.detail["found"], err.detail["tender_id"]),
                         ("package-mismatch", "Package-IV", "2026_NHAI_900302_1"))
        sibling = R.join_bid_link(F.BID_NOTICES[1], F.HOMEPAGE)
        self.assertEqual(sibling, run_05()[1])
        self.assertEqual(ledger.bytes(), receipt)

    def test_a_replay(self):
        self.assert_replay("b08-05", run_05, D05, changed=lambda: run_05("Package-IV"))


class TestGroupB08_1(B08Case):
    """B08-1 An NH number alone never identifies the contracting authority across ministry, PWD, NHAI and portal rows."""

    def test_group_scenario(self):
        out = run_g1()
        self.assertEqual(out["nh_authorities"], ["AG-NHIDCL", "MORTH-HQ", "NHAI-PIU-AGR", "PWD-STA-RD2", "unknown"])
        self.assertEqual(out["unknown"], ["AN-II", "N-03", "PR-44"])
        self.assertEqual(out["records"]["PWD-NIT-17"], {"road": "NH-327A", "authority": "PWD-STA-RD2",
                                                        "basis": "nit-party"})
        self.assertEqual(out["records"]["N-01"]["correction_route"], "verified")
        self.assertEqual(out["records"]["AN-III"]["legal_top"], "NHAI-HQ")
        self.assertNotIn("AG-NHAI", out["nh_authorities"])
        self.assert_replay("b08-g1", run_g1, DG1)
