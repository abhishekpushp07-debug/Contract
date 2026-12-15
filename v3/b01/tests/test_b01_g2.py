"""B01 group 2 (state and local baseline): A, B and A-prime runs on synthetic jurisdiction, LGD and roster fixtures."""
from v3.b01 import fixtures as F
from v3.b01 import local as L
from v3.b01.common import Rejected, digest
from v3.b01.tests.base import B01Case

D06 = "3006eb42c6ab1af2e385e9784533df0115688eacbb64c9a4e2895ec63e6253ec"
D07 = "81d6690e7b7a31776bc74c7e573fb23846837651f6417bda73b4b93460171fe6"
D08 = "a99023c9c6e107a2e9fb77e4375604219250b587b9842b4811dea5e7223d066e"
D09 = "650f0ef914d13ea4ec2b2e732b76a257b9189105067e10a6643d9e1ca6d40a0b"
D10 = "23e910a1b3b149f7d304d6ba2a00b00b043647bf21c583cef562de683554bc38"
DG2 = "89f5e2cdc44535e836cab00b8eaf804e8d41df167923f87b7b69bcb096a65c1b"


def run_06():
    return L.load_jurisdictions(F.jurisdictions())


def run_07():
    frozen = L.freeze_lgd(F.lgd_snapshot(), F.lgd_changes())
    return {"frozen": frozen, "old_after": L.resolve_local(frozen, "Oldpur Nagar Panchayat", "2025-05-10"),
            "new_after": L.resolve_local(frozen, "Newpur Nagar Panchayat", "2025-05-10"),
            "active_today": L.active_count(frozen, "2026-12-01")}


def run_08(rosters=None):
    bodies, edges, notices = F.tn_utility()
    org = L.reorganise(bodies, edges)
    return {"union": L.union_rosters(rosters or F.tn_rosters(), F.TN_EXCLUSIONS),
            "owners": L.notice_owners(notices), "dist_2009": L.holder_on(org, "dist", "2009-06-01")}


def run_09(links=None):
    return L.local_register(F.local_rows(), links or F.local_links(), F.local_routes())


def run_10(bodies=None, edges=None):
    fb, fe, notices = F.split_authority()
    org = L.reorganise(bodies or fb, edges or fe)
    return {"z1": L.holder_on(org, "Z1", "2026-04-15"), "z2": L.holder_on(org, "Z2", "2026-04-15"),
            "z1_before": L.holder_on(org, "Z1", "2026-03-15"), "owners": L.notice_owners(notices)}


class TestB01_06(B01Case):
    """B01.06 One edition of text codes reconciles to 28 states and eight UTs with no duplicate code."""

    def test_a_original(self):
        out = run_06()
        self.assertEqual(out["counts"], {"State": 28, "UT": 8})
        self.assertEqual(out["codes"]["State"][0], "01")
        self.assertEqual(len(set(out["codes"]["State"]) | set(out["codes"]["UT"])), 36)
        numeric = F.jurisdictions()
        numeric["rows"][0]["code"] = 1
        with self.assertRaises(Rejected) as caught:
            L.load_jurisdictions(numeric)
        self.assertEqual(caught.exception.detail["reasons"], ["code-not-text"])
        self.assertEqual(digest(out), D06)

    def test_b_changed(self):
        ledger = self.ledger()
        self.assertEqual(ledger.put("jurisdictions", run_06()), "written")
        receipt = ledger.bytes()
        edition = F.jurisdictions()
        ladakh = next(r for r in edition["rows"] if r["name"] == "Ladakh")
        telangana = next(r for r in edition["rows"] if r["name"] == "Telangana")
        telangana.update(type="UT", code=ladakh["code"])
        with self.assertRaises(Rejected) as caught:
            L.load_jurisdictions(edition)
        detail = caught.exception.detail
        self.assertEqual((caught.exception.reason, detail["reasons"]), ("duplicate-code", ["duplicate-code", "type-count"]))
        self.assertEqual((detail["rows"], detail["counts"], detail["duplicates"]),
                         (36, {"State": 27, "UT": 9}, [ladakh["code"]]))
        self.assertEqual(ledger.bytes(), receipt)
        self.assertEqual(run_06()["codes"]["UT"], ["29", "30", "31", "32", "33", "34", "35", "36"])

    def test_a_replay(self):
        self.assert_replay("jurisdictions", run_06, D06)


class TestB01_07(B01Case):
    """B01.07 A renamed local body keeps one code across dated names and is counted once."""

    def test_a_original(self):
        out = run_07()
        self.assertEqual(out["old_after"], {"codes": ["LB-2001"], "status": "retired-name"})
        self.assertEqual(out["new_after"], {"codes": ["LB-2001"], "status": "name-at-date"})
        self.assertEqual(out["active_today"], 4)
        self.assertEqual(out["frozen"]["entities"]["LB-2001"]["names"][0]["to"], "2025-04-01")
        self.assertEqual(digest(out), D07)

    def test_b_changed(self):
        original = run_07()
        frozen = original["frozen"]
        backdated = L.resolve_local(frozen, "Oldpur Nagar Panchayat", "2025-03-31")
        self.assertEqual(backdated, {"codes": ["LB-2001"], "status": "name-at-date"})
        self.assertEqual(L.resolve_local(frozen, "Oldpur Nagar Panchayat", "2025-04-01"),
                         {"codes": ["LB-2001"], "status": "retired-name"})
        self.assertEqual(L.resolve_local(frozen, "Newpur Nagar Panchayat", "2025-03-31"),
                         {"codes": [], "status": "unknown"})
        self.assertEqual(L.active_count(frozen, "2026-12-01"), 4)
        self.assertEqual(L.active_count(frozen, "2023-12-31"), 5)
        self.assertEqual(L.resolve_local(frozen, "Riverton Municipality", "2025-03-31"),
                         {"codes": ["LB-2002"], "status": "name-at-date"})
        self.assertEqual(frozen["digest"], run_07()["frozen"]["digest"])

    def test_a_replay(self):
        self.assert_replay("lgd-2026-12-01", run_07, D07)


class TestB01_08(B01Case):
    """B01.08 (Tamil Nadu, Wave 14) A corporation missing from the department list stays visible; acronyms never merge."""

    def test_a_original(self):
        out = run_08()
        union = out["union"]
        self.assertEqual(sorted(union["entities"]),
                         ["TN-B-WATER", "TN-C-DIST", "TN-C-GEN", "TN-D-ENERGY", "TN-D-TRANSPORT"])
        self.assertEqual(union["entities"]["TN-C-DIST"]["origins"], ["enterprises"])
        self.assertEqual(union["entities"]["TN-C-GEN"]["origins"], ["departments", "enterprises"])
        self.assertEqual(union["gaps"], [{"entity_id": "TN-C-DIST", "gap": "missing-from-departments"}])
        self.assertEqual([e["entity_id"] for e in union["excluded"]], ["TN-B-METRO"])
        self.assertEqual(union["unverified"], [{"roster": "departments", "name": "Synthetic Fisheries Cell"}])
        self.assertEqual(out["owners"]["TN-U-OLD"], ["TN-N-2009", "TN-N-2010"])
        self.assertEqual(out["dist_2009"], {"body_id": "TN-U-OLD", "status": "active"})
        self.assertEqual(digest(out), D08)

    def test_b_changed(self):
        original = run_08()
        rosters = F.tn_rosters()
        rosters[2]["rows"].append(dict(F.SAME_ACRONYM_BOARD))
        out = run_08(rosters)
        union = out["union"]
        self.assertEqual(len(union["entities"]), 6)
        self.assertEqual(union["acronym_clashes"], {"sed": ["TN-B-SED", "TN-D-ENERGY"]})
        self.assertEqual(union["entities"]["TN-B-SED"]["origins"], ["boards"])
        self.assertEqual(union["entities"]["TN-D-ENERGY"], original["union"]["entities"]["TN-D-ENERGY"])
        self.assertEqual(union["gaps"], original["union"]["gaps"])
        self.assertEqual(union["excluded"], original["union"]["excluded"])
        self.assertEqual(out["owners"], original["owners"])

    def test_a_replay(self):
        self.assert_replay("tn-rosters", run_08, D08)


class TestB01_09(B01Case):
    """B01.09 An unmatched panchayat stays on the local register although its district publishes for it."""

    def test_a_original(self):
        out = run_09()
        self.assertEqual(out["size"], 4)
        self.assertEqual({k: v["status"] for k, v in out["register"].items()},
                         {"D-101": "matched", "TC-201": "matched", "GP-301": "unmatched", "GP-302": "matched"})
        self.assertEqual(out["register"]["GP-301"]["published_via"], ["D-101"])
        self.assertEqual(out["register"]["GP-301"]["buyer_ids"], [])
        self.assertEqual(digest(out), D09)

    def test_b_changed(self):
        original = run_09()
        out = run_09([l for l in F.local_links() if l["lgd_code"] != "TC-201"])
        self.assertEqual((out["register"]["TC-201"]["status"], out["register"]["TC-201"]["published_via"]),
                         ("unmatched", ["D-101"]))
        self.assertEqual(out["size"], 4)
        self.assertEqual(out["register"]["D-101"], original["register"]["D-101"])
        self.assertEqual(out["register"]["GP-301"], original["register"]["GP-301"])
        self.assertEqual(out["by_level"]["urban"], {"matched": 0, "unmatched": 1, "ambiguous": 0})

    def test_a_replay(self):
        self.assert_replay("local-register-d101", run_09, D09)


class TestB01_10(B01Case):
    """B01.10 A split authority keeps its notices; each successor starts on its own effective date."""

    def test_a_original(self):
        out = run_10()
        self.assertEqual(out["z1"], {"body_id": "AUTH-S1", "status": "active"})
        self.assertEqual(out["z2"], {"body_id": "AUTH-S2", "status": "active"})
        self.assertEqual(out["z1_before"], {"body_id": "AUTH-P", "status": "active"})
        self.assertEqual(out["owners"]["AUTH-P"], ["N-P-2025", "N-P-2026"])
        self.assertEqual(digest(out), D10)

    def test_b_changed(self):
        original = run_10()
        bodies, edges, _ = F.split_authority()
        bodies[2]["start"] = "2026-05-01"
        edges[1]["effective"] = "2026-05-01"
        out = run_10(bodies, edges)
        self.assertEqual(out["z2"], {"body_id": None, "status": "unassigned-interval", "candidates": []})
        self.assertEqual(out["z1"], original["z1"])
        self.assertEqual(out["owners"], original["owners"])
        org = L.reorganise(bodies, edges)
        self.assertEqual(L.holder_on(org, "Z2", "2026-05-02")["body_id"], "AUTH-S2")
        edges[1]["effective"] = "2026-04-01"
        with self.assertRaises(Rejected) as caught:
            L.reorganise(bodies, edges)
        self.assertEqual(caught.exception.reason, "successor-start-mismatch")

    def test_a_replay(self):
        self.assert_replay("split-auth-p", run_10, D10)


class TestGroupB01_2(B01Case):
    """B01-2 A state portal listing never stands in for local evidence of each local authority."""

    def scenario(self):
        register = run_09()
        on_state_portal = {"D-101", "TC-201", "GP-301"}
        local_checks = {"D-101": "district board check (synthetic)"}
        out = L.local_evidence(register, on_state_portal, local_checks)
        return dict(out, active_local=L.active_count(run_07()["frozen"], "2026-12-01"))

    def test_group_check(self):
        out = self.scenario()
        self.assertEqual(out["open"], ["GP-301", "GP-302", "TC-201"])
        self.assertEqual(out["state_portal_only"], ["GP-301", "TC-201"])
        self.assertEqual(out["bodies"]["D-101"]["status"], "evidenced")
        self.assertEqual(out["active_local"], 4)
        self.assert_replay("group-b01-2", self.scenario, DG2)
