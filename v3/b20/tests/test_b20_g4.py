"""B20 group 4 (Chhattisgarh): A, B and A-prime runs on synthetic pages, schedules, rosters, reposts and amendments."""
from v3.b20 import chhattisgarh as C
from v3.b20 import fixtures as F
from v3.b20.common import digest, review_record
from v3.b20.tests.base import B20Case

D16 = "5c9720b6f78d66d0f69eb38d5eb8f737faa53e888a762b647f7be1d11e35b42b"
D17 = "09e0a78d173ce27c08f2e33a568e1abbadd227b0ba2561977a366bc9e6deb26a"
D18 = "666c5f28854df35b6758267e004ab7d2762e512ebe7d60e8be0477ac7015fab5"
D19 = "f4211d21bfe4a83ba3ef9d0671d158c5a515f3bea1a8461fddf3c684c3535ab6"
D20 = "38a79ac7a75f22dedd942c80cef37f9dca7460067036bbd21337b621bb4a2067"
DG4 = "4538e48682696256e2451702ab5b0176b3ebf90b71710017778bd0b08e11eccc"
AS_OF = "2026-12-08"
MUNI = "NPNB/PWD/2026/112|commissioner municipal corporation bilaspur"
COLL = "COL/BSP/2026/45|collector bilaspur"


def run_16(xlsx_login=False):
    return C.access_formats(F.cg_pages(), F.cg_files(xlsx_login))


def run_17(value="₹ 3,45,67,890"):
    return C.works_schedule(F.cg_packages(value))


def run_18(central=False):
    return C.state_rosters(F.cg_bodies(central), AS_OF)


def run_19(posted="2026-12-01"):
    return C.link_copies(F.cg_notices(posted), F.CG_OFFICES)


def run_20(suppress=None):
    return C.amendment_route(F.CG_BUYER_BOARD, F.cg_state_changes(suppress), F.CG_STATE_INVITATIONS,
                             "2026-12-01", "2026-12-10")


def run_g4():
    out = C.classify_buyers(F.CG_TENDERS, F.cg_bodies(True), AS_OF)
    repost = C.link_copies([{"ref": "COAL/KRB/2026/19", "signing_office": "General Manager, Central Coal Operator",
                             "host": "district-site", "posted": "2026-12-05"}],
                           {"general manager central coal operator": "CENTRAL-COAL-OP"})
    return {"buyers": out["tenders"], "roster": out["roster"],
            "repost_buyer": repost["COAL/KRB/2026/19|general manager central coal operator"]["buyer"]}


class TestB20_16(B20Case):
    """B20.16 A host redirect and a login page establish neither listing access nor a download format."""

    def test_a_original(self):
        out = run_16()
        self.assertEqual(out["redirects"]["https://cg-synth.invalid/"], "https://eproc.cg-synth.invalid/login")
        self.assertEqual([p["kind"] for p in out["pages"]], ["login", "login"])
        self.assertEqual(out["listing_access"], "not-established")
        self.assertEqual(out["formats"], {"pdf": "established", "xlsx": "established"})
        self.assertEqual(digest(out), D16)

    def test_b_changed(self):
        original = run_16()
        out = run_16(xlsx_login=True)
        self.assertEqual(out["files"]["https://eproc.cg-synth.invalid/docs/BOQ-311.xlsx"],
                         {"extension": "xlsx", "signature": "html-login", "match": False})
        self.assertEqual(out["formats"], {"pdf": "established", "xlsx": "not-established"})
        self.assertEqual(out["files"]["https://eproc.cg-synth.invalid/docs/NIT-311.pdf"],
                         original["files"]["https://eproc.cg-synth.invalid/docs/NIT-311.pdf"])
        self.assertEqual((out["listing_access"], out["redirects"]), (original["listing_access"], original["redirects"]))
        listing = C.access_formats([dict(F.cg_pages()[1], body=F.LISTING_HTML.encode())], [])
        self.assertEqual(listing["listing_access"], "established")

    def test_a_replay(self):
        again = self.assert_replay("b20-16", run_16, D16, between=lambda: run_16(xlsx_login=True))
        self.assertEqual(again["listing_access"], "not-established")


class TestB20_17(B20Case):
    """B20.17 The works schedule fixes division, package and value; the portal summary only confirms."""

    def test_a_original(self):
        out = run_17()
        rpr = out["CG-PWD-RPR-2026-14"]
        self.assertEqual((rpr["value_rupees"], rpr["page"], rpr["fields"]),
                         ("34567890", 3, {"division": "confirmed", "package": "confirmed", "value": "confirmed"}))
        self.assertEqual(out["CG-PWD-DRG-2026-03"]["value_rupees"], "12000000")
        self.assertEqual(digest(out), D17)

    def test_b_changed(self):
        original = run_17()
        out = run_17("₹ 3,45,62,890")
        rpr = out["CG-PWD-RPR-2026-14"]
        self.assertEqual((rpr["value_rupees"], rpr["portal_value_rupees"]), ("34567890", "34562890"))
        self.assertEqual(rpr["fields"], {"division": "confirmed", "package": "confirmed", "value": "portal-differs"})
        self.assertEqual(rpr["division"], original["CG-PWD-RPR-2026-14"]["division"])
        self.assertEqual(out["CG-PWD-DRG-2026-03"], original["CG-PWD-DRG-2026-03"])

    def test_a_replay(self):
        again = self.assert_replay("b20-17", run_17, D17, between=lambda: run_17("\u20b9 3,45,62,890"))
        self.assertEqual(again["CG-PWD-RPR-2026-14"]["value_rupees"], "34567890")


class TestB20_18(B20Case):
    """B20.18 State mineral and electricity rosters exclude a central operator with a local mine site."""

    def test_a_original(self):
        out = run_18()
        self.assertEqual(out["rosters"], {"electricity": ["CG-POWER-DIST", "CG-POWER-GEN"],
                                          "mineral": ["CG-MINERAL-CORP"]})
        self.assertEqual(out["excluded"], [{"id": "CG-STONE-COOP", "reason": "no-dated-ownership-evidence",
                                            "site": "CG"}])
        self.assertEqual(digest(out), D18)

    def test_b_changed(self):
        original = run_18()
        out = run_18(central=True)
        self.assertEqual(out["rosters"], original["rosters"])
        self.assertEqual(out["excluded"][0], {"id": "CENTRAL-COAL-OP", "reason": "controller-central", "site": "CG"})
        self.assertEqual(out["excluded"][1], original["excluded"][0])

    def test_a_replay(self):
        again = self.assert_replay("b20-18", run_18, D18, between=lambda: run_18(central=True))
        self.assertNotIn("CENTRAL-COAL-OP", again["rosters"]["mineral"])


class TestB20_19(B20Case):
    """B20.19 A district repost keeps the municipality as buyer and each host's posting date."""

    def test_a_original(self):
        out = run_19()
        self.assertEqual(out[MUNI], {"ref": "NPNB/PWD/2026/112", "buyer": "Municipal Corporation Bilaspur",
                                     "publications": [{"host": "district-site", "posted": "2026-12-01"},
                                                      {"host": "municipal-site", "posted": "2026-12-01"}]})
        self.assertEqual(out[COLL]["buyer"], "Collector Bilaspur")
        self.assertEqual(digest(out), D19)

    def test_b_changed(self):
        original = run_19()
        out = run_19("2026-12-03")
        self.assertEqual(out[MUNI]["buyer"], "Municipal Corporation Bilaspur")
        self.assertEqual(out[MUNI]["publications"], [{"host": "municipal-site", "posted": "2026-12-01"},
                                                     {"host": "district-site", "posted": "2026-12-03"}])
        self.assertEqual(out[COLL], original[COLL])
        self.assertEqual(len(out), 2)

    def test_a_replay(self):
        again = self.assert_replay("b20-19", run_19, D19, between=lambda: run_19("2026-12-03"))
        self.assertEqual(len(again[MUNI]["publications"]), 2)


class TestB20_20(B20Case):
    """B20.20 A buyer amendment missing from the state change list exposes a state route gap."""

    def test_a_original(self):
        out = run_20()
        self.assertEqual(out, {"window": ["2026-12-01", "2026-12-10"],
                               "matched": ["CGBUYER/AMD/2026/01", "CGBUYER/AMD/2026/02"], "gaps": [],
                               "state_route_complete": True})
        self.assertEqual(digest(out), D20)

    def test_b_changed(self):
        out = run_20("CGBUYER/AMD/2026/02")
        self.assertEqual(out["gaps"], [{"amendment": "CGBUYER/AMD/2026/02", "invitation": "CG-T-317",
                                        "date": "2026-12-06", "kind": "state-route-gap"}])
        self.assertEqual((out["matched"], out["state_route_complete"]), (["CGBUYER/AMD/2026/01"], False))
        hidden = C.amendment_route(F.CG_BUYER_BOARD, F.cg_state_changes("CGBUYER/AMD/2026/02"), ["CG-T-311"],
                                   "2026-12-01", "2026-12-10")
        self.assertEqual(hidden["gaps"][0]["kind"], "invitation-missing")

    def test_a_replay(self):
        again = self.assert_replay("b20-20", run_20, D20, between=lambda: run_20("CGBUYER/AMD/2026/02"))
        self.assertTrue(again["state_route_complete"])


class TestGroupB20_4(B20Case):
    """B20-4 A mine location must not change a central issuer into a state buyer."""

    def test_group_check(self):
        out = run_g4()
        self.assertEqual(out["buyers"]["CG-TN-02"], {"buyer": "CENTRAL-COAL-OP", "level": "central",
                                                     "worksite_state": "CG", "on_state_roster": False})
        self.assertEqual(out["buyers"]["CG-TN-01"]["level"], "state")
        self.assertNotIn("CENTRAL-COAL-OP", out["roster"]["mineral"])
        self.assertEqual(out["repost_buyer"], "CENTRAL-COAL-OP")
        record = review_record("B20-4", out, run_g4())
        self.assertEqual((record["diff"], record["review"]), ([], "pending-private-review"))
        ledger = self.ledger()
        self.assertEqual(ledger.put("b20-g4", record), "written")
        self.assertEqual(ledger.put("b20-g4", review_record("B20-4", out, run_g4())), "duplicate")
        self.assertEqual(digest(out), DG4)
