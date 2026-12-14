"""B07 group 1 (rail directory): A, B and A-prime runs on synthetic Board, zone, division, workshop and unit records."""
from v3.b07 import directory as D
from v3.b07 import fixtures as F
from v3.b07.common import digest
from v3.b07.tests.base import B07Case

D01 = "491c7de73419505b04fa466c985c69fd30f2d6d6e7c0c6fe82cd4c1d662dd2ad"
D02 = "d2c53a5db15921e62b1f09d70cee69e9399ecfdeffbf692782f5b56bb72dd7f6"
D03 = "93cf47c7023f44d57e8aa9f2e2cfd7247c3e3990efdbd030c44864965d42208a"
D04 = "64f036bdc6a35e5970bcad0ebfea1a0ba96a0f1343a4e662ba412e2768583797"
D05 = "ca094c4e81dfc6e6b15e0a486274d3c92de9d4acf5e83e2b27b617e3652292bd"
DG1 = "b09cf01524237dbedb3d87c38db042d2ea63939fde788db56c200de164d57328"
CR = "CR-HQ-W-14-2026"


def run_01(board_mirror=False, extra=()):
    return D.assign_issuer(F.ORGS, F.OFFICES, F.copies(board_mirror) + list(extra))


def run_02(new_division=False, as_of=F.AS_OF):
    return D.division_roster(F.charts(new_division), F.TENDER_INDEX, as_of)


def run_03(shared_address=False, extra=()):
    return D.link_workshop_notices(F.units(shared_address), F.unit_notices(shared_address) + list(extra))


def run_04(same_depot=False):
    return D.procurement_identities(F.ENTITIES, F.buyer_notices(same_depot))


def run_05(backdate=False, extra=()):
    return D.unit_leads(F.leads(backdate) + list(extra), F.IREPS_WINDOWS, F.IREPS_INDEX)


def run_g1(drop_site=False, notices=None):
    return D.place_notices(notices or F.placed_notices(drop_site), F.ORGS, F.OFFICES, F.copies(), F.charts(), F.AS_OF,
                           F.units(), F.unit_notices(), F.ENTITIES, F.buyer_notices(), F.leads(), F.IREPS_WINDOWS,
                           F.IREPS_INDEX)


class TestB07_01(B07Case):
    """B07.01 A zonal invitation keeps its named issuer when the Railway Board republishes it."""

    def test_a_original(self):
        out = run_01()
        cr = out[CR]
        self.assertEqual((cr["issuer"], cr["org"], cr["org_kind"]), ("OF-CR-PCE", "ZN-CR", "zone"))
        self.assertEqual(cr["copies"], ["CP-1", "CP-2", "CP-3"])
        self.assertEqual(cr["board_copies"], ["CP-2"])
        self.assertEqual(out["WR-HQ-S-03-2026"]["issuer"], "OF-WR-PCMM")
        self.assertEqual(digest(out), D01)

    def test_b_changed(self):
        original = run_01()
        out = run_01(board_mirror=True)
        cr = out[CR]
        self.assertEqual((cr["issuer"], cr["org"], cr["org_kind"]), ("OF-CR-PCE", "ZN-CR", "zone"))
        self.assertEqual(cr["board_copies"], ["CP-2", "CP-3"])
        self.assertEqual(cr["mastheads"]["CP-3"], "RB")
        self.assertEqual(out["WR-HQ-S-03-2026"], original["WR-HQ-S-03-2026"])
        board_issued = {"copy": "CP-9", "ref": CR, "host": "rb.rail.invalid", "masthead": "Railway Board",
                        "issuer_line": "Executive Director Works, Railway Board invites tenders"}
        err = self.rejected(run_01, extra=[board_issued])
        self.assertEqual((err.reason, err.detail), ("issuer-conflict", {"ref": CR, "issuers": ["OF-CR-PCE", "OF-RB-ED"]}))
        unnamed = dict(board_issued, issuer_line="Tenders are invited by the undersigned")
        self.assertEqual(self.rejected(run_01, extra=[unnamed]).reason, "unknown-issuer")

    def test_a_replay(self):
        again = self.assert_replay("b07-01", run_01, D01)
        self.assertEqual(again[CR]["issuer"], "OF-CR-PCE")


class TestB07_02(B07Case):
    """B07.02 A division absent from the zonal tender index stays on the dated organisational roster."""

    def test_a_original(self):
        out = run_02()
        cr = out["zones"]["ZN-CR"]
        self.assertEqual((cr["chart"], cr["date"]), ("SYN-CR-ORG-2026-04", "2026-04-01"))
        self.assertEqual(list(cr["divisions"]), ["DIV-CR-BB", "DIV-CR-PA", "DIV-CR-BSL", "DIV-CR-NGP", "DIV-CR-SUR"])
        self.assertEqual(cr["divisions"]["DIV-CR-BB"]["tenders"], 2)
        self.assertEqual(cr["divisions"]["DIV-CR-SUR"], {"name": "Solapur", "tenders": 0, "in_index": False})
        self.assertEqual(out["unmatched"], ["XX-STR-99-2026"])
        self.assertEqual(digest(out), D02)

    def test_b_changed(self):
        original = run_02()
        out = run_02(new_division=True)
        cr = out["zones"]["ZN-CR"]
        self.assertEqual(cr["chart"], "SYN-CR-ORG-2026-10")
        self.assertEqual(cr["divisions"]["DIV-CR-NEW"], {"name": "Synthetic New Division", "tenders": 0, "in_index": False})
        for code, row in original["zones"]["ZN-CR"]["divisions"].items():
            self.assertEqual(cr["divisions"][code], row)
        self.assertEqual(out["zones"]["ZN-WR"], original["zones"]["ZN-WR"])
        self.assertEqual(out["unmatched"], original["unmatched"])
        earlier = run_02(new_division=True, as_of="2026-09-30")
        self.assertNotIn("DIV-CR-NEW", earlier["zones"]["ZN-CR"]["divisions"])
        undated = F.charts(True)
        undated[2]["date"] = ""
        err = self.rejected(D.division_roster, undated, F.TENDER_INDEX, F.AS_OF)
        self.assertEqual((err.reason, err.detail), ("undated-chart", {"chart": "SYN-CR-ORG-2026-10"}))

    def test_a_replay(self):
        self.assert_replay("b07-02", run_02, D02)


class TestB07_03(B07Case):
    """B07.03 A workshop buying on its own delegation keeps its notices under a shared production unit."""

    def test_a_original(self):
        out = run_03()
        units = out["units"]
        self.assertEqual(units["WS-LOCO-A"]["notices"], ["LOCO-A/ST/101/2026", "LOCO-A/ST/102/2026"])
        self.assertEqual(units["WS-LOCO-B"]["notices"], ["LOCO-B/ST/201/2026"])
        self.assertEqual(units["PU-LOCO"]["notices"], ["LOCO/ST/301/2026", "LOCO/HQ/401/2026"])
        self.assertEqual(units["WS-LOCO-C"]["notices"], [])
        self.assertEqual(out["basis"]["LOCO/ST/301/2026"], {"unit": "PU-LOCO", "basis": "parent-delegation"})
        self.assertEqual(digest(out), D03)

    def test_b_changed(self):
        original = run_03()
        self.assertEqual(F.units(True)[1]["address"], F.units(True)[2]["address"])
        out = run_03(shared_address=True)
        self.assertEqual(out["units"]["WS-LOCO-A"]["notices"], ["LOCO-A/ST/101/2026", "LOCO-A/ST/102/2026"])
        self.assertEqual(out["units"]["WS-LOCO-B"]["notices"], ["LOCO-B/ST/201/2026"])
        self.assertEqual(out["units"]["PU-LOCO"], original["units"]["PU-LOCO"])
        self.assertEqual(out, original)
        stray = {"ref": "LOCO-X/ST/900/2026", "signatory": "Section Officer/Stores", "address": "Main Gate, Loco Works Campus"}
        err = self.rejected(run_03, shared_address=True, extra=[stray])
        self.assertEqual((err.reason, err.detail["units"]), ("ambiguous-address", ["WS-LOCO-A", "WS-LOCO-B"]))
        own = dict(stray, address="Block A, Loco Works Campus")
        self.assertEqual(run_03(extra=[own])["basis"]["LOCO-X/ST/900/2026"], {"unit": "WS-LOCO-A", "basis": "address"})
        twin = F.units()
        twin[2]["purchase_officer"] = twin[1]["purchase_officer"]
        self.assertEqual(self.rejected(D.link_workshop_notices, twin, F.unit_notices()).reason, "shared-purchase-officer")

    def test_a_replay(self):
        self.assert_replay("b07-03", run_03, D03)


class TestB07_04(B07Case):
    """B07.04 A metro corporation and a railway PSU in one city keep distinct procurement identities."""

    def test_a_original(self):
        out = run_04()
        psu, metro = out["entities"]["PSU-SRIC"], out["entities"]["METRO-SMRC"]
        self.assertNotEqual(psu["key"], metro["key"])
        self.assertEqual((psu["kind"], metro["kind"]), ("railway-psu", "metro"))
        self.assertEqual(out["by_city"], {"Mumbai": ["METRO-SMRC", "PSU-SRIC"]})
        self.assertEqual(psu["notices"], ["SRIC/DEPOT/11/2026", "SRIC/TRACK/12/2026"])
        self.assertEqual(metro["notices"], ["SMRC/CIVIL/07/2026"])
        self.assertEqual(digest(out), D04)

    def test_b_changed(self):
        original = run_04()
        out = run_04(same_depot=True)
        self.assertEqual(out["projects"]["SYN-DEPOT-1"], ["METRO-SMRC", "PSU-SRIC"])
        for eid in ("PSU-SRIC", "METRO-SMRC"):
            self.assertEqual(out["entities"][eid]["key"], original["entities"][eid]["key"])
            self.assertEqual(out["entities"][eid]["notices"], original["entities"][eid]["notices"])
        self.assertEqual(out["entities"]["PSU-SRIC"], original["entities"]["PSU-SRIC"])
        self.assertEqual(out["entities"]["METRO-SMRC"]["projects"], ["SYN-DEPOT-1"])
        twins = [dict(F.ENTITIES[0]), dict(F.ENTITIES[1], entity_id="SYN-CIN-0001")]
        err = self.rejected(D.procurement_identities, twins, [])
        self.assertEqual((err.reason, err.detail["entity_id"]), ("duplicate-entity-id", "SYN-CIN-0001"))
        crossed = F.buyer_notices(True)
        crossed[2]["entity_id"] = "SYN-CIN-0001"
        err = self.rejected(D.procurement_identities, F.ENTITIES, crossed)
        self.assertEqual((err.reason, err.detail["ref"]), ("identity-mismatch", "SMRC/CIVIL/07/2026"))

    def test_a_replay(self):
        self.assert_replay("b07-04", run_04, D04)


class TestB07_05(B07Case):
    """B07.05 A hospital notice absent from IREPS stays a unit-level lead with its own source date."""

    def test_a_original(self):
        out = run_05()
        self.assertEqual(out["L-HOSP"]["status"], "unit-lead")
        self.assertEqual((out["L-HOSP"]["source_date"], out["L-HOSP"]["window"]), ("2026-11-20", "HOSP-CR-BY/W2"))
        self.assertEqual((out["L-WS"]["status"], out["L-ZONE"]["status"]), ("matched-ireps", "matched-ireps"))
        self.assertEqual(digest(out), D05)

    def test_b_changed(self):
        original = run_05()
        out = run_05(backdate=True)
        hosp = out["L-HOSP"]
        self.assertEqual((hosp["status"], hosp["source_date"], hosp["window"]),
                         ("unit-lead", "2026-11-05", "HOSP-CR-BY/W1"))
        self.assertEqual(hosp["source_url"], "https://cr.rail.invalid/hospital/88")
        self.assertEqual(out["L-WS"], original["L-WS"])
        self.assertEqual(out["L-ZONE"], original["L-ZONE"])
        stale = {"lead": "L-OLD", "unit": "HOSP-CR-BY", "kind": "hospital", "ref": "BYH/MED/12/2026",
                 "source_date": "2026-10-02", "url": "https://cr.rail.invalid/hospital/12"}
        self.assertEqual(run_05(extra=[stale])["L-OLD"]["status"], "unit-lead-uncompared")
        err = self.rejected(run_05, extra=[dict(stale, source_date="")])
        self.assertEqual((err.reason, err.detail), ("undated-lead", {"lead": "L-OLD"}))

    def test_a_replay(self):
        self.assert_replay("b07-05", run_05, D05)


class TestGroupB07_1(B07Case):
    """B07-1 A posting office is never taken as the worksite."""

    def test_group(self):
        out = run_g1()
        self.assertEqual(out[CR], {"issuer": "OF-CR-PCE", "posting_city": "Mumbai", "worksite": "Jalgaon yard",
                                   "worksite_division": "DIV-CR-BSL", "basis": "NIT para 2 (location of work)"})
        self.assertEqual((out["WR-HQ-S-03-2026"]["posting_city"], out["WR-HQ-S-03-2026"]["worksite"]),
                         ("Mumbai", "Ahmedabad stores depot"))
        self.assertEqual(out["SMRC/CIVIL/07/2026"]["issuer"], "METRO-SMRC")
        self.assertEqual(out["LOCO-B/ST/201/2026"]["issuer"], "WS-LOCO-B")
        self.assertEqual(out["BYH/MED/88/2026"], {"issuer": "HOSP-CR-BY", "posting_city": "Mumbai", "worksite": None,
                                                  "worksite_division": None, "basis": "worksite-not-stated"})
        self.assertTrue(all(v["worksite"] != v["posting_city"] for v in out.values()))
        dropped = run_g1(drop_site=True)
        self.assertEqual((dropped[CR]["worksite"], dropped[CR]["basis"]), (None, "worksite-not-stated"))
        self.assertEqual(dropped[CR]["posting_city"], "Mumbai")
        self.assertEqual(dropped["WR-HQ-S-03-2026"], out["WR-HQ-S-03-2026"])
        rows = F.placed_notices()
        rows[0]["site_clause"]["division"] = "DIV-CR-GHOST"
        err = self.rejected(run_g1, notices=rows)
        self.assertEqual((err.reason, err.detail["division"]), ("site-division-not-on-roster", "DIV-CR-GHOST"))
        self.assert_replay("b07-g1", run_g1, DG1)
