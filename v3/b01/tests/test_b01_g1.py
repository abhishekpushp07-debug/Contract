"""B01 group 1 (national baseline): A, B and A-prime runs on synthetic Cabinet, office, body and buyer fixtures."""
import copy

from v3.b01 import fixtures as F
from v3.b01 import national as N
from v3.b01.common import Rejected, digest
from v3.b01.tests.base import B01Case

D01 = "2161bd933da11db681754e9708e484da7d0332fb398bc08522cac8d731991a2d"
D02 = "1a543cf0caa888a443d6a392cb8c398e2b9dce05f015b9acf3dc48444b4883f6"
D03 = "ecfa4d70f2f23b2fd65dd8374531662e1f4c0b29c8bc1bc35780db7fc45650f5"
D04 = "052a32aa503aaddcbbecf1e79b712ee567c7eaf30bd98abf6e3e14db48e75a30"
D05 = "5b77a8c1c6def936d3c36315f6a2a01fa1464e31b244101b606b75ae94d54728"
DG1 = "1ee55a8d2b329db7caa94a5cfdb54eb1fe4fc6c687da90556defdc6fe4344089"


def run_01():
    index = N.freeze_cabinet_index(F.cabinet_scan(), F.cabinet_amendments())
    return {"index": index, "listing": N.roster_listing(index, F.host_listings(), "2026-04-01")}


def run_02():
    return N.trace_offices(F.offices(), F.office_routes(), F.office_notices())


def run_03():
    return N.enumerate_bodies(F.body_registry(), F.body_directories(), F.body_profiles())


def run_04():
    return N.attribute_invitations(F.institute_nits(), F.ministry_copies())


def run_05(entities=None):
    buyers = N.allocate_ids(entities or F.telangana_entities())
    return {"buyers": buyers, "notices": {k: N.resolve_name(buyers, n) for k, n in F.telangana_notices().items()}}


class TestB01_01(B01Case):
    """B01.01 A ministry on two hosts is one numbered entry; overlapping parent ministries fail closed."""

    def test_a_original(self):
        out = run_01()
        index = out["index"]
        self.assertEqual(index["entry_count"], 94)
        self.assertEqual([e["no"] for e in index["entries"]], list(range(1, 95)))
        self.assertEqual(len({e["legal_id"] for e in index["entries"]}), 94)
        self.assertEqual(N.parent_on(index, 17, "2026-02-01"), "MIN-06")
        self.assertEqual(N.parent_on(index, 17, "2026-04-01"), "MIN-07")
        self.assertEqual(out["listing"], {"entries": 2, "hosts": {17: ["cppp.invalid", "gem.invalid"],
                                                                   18: ["cppp.invalid"]}, "unmatched": ["L4"]})
        self.assertEqual(digest(out), D01)

    def test_b_changed(self):
        ledger = self.ledger()
        original = run_01()
        self.assertEqual(ledger.put("cabinet-2026-01-15", original["index"]), "written")
        receipt = ledger.bytes()
        with self.assertRaises(Rejected) as caught:
            N.freeze_cabinet_index(F.cabinet_scan(), F.cabinet_amendments() + [F.OVERLAPPING_ORDER])
        self.assertEqual(caught.exception.reason, "overlapping-parent")
        self.assertEqual(caught.exception.detail, {"no": 17, "orders": ["AMD-2026-02", "AMD-2026-01"]})
        dropped = copy.deepcopy(F.cabinet_scan())
        dropped["entries"].pop(40)
        with self.assertRaises(Rejected) as short:
            N.freeze_cabinet_index(dropped, [])
        self.assertEqual((short.exception.reason, short.exception.detail["missing"]), ("entry-numbers", [41]))
        self.assertEqual(ledger.bytes(), receipt)
        self.assertEqual(len(ledger.rows()), 1)
        self.assertEqual(N.parent_on(original["index"], 18, "2026-04-01"), "MIN-06")
        self.assertEqual(original["listing"]["entries"], 2)

    def test_a_replay(self):
        again = self.assert_replay("cabinet-2026-01-15", run_01, D01)
        self.assertEqual(again["listing"]["hosts"][17], ["cppp.invalid", "gem.invalid"])


class TestB01_02(B01Case):
    """B01.02 Two divisions sharing a portal stay separately traceable through the dated route table."""

    def test_a_original(self):
        out = run_02()
        self.assertEqual(out["notices"]["N1"]["office_id"], "OFF-M06-D1")
        self.assertEqual(out["notices"]["N2"]["office_id"], "OFF-M06-D2")
        self.assertEqual(out["notices"]["N3"], {"office_id": None, "status": "unresolved", "reason": "no-route"})
        self.assertEqual(out["offices"]["OFF-M06-D1"]["office"]["ministry"],
                         out["offices"]["OFF-M06-D2"]["office"]["ministry"])
        self.assertEqual(out["traced_offices"], ["OFF-M06-D1", "OFF-M06-D2", "OFF-M08-D1"])
        self.assertEqual(digest(out), D02)

    def test_b_changed(self):
        original = run_02()
        routes = F.office_routes()
        routes[0]["to"] = "2026-06-01"
        routes.append({"office_id": "OFF-M06-D1", "portal_id": "gem", "account": "m06-d1-gem", "from": "2026-06-01"})
        notices = F.office_notices() + [
            {"notice_id": "N5", "portal_id": "gem", "account": "m06-d1-gem", "date": "2026-06-10"},
            {"notice_id": "N6", "portal_id": "cppp", "account": "m06-d1", "date": "2026-06-15"}]
        moved = N.trace_offices(F.offices(), routes, notices)
        self.assertEqual(moved["offices"]["OFF-M06-D1"]["notices"], ["N1", "N5"])
        self.assertEqual(moved["notices"]["N6"], {"office_id": None, "status": "unresolved", "reason": "no-route"})
        self.assertEqual(moved["offices"]["OFF-M06-D2"], original["offices"]["OFF-M06-D2"])
        self.assertEqual(moved["offices"]["OFF-M06-D2"]["notices"], ["N2"])

    def test_a_replay(self):
        self.assert_replay("offices-p4", run_02, D02)


class TestB01_03(B01Case):
    """B01.03 Each statutory or autonomous body is cited from a directory or carries an explicit identity gap."""

    def test_a_original(self):
        out = run_03()
        status = {k: (v["status"], v["gap"]) for k, v in out["bodies"].items()}
        self.assertEqual(status, {"SB-01": ("cited", None), "SB-02": ("cited", None),
                                  "SB-03": ("identity-gap", "no-legal-basis"),
                                  "SB-04": ("identity-gap", "unregistered-profile")})
        self.assertEqual(out["bodies"]["SB-02"]["citation"]["entry"], "4.2")
        self.assertEqual([u["name"] for u in out["unmatched"]], ["Synthetic Heritage Trust"])
        self.assertEqual(out["violations"], [])
        self.assertEqual(digest(out), D03)

    def test_b_changed(self):
        original = run_03()
        directories = F.body_directories()
        directories[0]["entries"] = [e for e in directories[0]["entries"] if e["entry"] != "4.2"]
        out = N.enumerate_bodies(F.body_registry(), directories, F.body_profiles())
        body = out["bodies"]["SB-02"]
        self.assertEqual((body["status"], body["gap"], body["citation"], body["profiles"]),
                         ("identity-gap", "no-directory-citation", None, ["P-cppp-11"]))
        self.assertEqual(len(out["bodies"]), 4)
        self.assertEqual(out["counts"], {"cited": 1, "gaps": 3})
        self.assertEqual(out["bodies"]["SB-01"], original["bodies"]["SB-01"])
        self.assertEqual(out["violations"], [])

    def test_a_replay(self):
        self.assert_replay("bodies-min06-min08", run_03, D03)


class TestB01_04(B01Case):
    """B01.04 An institute keeps its own invitations when its funding ministry republishes them."""

    def test_a_original(self):
        out = run_04()
        self.assertEqual(out["owners"], {"INST-IX": ["IX/ENG/2026/04"], "INST-IY": ["IY/EST/2026/09"]})
        self.assertEqual(out["invitations"]["IX/ENG/2026/04"]["citations"], ["NIT-IX-04", "CP-ED-1"])
        self.assertEqual(out["unattached"], [{"copy_id": "CP-ED-2", "reason": "signatory-differs"}])
        self.assertNotIn("MIN-ED", out["owners"])
        self.assertEqual(digest(out), D04)

    def test_b_changed(self):
        original = run_04()
        copies = F.ministry_copies()
        copies[0]["funding_ministry"] = "MIN-HEALTH"
        out = N.attribute_invitations(F.institute_nits(), copies)
        inv = out["invitations"]["IX/ENG/2026/04"]
        self.assertEqual((inv["owner"], inv["citations"]), ("INST-IX", ["NIT-IX-04", "CP-ED-1"]))
        self.assertEqual(inv["copies"][0]["funding_ministry"], "MIN-HEALTH")
        self.assertEqual(out["owners"], original["owners"])
        self.assertEqual(out["invitations"]["IY/EST/2026/09"], original["invitations"]["IY/EST/2026/09"])

    def test_a_replay(self):
        self.assert_replay("institutes", run_04, D04)


class TestB01_05(B01Case):
    """B01.05 (Telangana, Wave 14) A renamed buyer keeps one ID; a reused retired name never resolves silently."""

    def test_a_original(self):
        out = run_05()
        a_id = N.buyer_id("TG-LEGAL-0001")
        self.assertEqual(sorted(out["buyers"]), sorted([a_id, N.buyer_id("TG-LEGAL-OP")]))
        self.assertEqual(out["notices"]["old"]["buyer_id"], a_id)
        self.assertEqual(out["notices"]["renamed"]["buyer_id"], a_id)
        self.assertEqual(out["notices"]["operator"]["reason"], "unknown-name")
        self.assertEqual(out["notices"]["spelling"]["reason"], "unknown-name")
        self.assertEqual(out["notices"]["later"], {"buyer_id": None, "status": "unresolved",
                                                   "reason": "retired-name", "candidates": [a_id]})
        self.assertEqual(digest(out), D05)

    def test_b_changed(self):
        original = run_05()
        a_id, b_id = N.buyer_id("TG-LEGAL-0001"), N.buyer_id("TG-LEGAL-0099")
        out = run_05(F.telangana_entities() + [F.REUSED_NAME_BODY])
        self.assertEqual(out["notices"]["old"]["buyer_id"], a_id)
        self.assertEqual(out["notices"]["later"], {"buyer_id": None, "status": "unresolved",
                                                   "reason": "reused-name", "candidates": sorted([a_id, b_id])})
        proved = N.resolve_name(out["buyers"], dict(F.telangana_notices()["later"], legal_key="TG-LEGAL-0099"))
        self.assertEqual(proved["buyer_id"], b_id)
        self.assertEqual(out["buyers"][a_id], original["buyers"][a_id])
        self.assertEqual(out["notices"]["renamed"], original["notices"]["renamed"])
        self.assertEqual(len(out["buyers"]), 3)

    def test_a_replay(self):
        again = self.assert_replay("tg-buyers", run_05, D05)
        self.assertEqual(len(again["buyers"]), 2)


class TestGroupB01_1(B01Case):
    """B01-1 An organisation on two portals counts once as a buyer across the group 1 controls."""

    def scenario(self):
        index = N.freeze_cabinet_index(F.cabinet_scan(), F.cabinet_amendments())
        by_legal = {e["legal_id"]: e["legal_id"] for e in index["entries"]}
        tg = run_05()
        inst = run_04()
        notes = F.telangana_notices()
        pubs = [{"pub_id": item["listing_id"], "portal": item["host"], "buyer_id": by_legal.get(item["legal_id"])}
                for item in F.host_listings() if item["legal_id"] == "LA-017"]
        pubs += [{"pub_id": "TG-1", "portal": "tg-state.invalid", "buyer_id": tg["notices"]["old"]["buyer_id"]},
                 {"pub_id": "TG-2", "portal": "gem.invalid", "buyer_id": tg["notices"]["renamed"]["buyer_id"]},
                 {"pub_id": "TG-3", "portal": "gem.invalid",
                  "buyer_id": N.resolve_name(tg["buyers"], notes["later"])["buyer_id"]}]
        owner = inst["invitations"]["IX/ENG/2026/04"]["owner"]
        pubs += [{"pub_id": cid, "portal": portal, "buyer_id": owner}
                 for cid, portal in (("NIT-IX-04", "inst-x.invalid"), ("CP-ED-1", "min-ed.invalid"))]
        return N.count_buyers(pubs)

    def test_group_check(self):
        out = self.scenario()
        self.assertEqual(out["buyers"], 3)
        self.assertEqual(out["publications"], 7)
        self.assertEqual(out["unresolved"], ["TG-3"])
        self.assertTrue(all(len(p) == 2 for p in out["portals"].values()))
        self.assert_replay("group-b01-1", self.scenario, DG1)
