"""B11 group 1 (Bihar buyer census): A, B and A-prime runs on synthetic menu, organisation, utility and works records."""
from v3.b11 import census as C
from v3.b11 import fixtures as F
from v3.b11.common import digest
from v3.b11.tests.base import B11Case

D01 = "51914567334291393666c8d3e93f77263b01d5c7f085b6f0b21a4bbba7a4086a"
D02 = "d1c5737e5b98dc3f7254c8d9297ede38e034630d26838a608befd21a65df5560"
D03 = "93ae848b0f92c6ad3f3f99cfd3a6fabcea46f71fe34832d334f63d8adf8dbf0d"
D04 = "e1303e05f5156fd46258a92a7eb4343aab8914c628903391ab7b25b3d7741a37"
D05 = "fe027ef6d8a3393a4b6fe3d353a97aa42052cd88ec0aaa69a88897c42e38f8c3"
DG1 = "3ee8653e6ae743e437f130bcb4397c0cc47da0a7126ce0c084463efe1c7dcd54"


def run_01(split_excise=False, drop=()):
    return C.reconcile_menu(F.menu(split_excise), F.allocation(), F.grants(drop))


def run_02(rename_board=False):
    return C.mandates(F.org_entries(rename_board), F.purchase_orders(), F.SUCCESSIONS, F.SPENDING, F.BOARDS)


def run_03(company="BSPTCL", lots=("01", "02"), invitations=None):
    return C.apply_correction(invitations or F.invitations(), F.UTILITY_ORDERS, F.correction(company, lots))


def run_04(same_district=False):
    return C.works_identities(F.works_notices(same_district), F.ROSTER)


def run_05(extra_hospital=False, notices=None):
    return C.delegated_invitations(notices or F.delegated_notices(extra_hospital), F.DELEGATIONS)


def run_g1(notices=None, correction=None):
    return C.state_register(run_01(), F.COMPANIES, notices or F.UTILITY_NOTICES, F.invitations(), F.UTILITY_ORDERS,
                            correction or F.correction(), run_05())


class TestB11_01(B11Case):
    """B11.01 Two Excise labels and Registration resolve to one legal department through the allocation order."""

    def test_a_original(self):
        out = run_01()
        self.assertEqual(out["legal_count"], 46)
        self.assertEqual(out["departments"]["PER"]["links"], ["M46", "M47", "M48"])
        self.assertEqual(out["departments"]["PER"]["grant_head"], "SYN-DEMAND-46")
        self.assertEqual(out["pending"], [])
        held = run_01(drop=("PER",))
        self.assertEqual((held["legal_count"], held["pending"], held["pending_candidates"]),
                         (45, ["M46", "M47", "M48"], ["PER"]))
        self.assertEqual({held["links"][k]["reason"] for k in held["pending"]}, {"no-grant-head"})
        self.assertEqual(digest(out), D01)

    def test_b_changed(self):
        original = run_01()
        out = run_01(split_excise=True)
        self.assertEqual(out["legal_count"], 46)
        self.assertEqual(out["departments"]["PER"]["links"], ["M46", "M47", "M48"])
        self.assertEqual(out["departments"]["PER"]["urls"], ["https://excise.bihar.invalid/",
                                                             "https://state.bihar.invalid/dept/excise",
                                                             "https://state.bihar.invalid/dept/registration"])
        self.assertEqual((out["links"]["M46"]["dept"], out["links"]["M47"]["dept"]), ("PER", "PER"))
        self.assertEqual(out["departments"]["ENERGY"], original["departments"]["ENERGY"])
        self.assertEqual(out["departments"]["RCD"], original["departments"]["RCD"])

    def test_a_replay(self):
        again = self.assert_replay("b11-01", run_01, D01)
        self.assertEqual(again["legal_count"], 46)


class TestB11_02(B11Case):
    """B11.02 Every entry cites its purchase order; a renamed board without a succession order keeps its history."""

    def test_a_original(self):
        out = run_02()
        self.assertEqual((len(out["entries"]), out["cited"], out["unresolved"]), (59, 58, ["ORG-59"]))
        self.assertEqual(out["entries"]["ORG-13"]["successor"],
                         {"name": "SYN Dairy Federation", "from": "2026-04-01", "order": "SYN-SUCC-13",
                          "confirmed_by": ["SYN-BOARD-13", "SYN-SPEND-0413"]})
        self.assertEqual(out["entries"]["ORG-12"]["history"], ["N-ORG-12-2025-01", "N-ORG-12-2026-03"])
        self.assertEqual(out["unlinked"], [])
        self.assertEqual(digest(out), D02)

    def test_b_changed(self):
        original = run_02()
        out = run_02(rename_board=True)
        board = out["entries"]["ORG-12"]
        self.assertEqual((board["name"], board["successor"]), ("SYN Fisheries Board", None))
        self.assertEqual(board["history"], ["N-ORG-12-2025-01", "N-ORG-12-2026-03"])
        self.assertEqual(out["unlinked"], [{"entry": "ORG-12", "name": "SYN Matsya Vikas Nigam",
                                            "reason": "no-succession-order"}])
        self.assertEqual(out["entries"]["ORG-13"], original["entries"]["ORG-13"])
        self.assertEqual(out["cited"], 58)
        board_seen = F.BOARDS + [{"record": "SYN-BOARD-12", "name": "SYN Matsya Vikas Nigam", "date": "2026-11-01"}]
        proof_only = C.mandates(F.org_entries(True), F.purchase_orders(), F.SUCCESSIONS, F.SPENDING, board_seen)
        self.assertIsNone(proof_only["entries"]["ORG-12"]["successor"])
        self.assertEqual(proof_only["unlinked"], out["unlinked"])

    def test_a_replay(self):
        again = self.assert_replay("b11-02", run_02, D02)
        self.assertIsNone(again["entries"]["ORG-12"]["successor"])


class TestB11_03(B11Case):
    """B11.03 A BSPTCL order extends only BSPTCL NIT 46 lots and can never authorise a BSPGCL correction."""

    def test_a_original(self):
        out = run_03()
        lots = out[F.NIT46]["lots"]
        self.assertEqual((lots["01"]["close"], lots["02"]["close"]), ("2026-12-21T15:00", "2026-12-21T15:00"))
        self.assertEqual(lots["01"]["history"], [{"correction": "SYN-CORR-46-1", "order": "SYN-BSPTCL-ORD-46-EXT",
                                                  "from": "2026-12-04T15:00", "to": "2026-12-21T15:00"}])
        self.assertEqual(out[F.GEN46], F.invitations()[F.GEN46])
        register = C.energy_register(F.COMPANIES, F.UTILITY_NOTICES)
        self.assertEqual((register["BSPTCL"]["notices"], register["BSPGCL"]["notices"]), (["UN-1", "UN-5"], ["UN-2"]))
        self.assertEqual(digest(out), D03)

    def test_b_changed(self):
        before = F.invitations()
        err = self.rejected(run_03, company="BSPGCL", invitations=before)
        self.assertEqual((err.reason, err.detail["order_company"], err.detail["correction_company"]),
                         ("order-scope-mismatch", "BSPTCL", "BSPGCL"))
        self.assertEqual(before, F.invitations())
        self.assertEqual(before[F.GEN46]["lots"]["01"]["close"], "2026-12-10T15:00")
        shared = dict(F.invitations(), **{"BSPGCL|TX-PROC-PATNA|NIT-46/2026-27": F.invitations()[F.NIT46]})
        same_div = dict(F.correction("BSPGCL"), division="TX-PROC-PATNA")  # only the company differs from the order
        err = self.rejected(C.apply_correction, shared, F.UTILITY_ORDERS, same_div)
        self.assertEqual((err.reason, err.detail["order_company"], err.detail["correction_company"]),
                         ("order-scope-mismatch", "BSPTCL", "BSPGCL"))
        self.assertEqual(self.rejected(run_03, lots=()).reason, "lot-scope-missing")
        swapped = dict(F.UTILITY_NOTICES[0], header="BSPGCL")
        self.assertEqual(self.rejected(C.energy_register, F.COMPANIES, [swapped]).reason, "company-division-mismatch")
        self.assertEqual(run_03()[F.NIT35], F.invitations()[F.NIT35])

    def test_a_replay(self):
        again = self.assert_replay("b11-03", run_03, D03)
        twice = C.apply_correction(again, F.UTILITY_ORDERS, F.correction())
        self.assertEqual(twice, again)
        self.assertEqual(len(twice[F.NIT46]["lots"]["01"]["history"]), 1)


class TestB11_04(B11Case):
    """B11.04 One district with road, rural-road, bridge and building issuers keeps four purchasing identities."""

    def test_a_original(self):
        out = run_04()
        self.assertEqual(out["districts"]["Nalanda"], ["BCD|Building Division Bihar Sharif|Nalanda",
                                                       "RCD|Road Division Bihar Sharif|Nalanda"])
        self.assertEqual(out["districts"]["Gaya"], ["BRPNN|Bridge Works Division Gaya|Gaya", "RWD|Works Division Gaya|Gaya"])
        self.assertEqual(len(out["invitations"]), 5)
        self.assertEqual(digest(out), D04)

    def test_b_changed(self):
        original = run_04()
        out = run_04(same_district=True)
        self.assertEqual(out["districts"]["Nalanda"], ["BCD|Building Division Bihar Sharif|Nalanda",
                                                       "BRPNN|Bridge Works Division Bihar Sharif|Nalanda",
                                                       "RCD|Road Division Bihar Sharif|Nalanda",
                                                       "RWD|Works Division Bihar Sharif|Nalanda"])
        self.assertNotIn("Gaya", out["districts"])
        self.assertEqual(len(out["invitations"]), 5)
        kinds = sorted(v["kind"] for k, v in out["invitations"].items() if k.endswith("|Nalanda|07/2026-27"))
        self.assertEqual(kinds, ["bridge", "building", "road", "rural-road"])
        self.assertEqual(out["districts"]["Patna"], original["districts"]["Patna"])
        stray = dict(F.works_notices()[0], id="W9", district="Saharsa")
        self.assertEqual(self.rejected(C.works_identities, [stray], F.ROSTER).reason, "division-not-on-roster")

    def test_a_replay(self):
        again = self.assert_replay("b11-04", run_04, D04)
        self.assertEqual(len(again["invitations"]), 5)


class TestB11_05(B11Case):
    """B11.05 Central purchasing for hospitals stays one invitation; each receiving hospital is a delivery site."""

    def test_a_original(self):
        out = run_05()
        central = out["invitations"]["BMSICL|BMSICL/SYN/2026-27/014"]
        self.assertEqual((central["buyer"], central["delegation"], len(central["delivery_sites"])),
                         ("BMSICL", "SYN-DEL-HEALTH-01", 3))
        self.assertEqual(out["buyers"], ["BEPC Patna", "BMSICL", "Gaya Municipal Corporation",
                                         "SYN Gram Panchayat Bodh Gaya"])
        self.assertEqual((len(out["invitations"]), out["sites"]), (4, 7))
        self.assertEqual(digest(out), D05)

    def test_b_changed(self):
        original = run_05()
        out = run_05(extra_hospital=True)
        central = out["invitations"]["BMSICL|BMSICL/SYN/2026-27/014"]
        self.assertEqual(len(central["delivery_sites"]), 4)
        self.assertIn("SYN Sub-divisional Hospital Benipur", central["delivery_sites"])
        self.assertEqual((len(out["invitations"]), out["buyers"], out["sites"]), (4, original["buyers"], 8))
        self.assertEqual(out["invitations"]["BEPC Patna|BEPC/SYN/2026-27/031"],
                         original["invitations"]["BEPC Patna|BEPC/SYN/2026-27/031"])
        early = [dict(F.delegated_notices()[0], date="2025-03-01")]
        self.assertEqual(self.rejected(run_05, notices=early).reason, "no-delegation-in-force")

    def test_a_replay(self):
        again = self.assert_replay("b11-05", run_05, D05)
        self.assertEqual(len(again["invitations"]), 4)


class TestGroupB11_1(B11Case):
    """B11-1 Delegated electricity buyers stay distinct under the one Energy department of one state."""

    def test_group_check(self):
        out = run_g1()
        self.assertEqual(out["power_buyers"], ["BSPGCL", "BSPHCL", "BSPTCL", "NBPDCL", "SBPDCL"])
        self.assertEqual(out["parents"], {"BSPGCL": "BSPHCL", "BSPHCL": "ENERGY", "BSPTCL": "BSPHCL",
                                          "NBPDCL": "BSPHCL", "SBPDCL": "BSPHCL"})
        self.assertEqual((out["departments"], out["energy_department"]), (46, ["M01"]))
        self.assertEqual(out["notices"]["NBPDCL"], ["UN-3"])
        self.assertEqual(out["notices"]["SBPDCL"], ["UN-4"])
        self.assertEqual(out["changed_lots"], [F.NIT46 + "#01", F.NIT46 + "#02"])
        self.assertIn("BMSICL", out["delegated_buyers"])
        crossed = F.correction("BSPGCL")
        self.assertEqual(self.rejected(run_g1, correction=crossed).reason, "order-scope-mismatch")
        merged = [dict(F.UTILITY_NOTICES[2], header="SBPDCL")]
        self.assertEqual(self.rejected(run_g1, notices=merged).reason, "company-division-mismatch")
        self.assert_replay("b11-g1", run_g1, DG1)
