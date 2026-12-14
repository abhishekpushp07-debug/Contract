"""B13 group 2 (UP eTender organisations): A, B and A-prime runs on synthetic views, EOIs, GeM bids and listings."""
from v3.b13 import etender as E
from v3.b13 import fixtures as F
from v3.b13.common import digest
from v3.b13.tests.base import B13Case

D06 = "105b3a3d8a757c341887c1e6764bd8cb63bb48dfbc76701aa37a2ee39489a505"
D07 = "004fc84bf711f9b6e6d47aae54a50507eff1d1c83ccd7ad5f766aa530872fe43"
D08 = "4f7fd6219c691d76a850ba7ce5df2a6677fbf89fdb9fc6f78bdd5b8bf671e045"
D09 = "1dbe6dc81558bd5db9b47e6de688e3ab94805e3dfd49744feff01329aafe56f6"
D10 = "aadcfab5f8bec445961a208f8e47901ca10f004ef6e24688969a06fca1e25dbc"
DG2 = "f926d1e1b7d01d84a7c0509447712c7f2491403c3af24ac3d5f6574eba0f445e"
ORGS = {"SYN Public Works Department": 12, "SYN UP Jal Nigam": 4, "SYN UPEIDA": 0,
        "SYN Irrigation and Water Resources": 7}


def run_06(kind="ok"):
    return E.read_org_view(F.org_page(kind), F.ORG_HEADERS)


def run_07(replaced=False):
    return E.link_homepage_pdfs(F.HOMEPAGE_LINKS, F.eoi_extracts(replaced), F.ETENDER_RECORDS)


def run_08(clear_org=False, docs=None):
    return E.join_gem(docs or F.davos_docs(clear_org), F.GEM_RECORDS)


def run_09(moved=False):
    return [E.route_referral(item, F.ISSUERS) for item in F.referrals(moved)]


def run_10(central_in_lucknow=False):
    return E.ownership(F.listings(central_in_lucknow), F.PO_ROSTER)


def run_g2():
    """B13-2 A clean view, then a stale 200 page, then a renamed-header page, against one register."""
    first = E.refresh_organisations({"records": {}, "gaps": []}, run_06("ok"), "2026-12-13T10:00")
    stale = E.refresh_organisations(first, run_06("stale"), "2026-12-14T10:00")
    return E.refresh_organisations(stale, run_06("renamed"), "2026-12-14T11:00")


class TestB13_06(B13Case):
    """B13.06 An expiry page returned with status 200 cannot pass as a zero organisation count."""

    def test_a_original(self):
        out = run_06()
        self.assertEqual((out["state"], out["count"], out["organisations"]), ("listed", 4, ORGS))
        self.assertEqual(run_06("empty"), {"state": "verified-empty", "status": 200, "count": 0, "organisations": {}})
        self.assertEqual(run_06("renamed")["state"], "unexpected-headers")
        self.assertEqual(digest(out), D06)

    def test_b_changed(self):
        out = run_06("stale")
        self.assertEqual(out, {"state": "stale-session", "status": 200, "count": None, "organisations": None})
        self.assertNotEqual(out["count"], 0)
        unknown = run_06("stale-unknown-wording")
        self.assertEqual((unknown["state"], unknown["count"]), ("unconfirmed-empty", None))
        self.assertEqual(run_06("empty")["count"], 0)
        self.assertEqual(run_06()["organisations"], ORGS)

    def test_a_replay(self):
        again = self.assert_replay("b13-06", run_06, D06)
        self.assertEqual(again["count"], 4)


class TestB13_07(B13Case):
    """B13.07 The homepage PDF links to the official record only when issuer, scope and reference all agree."""

    def test_a_original(self):
        out = run_07()
        self.assertEqual(out["H1"], {"state": "linked", "pdf": "https://upeida.invalid/upload/eoi-vindhya.pdf",
                                     "tender_id": "2026_SYN_UPEIDA_640001_1", "mismatch": []})
        self.assertEqual((out["H2"]["state"], out["H2"]["tender_id"]), ("linked", "2026_SYN_UPEIDA_640002_1"))
        self.assertEqual(digest(out), D07)

    def test_b_changed(self):
        original = run_07()
        out = run_07(replaced=True)
        self.assertEqual(out["H1"], {"state": "held", "pdf": "https://upeida.invalid/upload/eoi-vindhya.pdf",
                                     "tender_id": None, "closest": "2026_SYN_UPEIDA_640001_1",
                                     "mismatch": ["scope", "reference"]})
        self.assertEqual(out["H2"], original["H2"])

    def test_a_replay(self):
        again = self.assert_replay("b13-07", run_07, D07)
        self.assertEqual(again["H1"]["state"], "linked")


class TestB13_08(B13Case):
    """B13.08 The Davos RFP joins GEM/2026/B/8355364 by bid ID even when its organisation field is blank."""

    def test_a_original(self):
        out = run_08()
        self.assertEqual(out["UP08-p1"], {"state": "matched", "bid_id": F.DAVOS_BID,
                                          "checks": {"organisation": "confirmed", "office": "confirmed"},
                                          "office": "SYN Invest UP, Lucknow"})
        conflict = F.davos_docs()
        conflict[0]["office"] = "SYN Invest UP, Noida"
        self.assertEqual(run_08(docs=conflict)["UP08-p1"]["state"], "held")
        self.assertEqual(digest(out), D08)

    def test_b_changed(self):
        original = run_08()
        out = run_08(clear_org=True)
        self.assertEqual((out["UP08-p1"]["state"], out["UP08-p1"]["bid_id"]), ("matched", F.DAVOS_BID))
        self.assertEqual(out["UP08-p1"]["checks"], {"organisation": "missing-in-document", "office": "confirmed"})
        self.assertEqual(out["UP08-annex"], original["UP08-annex"])

    def test_a_replay(self):
        again = self.assert_replay("b13-08", run_08, D08)
        self.assertEqual(again["UP08-p1"]["bid_id"], "GEM/2026/B/8355364")


class TestB13_09(B13Case):
    """B13.09 BDL 67145 is routed by its signed issuer and platform; the page that hosts the referral never decides scope."""

    def test_a_original(self):
        bdl, own = run_09()
        self.assertEqual((bdl["issuer"], bdl["issuer_kind"], bdl["platform"], bdl["scope"]),
                         ("SYN-BDL", "central-psu", "eprocure.invalid", "central-buyer"))
        self.assertEqual(bdl["referring_host"], "upeida.invalid")
        self.assertEqual((own["scope"], own["platform"]), ("up-state-buyer", "etender.up.invalid"))
        self.assertEqual(digest(run_09()), D09)

    def test_b_changed(self):
        original = run_09()
        bdl, own = run_09(moved=True)
        keep = ("issuer", "issuer_kind", "platform", "scope")
        self.assertEqual({k: bdl[k] for k in keep}, {k: original[0][k] for k in keep})
        self.assertEqual(bdl["referring_page"], "https://otherstate.invalid/referrals")
        self.assertEqual(own, original[1])

    def test_a_replay(self):
        again = self.assert_replay("b13-09", run_09, D09)
        self.assertEqual(again[0]["scope"], "central-buyer")


class TestB13_10(B13Case):
    """B13.10 Ownership comes from the dated purchasing-office roster; a Lucknow work site alone never makes a state buyer."""

    def test_a_original(self):
        out = run_10()
        self.assertEqual(out["by_owner"], {"central": ["CEN-1"], "unresolved": ["CEN-2"], "up-state": ["GEM-1", "ST-1"]})
        self.assertEqual((out["rows"]["CEN-2"]["delivery_district"], out["rows"]["CEN-2"]["owner"]),
                         ("Lucknow", "unresolved"))
        self.assertEqual(out["rows"]["ST-1"]["citation"], "SYN-PURCHASING-OFFICES-2026-12-01")
        self.assertEqual(digest(out), D10)

    def test_b_changed(self):
        original = run_10()
        out = run_10(central_in_lucknow=True)
        self.assertEqual(out["rows"]["CEN-1"], dict(original["rows"]["CEN-1"], delivery_district="Lucknow"))
        self.assertEqual(out["rows"]["CEN-1"]["owner"], "central")
        self.assertEqual(out["by_owner"], original["by_owner"])
        for key in ("ST-1", "GEM-1", "CEN-2"):
            self.assertEqual(out["rows"][key], original["rows"][key])

    def test_a_replay(self):
        again = self.assert_replay("b13-10", run_10, D10)
        self.assertEqual(again["rows"]["CEN-1"]["owner"], "central")


class TestGroupB13_2(B13Case):
    """B13-2 A stale or unreadable organisation view keeps every active record and logs a dated gap instead."""

    def test_group(self):
        out = run_g2()
        self.assertEqual({k: (v["state"], v["tenders"]) for k, v in out["records"].items()},
                         {k: ("active", n) for k, n in ORGS.items()})
        self.assertEqual([(g["at"], g["reason"], len(g["kept_active"])) for g in out["gaps"]],
                         [("2026-12-14T10:00", "stale-session", 4), ("2026-12-14T11:00", "unexpected-headers", 4)])
        self.assertFalse(out["applied"])
        unknown = E.refresh_organisations(out, run_06("stale-unknown-wording"), "2026-12-14T11:30")
        self.assertEqual((unknown["records"], unknown["gaps"][-1]["reason"]), (out["records"], "unconfirmed-empty"))
        fresh = E.refresh_organisations(out, run_06("changed"), "2026-12-14T12:00")
        self.assertEqual(fresh["records"]["SYN UP Jal Nigam"], {"state": "active", "tenders": 5,
                                                                "last_seen": "2026-12-14T12:00"})
        self.assertEqual(fresh["records"]["SYN UPEIDA"]["state"], "not-listed")
        self.assertEqual(len(fresh["records"]), 4)
        self.assertEqual(fresh["gaps"], out["gaps"])
        self.assert_replay("b13-g2", run_g2, DG2)
