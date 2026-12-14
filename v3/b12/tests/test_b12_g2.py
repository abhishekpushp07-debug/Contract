"""B12 group 2 (direct AP eProcurement): A, B and A-prime runs on synthetic route, listing and schedule captures."""
from v3.b12 import eproc as P
from v3.b12 import fixtures as F
from v3.b12.common import digest
from v3.b12.tests.base import B12Case

D06 = "440210455bfdc94f1fdc0ea2b63034f1e1f8b97198c0457b71d9ada912b84135"
D07 = "0d287988f70ec15520d46141cdea8b56e2ad95346f337df927d838dcf705e2ed"
D08 = "bce20427050911057bd9a8c11d8da583185ca4ddc8a7b843041437c434b4a2bf"
D09 = "a0bac1266c69282eb09f2dc82c0f24fc5af020e5ec975d5c338052bbf2ac971c"
D10 = "345e173f2d093f9f5b04f112d4e1c2e5a45d67fbf647fc1c786725be29016382"
DG2 = "d37e9a9905dfff28dc056b7956d0a7c2e9b88e2320efc24227b4b386d1fb3082"


def run_06(login=False):
    return {"listing": P.route_check(F.listing_response(login), F.eproc_terms(), F.AT_UTC),
            "export": P.route_check(F.EXPORT_RESPONSE, F.eproc_terms(), F.AT_UTC)}


def run_07(drop_last=False, independent=None):
    return P.compare_bounds(F.bound_captures(drop_last), independent or F.INDEPENDENT)


def run_08(same_label=False, rows=None):
    return P.index_notices(rows or F.portal_rows(same_label), F.SOURCE_FILES)


def run_09(download_end="14/12/2025 11:00 AM", drop_close=False, rows=None):
    return P.read_schedule(rows or F.schedule(download_end, drop_close))


def run_10(blank_second=False):
    return P.parse_listing(F.listing_rows(blank_second), F.LINKED)


def run_g2():
    start = {"rows": {}, "_gaps": []}
    first = P.collect(start, F.listing_response(), F.eproc_terms(), F.AT_UTC)
    handoff = P.collect(first["index"], F.listing_response(login=True), F.eproc_terms(), F.AT_UTC)
    again = P.collect(handoff["index"], F.listing_response(login=True), F.eproc_terms(), F.AT_UTC)
    export = P.collect(again["index"], F.EXPORT_RESPONSE, F.eproc_terms(), F.AT_UTC)
    return {"first": first["fresh"], "handoff": handoff["fresh"], "again": again["fresh"], "export": export["fresh"],
            "rows": sorted(export["index"]["rows"]), "gaps": export["index"]["_gaps"],
            "unchanged": first["index"]["rows"] == export["index"]["rows"]}


class TestB12_06(B12Case):
    """B12.06 A public list is a verified listing; a login handoff is an unverified route; usage is recorded apart."""

    def test_a_original(self):
        out = run_06()
        self.assertEqual((out["listing"]["access"], out["listing"]["state"], len(out["listing"]["rows"])),
                         ("public-listing", "verified-listing", 3))
        self.assertEqual(out["listing"]["usage"], {"status": "allow", "reason": "granted",
                                                   "snapshot": "ap-eproc-terms-2026-11", "rules": ["r-ap-public"]})
        self.assertEqual((out["export"]["usage"]["status"], out["export"]["usage"]["reason"]), ("pending", "no_grant"))
        self.assertEqual(digest(out), D06)

    def test_b_changed(self):
        original = run_06()
        out = run_06(login=True)
        self.assertEqual((out["listing"]["access"], out["listing"]["state"], out["listing"]["rows"]),
                         ("login-handoff", "unverified", []))
        self.assertEqual(out["listing"]["usage"], original["listing"]["usage"])
        self.assertEqual(out["export"], original["export"])
        denied = P.route_check(F.listing_response(), F.eproc_terms(listing_rule=False), F.AT_UTC)
        self.assertEqual((denied["state"], denied["usage"]["status"]), ("verified-listing", "pending"))

    def test_a_replay(self):
        again = self.assert_replay("b12-06", run_06, D06)
        self.assertEqual(again["listing"]["state"], "verified-listing")


class TestB12_07(B12Case):
    """B12.07 First and last IDs per category are compared with an independent list from the same window."""

    def test_a_original(self):
        out = run_07()
        self.assertEqual((out["complete"], out["incomplete"]), (["Services", "Works"], []))
        works = out["categories"]["Works"]
        self.assertEqual((works["first"], works["last"], works["gap_minutes"], works["controls"]["district"]),
                         (F.T1, "SYN-1007502", 20, "NTR"))
        late = dict(F.INDEPENDENT, Works=dict(F.INDEPENDENT["Works"], observed_at="2026-12-01T12:00"))
        self.assertEqual(self.rejected(run_07, independent=late).reason, "outside-window")
        self.assertEqual(digest(out), D07)

    def test_b_changed(self):
        original = run_07()
        out = run_07(drop_last=True)
        works = out["categories"]["Works"]
        self.assertEqual((works["state"], works["last"], works["absent_bounds"]),
                         ("last-differs", "SYN-1007475", ["SYN-1007502"]))
        self.assertEqual((out["complete"], out["incomplete"]), (["Services"], ["Works"]))
        self.assertEqual(out["categories"]["Services"], original["categories"]["Services"])

    def test_a_replay(self):
        again = self.assert_replay("b12-07", run_07, D07)
        self.assertEqual(again["incomplete"], [])


class TestB12_08(B12Case):
    """B12.08 1007468 and 1006192 stay two index entries under one parent even with one shared buyer label."""

    def test_a_original(self):
        out = run_08()
        self.assertEqual(out["parents"], {"APGENCO": [F.T2, F.T1]})
        self.assertEqual(out["index"][F.T1]["identity"], "APGENCO|SYN-TPS-A|SYN/TPS-A/CHP/2025-26/14|2025-26|" + F.T1)
        self.assertEqual({v["source_check"] for v in out["index"].values()}, {"agrees"})
        self.assertEqual(digest(out), D08)

    def test_b_changed(self):
        original = run_08()
        out = run_08(same_label=True)
        self.assertEqual(out["parents"], {"APGENCO": [F.T2, F.T1]})
        self.assertEqual(len(out["index"]), 2)
        self.assertEqual((out["index"][F.T1]["station"], out["index"][F.T2]["station"]), ("SYN-TPS-A", "SYN-TPS-B"))
        self.assertEqual(out["index"][F.T1]["title"], out["index"][F.T2]["title"])
        self.assertEqual(out["index"][F.T2]["identity"], original["index"][F.T2]["identity"])
        clash = F.portal_rows() + [dict(F.portal_rows()[0], station="SYN-TPS-B")]
        self.assertEqual(self.rejected(run_08, rows=clash).reason, "portal-id-conflict")

    def test_a_replay(self):
        again = self.assert_replay("b12-08", run_08, D08)
        self.assertEqual(len(again["index"]), 2)


class TestB12_09(B12Case):
    """B12.09 11 am on 14 December is the download end; the 6 pm close is read only from its own labelled row."""

    def test_a_original(self):
        out = run_09()
        self.assertEqual((out["fields"]["download_end"]["at"], out["bid_close"]), ("2025-12-14T11:00", "2025-12-14T18:00"))
        self.assertEqual((out["fields"]["physical_receipt"]["at"], out["fields"]["technical_open"]["at"]),
                         ("2025-12-15T15:00", "2025-12-16T11:30"))
        self.assertEqual((out["fields"]["price_open"]["at"], out["unmapped"]), (None, ["Bid Validity"]))
        dropped = run_09(drop_close=True)
        self.assertEqual((dropped["bid_close"], dropped["close_state"]), (None, "close-unknown"))
        self.assertEqual(digest(out), D09)

    def test_b_changed(self):
        original = run_09()
        out = run_09(download_end="14/12/2025 09:00 AM")
        self.assertEqual((out["fields"]["download_end"]["at"], out["bid_close"]), ("2025-12-14T09:00", "2025-12-14T18:00"))
        for name in ("download_start", "bid_close", "physical_receipt", "technical_open", "price_open"):
            self.assertEqual(out["fields"][name], original["fields"][name])
        unlabelled = run_09(download_end="14/12/2025 09:00 AM", drop_close=True)
        self.assertEqual((unlabelled["bid_close"], unlabelled["fields"]["download_end"]["at"]),
                         (None, "2025-12-14T09:00"))
        twice = F.schedule() + [("Bid Submission Closing Date", "14/12/2025 11:00 AM")]
        self.assertEqual(self.rejected(run_09, rows=twice).reason, "conflicting-label")

    def test_a_replay(self):
        again = self.assert_replay("b12-09", run_09, D09)
        self.assertEqual(again["bid_close"], "2025-12-14T18:00")


class TestB12_10(B12Case):
    """B12.10 Each listing row keeps both links; a blank station is filled only from its own linked evidence."""

    def test_a_original(self):
        out = run_10()
        self.assertEqual(out["rows"][F.T3], {"station": "SYN-HPS-C", "basis": "linked:AP08-SYN",
                                             "detail": F.EPROC + "/public/detail/" + F.T3,
                                             "amendment": F.EPROC + "/public/amendment/" + F.T3})
        self.assertEqual((out["rows"]["SYN-1007475"]["station"], out["unresolved"], out["links"]),
                         (None, ["SYN-1007475"], 6))
        self.assertEqual(digest(out), D10)

    def test_b_changed(self):
        original = run_10()
        out = run_10(blank_second=True)
        self.assertEqual((out["rows"][F.T2]["station"], out["rows"][F.T2]["basis"]), ("SYN-TPS-B", "linked:AP10-SYN"))
        self.assertNotEqual(out["rows"][F.T2]["station"], out["rows"][F.T1]["station"])
        self.assertEqual(out["rows"][F.T1], original["rows"][F.T1])
        self.assertEqual(out["rows"][F.T3], original["rows"][F.T3])
        self.assertEqual((out["unresolved"], out["links"]), (["SYN-1007475"], 6))
        bare = P.parse_listing(F.listing_rows(True), {})
        self.assertEqual((bare["rows"][F.T2]["station"], bare["unresolved"]), (None, [F.T2, F.T3, "SYN-1007475"]))

    def test_a_replay(self):
        again = self.assert_replay("b12-10", run_10, D10)
        self.assertEqual(again["rows"][F.T2]["basis"], "cell")


class TestGroupB12_2(B12Case):
    """B12-2 A login handoff (and an export with no usage grant) adds a gap and no fresh rows; earlier rows stay."""

    def test_group_check(self):
        out = run_g2()
        self.assertEqual(out["first"], [F.T1, "SYN-1007475", F.T2])
        self.assertEqual((out["handoff"], out["again"], out["export"], out["unchanged"]), ([], [], [], True))
        self.assertEqual(out["rows"], [F.T2, F.T1, "SYN-1007475"])
        self.assertEqual(out["gaps"], [
            {"route": F.EPROC + "/public/tenders", "at": "2026-12-01T10:30", "reason": "login-handoff"},
            {"route": F.EPROC + "/export/daily", "at": "2026-12-01T10:35", "reason": "usage-no_grant"}])
        self.assert_replay("b12-g2", run_g2, DG2)
