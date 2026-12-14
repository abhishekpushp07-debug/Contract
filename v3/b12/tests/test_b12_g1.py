"""B12 group 1 (state and delegated buyers): A, B and A-prime runs on synthetic budget, buyer and office records."""
from v3.b12 import fixtures as F
from v3.b12 import offices as O
from v3.b12.common import digest
from v3.b12.tests.base import B12Case

D01 = "9319fc958a3ed76efd7aab940f4395a8d3973261d175d34e45b4086337db04d3"
D02 = "ddfa6b78407f769bd4777ce6a06f5c09096f586fac53a9f9961bf00b9e991867"
D03 = "6d8fe2dbef905cf7c1668ae5db07d4608f674f87d325c60a2b5d88dd93a788c1"
D04 = "8bbd0a65a6eb5c7ae9b4a0ad40a2ada04c71be148ef824c385ff5cad14b904a5"
D05 = "5aff41de77d521d17c6a6f65f7c0fd9e2c928c59f9feb96cf8b7c1e26df9086c"
DG1 = "97145c2034d250682650b5a014ac1488c1bb902f64379bd06a5683dc8c1d022c"


def run_01(shared=False):
    return O.expand_headings(F.volume(shared))


def run_02(treasury=False, on=F.ON):
    rows = run_01()["rows"] + ([F.TREASURY_ROW] if treasury else [])
    return O.resolve_departments(rows, F.allocation(treasury), F.EXPORT, on)


def run_03(second_school=False, contracts=None):
    return O.central_purchases(contracts or F.rate_contracts(second_school), F.DELEGATIONS)


def run_04(heading="APPDCL", listing=None, covers=None):
    return O.station_issuers(listing or F.power_listing(heading), F.RELATIONS, covers or F.COVERS)


def run_05(address="Ward 7, Tadepalli", notices=None):
    return O.jurisdictions(notices or F.local_notices(address), F.JUR_ORDERS, F.PLACES)


def run_g1(shared=False):
    volume = run_01(shared)
    resolved = O.resolve_departments(volume["rows"], F.allocation(), F.EXPORT, F.ON)
    return O.office_register(volume, resolved, F.EXPORT, run_03(), run_04(), run_05())


class TestB12_01(B12Case):
    """B12.01 Each Volume III line keeps its own source ID and every named function becomes its own row."""

    def test_a_original(self):
        out = run_01()
        self.assertEqual((out["lines"], out["functions"], len(out["shared_lines"])), (17, 22, 5))
        ids = [r["id"] for r in out["rows"]]
        self.assertIn("AP01-SYN/H03#law", ids)
        self.assertIn("AP01-SYN/H04#home", ids)
        self.assertEqual(out["shared_lines"]["AP01-SYN/H09"], ["Panchayat Raj", "Rural Development"])
        self.assertEqual(digest(out), D01)

    def test_b_changed(self):
        original = run_01()
        out = run_01(shared=True)
        self.assertEqual((out["lines"], out["functions"]), (16, 22))
        law = [r for r in out["rows"] if r["function"] in ("Law", "Home")]
        self.assertEqual([(r["id"], r["source"]) for r in law],
                         [("AP01-SYN/H03#law", "AP01-SYN/H03"), ("AP01-SYN/H03#home", "AP01-SYN/H03")])
        self.assertEqual(out["shared_lines"]["AP01-SYN/H03"], ["Law", "Home"])
        kept = [r for r in original["rows"] if r["function"] not in ("Law", "Home")]
        self.assertEqual([r for r in out["rows"] if r["function"] not in ("Law", "Home")], kept)
        twice = dict(F.volume(), headings=F.volume()["headings"] + [{"code": "H18", "text": "Home"}])
        self.assertEqual(self.rejected(O.expand_headings, twice).reason, "function-listed-twice")

    def test_a_replay(self):
        again = self.assert_replay("b12-01", run_01, D01)
        self.assertEqual(again["functions"], 22)


class TestB12_02(B12Case):
    """B12.02 Only functions with an in-force allocation and an authorised buyer code count as covered departments."""

    def test_a_original(self):
        out = run_02()
        self.assertEqual((out["covered_count"], out["allocated_count"]), (17, 18))
        self.assertEqual(out["unmatched"], [
            {"row": "AP01-SYN/H06#finance", "function": "Finance", "reason": "no-buyer-code"},
            {"row": "AP01-SYN/H17#legislature", "function": "Legislature", "reason": "no-allocation"}])
        self.assertEqual(out["functions"]["AP01-SYN/H05#energy"]["codes"], ["APB-05", "APB-06"])
        self.assertEqual((out["functions"]["AP01-SYN/H03#law"]["dept"], out["functions"]["AP01-SYN/H04#home"]["dept"]),
                         ("LAW", "HOME"))
        self.assertEqual(self.rejected(run_02, on="2026-03-31").reason, "allocation-not-in-force")
        self.assertEqual(digest(out), D02)

    def test_b_changed(self):
        original = run_02()
        out = run_02(treasury=True)
        self.assertEqual((out["covered_count"], out["allocated_count"]), (17, 19))
        self.assertEqual(out["covered"], original["covered"])
        self.assertEqual(out["unmatched"][-1], {"row": F.TREASURY_ROW["id"], "function": "Treasuries and Accounts",
                                                "reason": "no-buyer-code"})
        self.assertEqual(out["functions"]["AP01-SYN/H05#energy"], original["functions"]["AP01-SYN/H05#energy"])
        self.assertEqual(out["unmatched"][:2], original["unmatched"])

    def test_a_replay(self):
        again = self.assert_replay("b12-02", run_02, D02)
        self.assertEqual(again["covered_count"], 17)


class TestB12_03(B12Case):
    """B12.03 A statewide rate contract stays one record under its delegated agent with every consignee attached."""

    def test_a_original(self):
        out = run_03()
        self.assertEqual((out["count"], out["consignees"]), (3, 4))
        self.assertEqual(out["agents"], ["APMSIDC", "APSCSCL", "Samagra Shiksha State Office"])
        school = out["contracts"]["Samagra Shiksha State Office|SYN/SS/RC/2026/02"]
        self.assertEqual((school["delegation"], school["clause"], school["consignees"]),
                         ("SYN-GO-SE-04", "5", ["KGBV Tenali (synthetic)"]))
        self.assertEqual(digest(out), D03)

    def test_b_changed(self):
        original = run_03()
        out = run_03(second_school=True)
        school = out["contracts"]["Samagra Shiksha State Office|SYN/SS/RC/2026/02"]
        self.assertEqual((out["count"], out["consignees"]), (3, 5))
        self.assertEqual(school["agent"], "Samagra Shiksha State Office")
        self.assertEqual(school["consignees"], ["KGBV Tenali (synthetic)", "Model School Repalle (synthetic)"])
        self.assertEqual(school["beneficiaries"], ["SE"])
        self.assertEqual(out["contracts"]["APMSIDC|SYN/APMSIDC/RC/2026/07"],
                         original["contracts"]["APMSIDC|SYN/APMSIDC/RC/2026/07"])
        split = F.rate_contracts(True) + [dict(F.rate_contracts(True)[1], id="RC-2b")]
        self.assertEqual(self.rejected(run_03, contracts=split).reason, "duplicate-rate-contract")
        crossed = [dict(F.rate_contracts()[1], clause={"no": "5", "order": "SYN-GO-HMFW-12"})]
        self.assertEqual(self.rejected(run_03, contracts=crossed).reason, "delegation-agency-mismatch")

    def test_a_replay(self):
        again = self.assert_replay("b12-03", run_03, D03)
        self.assertEqual(again["count"], 3)


class TestB12_04(B12Case):
    """B12.04 The signed cover names the legal issuer; a group heading never replaces APPDCL with APGENCO."""

    def test_a_original(self):
        out = run_04()
        self.assertEqual(out["companies"], {"APGENCO": [F.T2, F.T1], "APPDCL": [F.P_PKG]})
        self.assertEqual((out["packages"][F.T2]["control"], out["packages"][F.T2]["issuer"]), ("AP09", "APGENCO"))
        self.assertEqual(out["packages"][F.P_PKG]["flags"], [])
        early = [dict(F.power_listing()[2], date="2014-06-01", cover="COV-NONE")]
        held = run_04(listing=early)["packages"][F.P_PKG]
        self.assertEqual((held["issuer"], held["station_company"], held["flags"]), (None, "APGENCO", ["issuer-unsigned"]))
        self.assertEqual(digest(out), D04)

    def test_b_changed(self):
        original = run_04()
        out = run_04(heading="APGENCO")
        pkg = out["packages"][F.P_PKG]
        self.assertEqual((pkg["issuer"], pkg["listed_under"], pkg["flags"]),
                         ("APPDCL", "APGENCO", ["heading-differs-from-issuer"]))
        self.assertEqual(out["companies"], original["companies"])
        self.assertEqual(out["packages"][F.T1], original["packages"][F.T1])
        wrong = dict(F.COVERS, **{"COV-P31": {"text": "Issued by: APGENCO\n"}})
        self.assertEqual(self.rejected(run_04, covers=wrong).reason, "cover-station-mismatch")

    def test_a_replay(self):
        again = self.assert_replay("b12-04", run_04, D04)
        self.assertEqual(again["packages"][F.P_PKG]["issuer"], "APPDCL")


class TestB12_05(B12Case):
    """B12.05 The buyer is the issuing office's dated jurisdiction; an Amaravati address never reassigns the notice."""

    def test_a_original(self):
        out = run_05()
        self.assertEqual(out["LN-1"], {"buyer": "Mangalagiri Tadepalli Municipal Corporation",
                                       "jurisdiction": "JUR-ULB-MTMC", "order": "SYN-GO-MA-245",
                                       "location": "Tadepalli", "location_code": "JUR-ULB-MTMC", "flags": []})
        self.assertEqual(out["LN-2"]["buyer"], "APCRDA")
        self.assertEqual(digest(out), D05)

    def test_b_changed(self):
        original = run_05()
        out = run_05(address="Ward 7, Amaravati")
        row = out["LN-1"]
        self.assertEqual((row["buyer"], row["jurisdiction"]), ("Mangalagiri Tadepalli Municipal Corporation",
                                                               "JUR-ULB-MTMC"))
        self.assertEqual((row["location"], row["location_code"], row["flags"]),
                         ("Amaravati", "JUR-DA-CRDA", ["location-outside-issuer-jurisdiction"]))
        for other in ("LN-2", "LN-3", "LN-4"):
            self.assertEqual(out[other], original[other])
        bare = [dict(F.local_notices()[0], issuer="", address="Ward 7, Amaravati")]
        self.assertEqual(self.rejected(run_05, notices=bare).reason, "issuer-unresolved")
        early = [dict(F.local_notices()[0], date="2020-05-01")]
        self.assertEqual(self.rejected(run_05, notices=early).reason, "no-jurisdiction-in-force")

    def test_a_replay(self):
        again = self.assert_replay("b12-05", run_05, D05)
        self.assertEqual(again["LN-1"]["flags"], [])


class TestGroupB12_1(B12Case):
    """B12-1 One funding volume yields many purchasing offices and can never itself be counted as one."""

    def test_group_check(self):
        out = run_g1()
        self.assertEqual((out["funding_volume"], out["heading_sources"], out["functions"], out["departments_covered"],
                          out["office_count"]), ("AP01-SYN", 17, 22, 17, 20))
        self.assertEqual(out["offices"]["APMSIDC"]["bases"], ["buyer-code:APB-07", "delegation:SYN-GO-HMFW-12"])
        self.assertEqual(out["offices"]["APPDCL"]["bases"], ["buyer-code:APB-06", "signed-cover:" + F.P_PKG])
        volume = run_01()
        for claim in ("AP01-SYN", "AP01-SYN/H03"):
            err = self.rejected(O.claim_office, out, {"id": claim, "row": {"bases": ["budget"]}}, volume)
            self.assertEqual((err.reason, err.detail["ids"]), ("funding-volume-not-office", [claim]))
        shared = run_g1(shared=True)
        self.assertEqual((shared["heading_sources"], shared["office_count"]), (16, 20))
        self.assertIn("Law Department Purchase Cell", shared["offices"])
        self.assertIn("Police Purchase Committee", shared["offices"])
        self.assertEqual(shared["offices"], out["offices"])
        self.assert_replay("b12-g1", run_g1, DG1)
