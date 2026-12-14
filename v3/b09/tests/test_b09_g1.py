"""B09 group 1 (enterprise ownership): A, B and A-prime runs on synthetic directories, owners, units and channels."""
from v3.b09 import fixtures as F
from v3.b09 import ownership as O
from v3.b09.common import digest
from v3.b09.tests.base import B09Case

D01 = "2142f0fde98d2ad807b971e4dd6968fdabb5251dd179d1213263e6109351fa60"
D02 = "8aac23ad123450280ee9132fec4bffee92e2c9baa5375e2f3a1d372b24c74446"
D03 = "725e4b310ca67775c5c8cd234cb227beb906998a045eddd4f75a56afffa24e83"
D04 = "6e2d9e4ffcf740184d647c97c251ba044c058680299a09bdd858f250a1424e3e"
D05 = "1bad73d1234f59057d7bb4449e776c93955f7d89ebf126cac095364aeb827f47"
DG1 = "8a97870080d5516c6ffb06dbe0577bec0b3f0305b8e199d9384f58ba9fd2aa1c"


def run_01(spelling="Coal India Limited", dirs=None):
    return O.reconcile_directories(dirs or F.directories(spelling))


def run_02(joint_venture=False, rows=None):
    return O.subsidiary_routes(F.PARENT, rows or F.ownership(joint_venture), F.ROUTE_CHECKS)


def run_03(moved=False, disclosures=None):
    return O.ownership_class(F.enterprises(moved), disclosures or F.DISCLOSURES, F.AS_OF)


def run_04(same_officer=False, rows=None):
    return O.purchasing_units(rows or F.invitations(same_officer))


def run_05(drop=False, pages=None):
    return O.unit_channels(F.UNITS, pages or F.unit_pages(drop))


def run_g1(drop_correction=False):
    return O.enterprise_view(F.directories(), F.PARENT, F.group1_ownership(), F.group1_checks(), F.enterprises(),
                             F.DISCLOSURES, F.AS_OF, F.group1_invitations(), F.group1_pages(drop_correction))


class TestB09_01(B09Case):
    """B09.01 The registration number joins rows across two dated lists; a respelt name only adds a variant."""

    def test_a_original(self):
        out = run_01()
        cil = out["companies"][F.CIN_CIL]
        self.assertEqual(cil["names"], ["Coal India Limited"])
        self.assertEqual([(s["source"], s["date"]) for s in cil["sources"]],
                         [("DIR-PE", "2026-03-31"), ("DIR-REG", "2026-05-15")])
        self.assertEqual(sorted(out["companies"]), [F.CIN_NMDC, F.CIN_CIL, F.CIN_NTPC])
        self.assertEqual(out["reconciled"], [F.CIN_CIL])
        self.assertEqual([r["reason"] for r in out["review"]],
                         ["no-registration-number", "malformed-registration-number"])
        self.assertEqual(digest(out), D01)

    def test_b_changed(self):
        original = run_01()
        out = run_01("COAL INDIA LTD.")
        cil = out["companies"][F.CIN_CIL]
        self.assertEqual(len(out["companies"]), 3)
        self.assertEqual(cil["names"], ["COAL INDIA LTD.", "Coal India Limited"])
        self.assertEqual([(s["source"], s["date"], s["name"]) for s in cil["sources"]],
                         [("DIR-PE", "2026-03-31", "Coal India Limited"), ("DIR-REG", "2026-05-15", "COAL INDIA LTD.")])
        self.assertEqual(cil["key"], original["companies"][F.CIN_CIL]["key"])
        self.assertEqual(out["reconciled"], [F.CIN_CIL])
        for cin in (F.CIN_NMDC, F.CIN_NTPC):
            self.assertEqual(out["companies"][cin], original["companies"][cin])
        self.assertEqual(out["review"], original["review"])
        undated = F.directories("COAL INDIA LTD.")
        undated[1]["edition"] = None
        self.assertEqual(self.rejected(run_01, dirs=undated).detail, {"source": "DIR-REG"})

    def test_a_replay(self):
        self.assert_replay("b09-01", run_01, D01, changed=lambda: run_01("COAL INDIA LTD."))


class TestB09_02(B09Case):
    """B09.02 Parent page verified; MCL checked on its own host, NCL and the venture stay open."""

    def test_a_original(self):
        out = run_02()
        self.assertEqual(out["parent"]["status"], "verified")
        self.assertEqual(out["verified"], ["SUB-MCL"])
        ncl = out["entities"]["SUB-NCL"]["route_check"]
        self.assertEqual((ncl["status"], ncl["reason"]), ("unverified", "parent-page-only"))
        self.assertEqual(out["entities"]["SUB-MCL"]["ownership"]["date"], "2026-03-31")
        self.assertEqual(digest(out), D02)

    def test_b_changed(self):
        original = run_02()
        out = run_02(joint_venture=True)
        jv = out["entities"]["JV-CIL-NTPC"]
        self.assertEqual((jv["kind"], jv["ownership"]["share"], jv["route_check"]["status"], jv["route_check"]["reason"]),
                         ("joint-venture", "50", "unverified", "no-own-route"))
        self.assertEqual(out["unverified"], ["JV-CIL-NTPC", "SUB-NCL"])
        self.assertEqual(out["verified"], ["SUB-MCL"])
        self.assertEqual(out["parent"], original["parent"])
        for e in ("SUB-MCL", "SUB-NCL"):
            self.assertEqual(out["entities"][e], original["entities"][e])
        self.assertNotEqual(jv["route_check"]["id"], out["entities"]["SUB-MCL"]["route_check"]["id"])
        undated = F.ownership(True)
        undated[2]["date"] = None
        err = self.rejected(run_02, rows=undated)
        self.assertEqual((err.reason, err.detail["entity"]), ("undated-ownership-record", "JV-CIL-NTPC"))

    def test_a_replay(self):
        self.assert_replay("b09-02", run_02, D02, changed=lambda: run_02(joint_venture=True))


class TestB09_03(B09Case):
    """B09.03 Ownership follows the latest dated disclosure; the hosting portal is recorded on its own."""

    def test_a_original(self):
        out = run_03()
        self.assertEqual({k: (v["ownership"], v["host_scope"]) for k, v in out.items()},
                         {"SPSU-MDC": ("state:ST-A", "state"), "PSU-CIL": ("central", "central"),
                          "SPSU-POW": ("unknown", "central")})
        self.assertEqual(out["SPSU-MDC"]["basis"]["date"], "2026-07-01")
        self.assertEqual(digest(out), D03)

    def test_b_changed(self):
        original = run_03()
        out = run_03(moved=True)
        mdc = out["SPSU-MDC"]
        self.assertEqual((mdc["ownership"], mdc["transaction_host"], mdc["host_scope"]),
                         ("state:ST-A", "https://central-eproc.invalid/", "central"))
        self.assertEqual(mdc["basis"], original["SPSU-MDC"]["basis"])
        self.assertEqual((out["PSU-CIL"], out["SPSU-POW"]), (original["PSU-CIL"], original["SPSU-POW"]))
        clash = F.DISCLOSURES + [dict(F.DISCLOSURES[1], controlling_government="central")]
        err = self.rejected(run_03, True, clash)
        self.assertEqual((err.reason, err.detail["date"]), ("conflicting-disclosure", "2026-07-01"))

    def test_a_replay(self):
        self.assert_replay("b09-03", run_03, D03, changed=lambda: run_03(moved=True))


class TestB09_04(B09Case):
    """B09.04 Units key on company plus printed office code, so a shared officer label merges nothing."""

    def test_a_original(self):
        out = run_04()
        self.assertEqual({k: (v["plant"], v["invitations"]) for k, v in out.items()},
                         {"PSU-STL/MM-P1-07": ("P-ONE", ["INV-1", "INV-2"]),
                          "PSU-STL/MM-P2-03": ("P-TWO", ["INV-3"])})
        self.assertEqual(out["PSU-STL/MM-P2-03"]["officers"], ["Officer M (synthetic)"])
        self.assertEqual(digest(out), D04)

    def test_b_changed(self):
        original = run_04()
        out = run_04(same_officer=True)
        self.assertEqual(sorted(out), ["PSU-STL/MM-P1-07", "PSU-STL/MM-P2-03"])
        self.assertEqual(out["PSU-STL/MM-P2-03"]["officers"], ["Officer K (synthetic)"])
        self.assertEqual(out["PSU-STL/MM-P2-03"]["key"], original["PSU-STL/MM-P2-03"]["key"])
        self.assertNotEqual(out["PSU-STL/MM-P1-07"]["key"], out["PSU-STL/MM-P2-03"]["key"])
        self.assertEqual(out["PSU-STL/MM-P1-07"], original["PSU-STL/MM-P1-07"])
        clash = F.invitations(True)
        clash[2]["cover"] = clash[2]["cover"].replace("MM-P2-03", "MM-P1-07")
        err = self.rejected(run_04, rows=clash)
        self.assertEqual((err.reason, err.detail["plants"]), ("office-plant-conflict", ["P-ONE", "P-TWO"]))

    def test_a_replay(self):
        self.assert_replay("b09-04", run_04, D04, changed=lambda: run_04(same_officer=True))


class TestB09_05(B09Case):
    """B09.05 Invitation and correction checks are counted per unit; either missing leaves the unit open."""

    def test_a_original(self):
        out = run_05()
        self.assertEqual({u: v["status"] for u, v in out.items()},
                         {"PSU-STL/MM-P1-07": "watch-ready", "PSU-STL/MM-P2-03": "watch-ready"})
        self.assertEqual(out["PSU-STL/MM-P1-07"]["checks"]["correction"]["url"], "https://stl.invalid/p1/corrigenda/")
        self.assertEqual(digest(out), D05)

    def test_b_changed(self):
        original = run_05()
        out = run_05(drop=True)
        p1 = out["PSU-STL/MM-P1-07"]
        self.assertEqual((p1["status"], p1["gaps"]), ("gap", ["correction-unchecked"]))
        self.assertEqual(p1["checks"]["invitation"], original["PSU-STL/MM-P1-07"]["checks"]["invitation"])
        self.assertEqual(p1["checks"]["correction"]["status"], "unchecked")
        self.assertEqual(out["PSU-STL/MM-P2-03"], original["PSU-STL/MM-P2-03"])
        undated = F.unit_pages(True)
        undated["PSU-STL/MM-P2-03"]["correction"]["observed"] = None
        err = self.rejected(run_05, pages=undated)
        self.assertEqual((err.reason, err.detail["channel"]), ("undated-observation", "correction"))

    def test_a_replay(self):
        self.assert_replay("b09-05", run_05, D05, changed=lambda: run_05(drop=True))


class TestGroupB09_1(B09Case):
    """B09-1 Live entities need their own checked route and ready units; the parent's page lends none."""

    def test_group_scenario(self):
        out = run_g1()
        self.assertEqual(out["entities"]["PSU-CIL"]["route"], "verified")
        self.assertEqual(out["live"], ["PSU-CIL", "SUB-MCL"])
        self.assertEqual(out["held"], ["JV-CIL-NTPC", "SUB-NCL"])
        self.assertEqual(out["live_count"], 2)
        changed = run_g1(drop_correction=True)
        self.assertEqual((changed["live"], changed["live_count"]), (["PSU-CIL"], 1))
        self.assertEqual(changed["entities"]["PSU-CIL"], out["entities"]["PSU-CIL"])
        self.assert_review("B09-1", run_g1, lambda: run_g1(True),
                           ["entities.SUB-MCL.units", "held", "live", "live_count"])
        self.assert_replay("b09-g1", run_g1, DG1, changed=lambda: run_g1(True))
