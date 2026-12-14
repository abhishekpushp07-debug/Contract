"""B20 group 2 (Uttar Pradesh): A, B and A-prime runs on synthetic routes, PWD pages, water notices and registers."""
from v3.b20 import fixtures as F
from v3.b20 import uttar as U
from v3.b20.common import digest, review_record
from v3.b20.tests.base import B20Case

D06 = "c2865f29666bf0d8c944fccd705bd7456330fd77f1d6c5e097b035b1ce76acb2"
D07 = "4b526023b77b6d4fb8de89e1fb352d8d2108d070fb6cf79ea86c2939cf93b267"
D08 = "96523d7ecd780e73d36235d4c9503be1d49c1d0d8409ea3131559256b6fc3089"
D09 = "83e1487196453b82c746c877cf64875b7bf116078c2b63dc711391f11e8c6cef"
D10 = "21c3808ecd78efa060a991ac673791495d0d86ee7b2494c8b96a05717d234a52"
DG2 = "516562b8039f62f83d71c5b9c3ca9cd8497364f1d8ec2a497f4f07849219987b"


def run_06(adjacent=False):
    return U.trace_routes(F.up_tenders(adjacent), F.UP_NOTICES, F.UP_REGISTER)


def run_07(estimate="24500000"):
    return U.capture_pwd(F.PWD_PAGES, F.pwd_portal(estimate))


def run_08(scheme_only=False):
    return U.water_buyer(F.water_notices(scheme_only), F.WATER_BODIES)


def run_09(drop=False):
    return U.compare_registers(F.up_registers(drop))


def run_10(division="D-114"):
    return U.apply_correction(F.UP_TENDERS_SAME_REF, F.up_correction(division))


def run_g2(drop=False):
    regs = F.up_registers(drop)
    regs["state"] = F.UP_STATE_REGISTER
    union = U.compare_registers(regs)
    return {"outside_state": union["outside"]["state"], "authority_only": union["authority_only"],
            "union": union["union"], "routes": run_06()["verified"], "correction": run_10()["patched"]}


class TestB20_06(B20Case):
    """B20.06 A dated UP tender's organisation chain must reach the division that signed its notice."""

    def test_a_original(self):
        out = run_06()
        self.assertEqual(out["routes"]["2026_UPPWD_871234_1"], {
            "status": "verified", "detail_division": "UP-PWD-LKO-PD", "notice_division": "UP-PWD-LKO-PD",
            "notice_date": "2026-12-02", "chain_depth": 4})
        self.assertEqual(out["verified"], ["2026_UPPWD_871234_1", "2026_UPPWD_871240_1"])
        self.assertEqual(digest(out), D06)

    def test_b_changed(self):
        original = run_06()
        out = run_06(adjacent=True)
        self.assertEqual(out["routes"]["2026_UPPWD_871234_1"]["status"], "division-mismatch")
        self.assertEqual((out["routes"]["2026_UPPWD_871234_1"]["detail_division"],
                          out["routes"]["2026_UPPWD_871234_1"]["notice_division"]),
                         ("UP-PWD-LKO-CD2", "UP-PWD-LKO-PD"))
        self.assertEqual(out["routes"]["2026_UPPWD_871240_1"], original["routes"]["2026_UPPWD_871240_1"])
        self.assertEqual(out["verified"], ["2026_UPPWD_871240_1"])

    def test_a_replay(self):
        again = self.assert_replay("b20-06", run_06, D06, between=lambda: run_06(adjacent=True))
        self.assertEqual(len(again["verified"]), 2)


class TestB20_07(B20Case):
    """B20.07 Division, road limits and estimate come from the signed notice with page cites and original units."""

    def test_a_original(self):
        out = run_07()
        c = out["contract"]
        self.assertEqual(c["division"], {"raw": "Provincial Division, PWD, Lucknow", "page": 2})
        self.assertEqual((c["road_section"]["from_km"], c["road_section"]["to_km"], c["road_section"]["unit"],
                          c["road_section"]["page"]), ("12.000", "18.500", "km", 1))
        self.assertEqual(c["estimate"], {"raw": "₹ 2.45 crore", "unit": "crore", "rupees": "24500000", "page": 1})
        self.assertEqual(c["emd"]["rupees"], "490000")
        self.assertEqual(out["discrepancies"], [])
        self.assertEqual(digest(out), D07)

    def test_b_changed(self):
        original = run_07()
        out = run_07("490000")
        self.assertEqual(out["contract"], original["contract"])
        self.assertEqual(out["contract"]["estimate"]["rupees"], "24500000")
        self.assertEqual(out["discrepancies"], [{"field": "estimate", "portal": "490000", "signed": "24500000",
                                                 "note": "equals-emd"}])
        self.assertEqual(out["portal_confirms"], {"division": True, "road_section": True, "estimate": False})
        pages = [dict(F.PWD_PAGES[0], lines=[l for l in F.PWD_PAGES[0]["lines"] if "Estimated" not in l]),
                 F.PWD_PAGES[1]]
        err = self.rejected(U.capture_pwd, pages, F.pwd_portal())
        self.assertEqual((err.reason, err.detail["fields"]), ("missing-signed-field", ["estimate"]))

    def test_a_replay(self):
        again = self.assert_replay("b20-07", run_07, D07, between=lambda: run_07("490000"))
        self.assertEqual(again["source"], "signed-notice")


class TestB20_08(B20Case):
    """B20.08 Jal Nigam is buyer only when the signing office and bid recipient name it."""

    def test_a_original(self):
        out = run_08()
        self.assertEqual(out["UPW-AGRA-01"], {"buyer": "UP Jal Nigam (Urban)", "status": "confirmed",
                                              "beneficiaries": ["Nagar Nigam Agra"], "mentioned_only": []})
        self.assertEqual(out["UPW-JHS-02"]["buyer"], "UP Jal Nigam (Rural)")
        self.assertEqual(digest(out), D08)

    def test_b_changed(self):
        original = run_08()
        out = run_08(scheme_only=True)
        self.assertEqual(out["UPW-AGRA-01"], {"buyer": "Nagar Nigam Agra", "status": "confirmed",
                                              "beneficiaries": [], "mentioned_only": ["UP Jal Nigam (Urban)"]})
        self.assertEqual(out["UPW-JHS-02"], original["UPW-JHS-02"])
        split = [dict(F.water_notices()[0], bid_recipient="Bids to Nagar Ayukt, Nagar Nigam Agra")]
        self.assertEqual(U.water_buyer(split, F.WATER_BODIES)["UPW-AGRA-01"]["status"], "unconfirmed")

    def test_a_replay(self):
        again = self.assert_replay("b20-08", run_08, D08, between=lambda: run_08(scheme_only=True))
        self.assertEqual(again["UPW-AGRA-01"]["status"], "confirmed")


class TestB20_09(B20Case):
    """B20.09 A development authority invitation missing from the municipal register stays in the comparison."""

    def test_a_original(self):
        out = run_09()
        self.assertEqual(out["union"], 3)
        self.assertEqual(out["rows"][0], {"ref": "LDA/EE-3/2026-27/118", "office": "Executive Engineer Zone 3 LDA",
                                          "origins": ["authority", "municipal"]})
        self.assertEqual(out["authority_only"], ["LDA/EE-5/2026-27/121"])
        self.assertEqual(out["dated"], {"authority": "2026-12-05", "municipal": "2026-12-05"})
        self.assertEqual(digest(out), D09)

    def test_b_changed(self):
        original = run_09()
        out = run_09(drop=True)
        self.assertEqual(out["union"], 3)
        self.assertEqual(out["rows"][0]["origins"], ["authority"])
        self.assertEqual(out["authority_only"], ["LDA/EE-3/2026-27/118", "LDA/EE-5/2026-27/121"])
        self.assertEqual(out["rows"][2], original["rows"][2])
        undated = F.up_registers()
        undated["municipal"]["dated"] = None
        self.assertEqual(self.rejected(U.compare_registers, undated).reason, "undated-register")

    def test_a_replay(self):
        again = self.assert_replay("b20-09", run_09, D09, between=lambda: run_09(drop=True))
        self.assertEqual(again["union"], 3)


class TestB20_10(B20Case):
    """B20.10 A UP corrigendum patches only the tender of its own division, year and reference."""

    def test_a_original(self):
        out = run_10()
        self.assertEqual(out["patched"], "UPC-T1")
        self.assertEqual(out["tenders"]["UPC-T1"]["dates"], {"submission_end": "2026-12-22T15:00",
                                                             "opening": "2026-12-16T11:00"})
        self.assertEqual(out["tenders"]["UPC-T2"]["dates"]["submission_end"], "2026-12-15T15:00")
        self.assertEqual(out["tenders"]["UPC-T1"]["history"][0]["old"], "2026-12-15T15:00")
        self.assertEqual(digest(out), D10)

    def test_b_changed(self):
        original = run_10()
        out = run_10("D-115")
        self.assertEqual(out["patched"], "UPC-T2")
        self.assertEqual(out["tenders"]["UPC-T1"]["dates"]["submission_end"], "2026-12-15T15:00")
        self.assertEqual(out["tenders"]["UPC-T1"]["history"], [])
        self.assertEqual(out["tenders"]["UPC-T3"], original["tenders"]["UPC-T3"])
        err = self.rejected(U.apply_correction, F.UP_TENDERS_SAME_REF, F.up_correction("D-199"))
        self.assertEqual((err.reason, err.detail["key"]), ("unresolved-correction", ["D-199", "2026-27", "07/EE/2026-27"]))

    def test_a_replay(self):
        again = self.assert_replay("b20-10", run_10, D10, between=lambda: run_10("D-115"))
        self.assertEqual(again["patched"], "UPC-T1")


class TestGroupB20_2(B20Case):
    """B20-2 A development authority bid outside the state and municipal registers stays in the audit."""

    def test_group_check(self):
        out = run_g2()
        self.assertEqual(out["outside_state"], ["LDA/EE-5/2026-27/121"])
        self.assertIn("LDA/EE-5/2026-27/121", out["authority_only"])
        self.assertEqual((out["union"], out["routes"], out["correction"]),
                         (3, ["2026_UPPWD_871234_1", "2026_UPPWD_871240_1"], "UPC-T1"))
        dropped = run_g2(drop=True)
        self.assertEqual(dropped["outside_state"], ["LDA/EE-5/2026-27/121"])
        self.assertEqual(dropped["union"], 3)
        record = review_record("B20-2", out, run_g2())
        self.assertEqual((record["diff"], record["review"]), ([], "pending-private-review"))
        ledger = self.ledger()
        self.assertEqual(ledger.put("b20-g2", record), "written")
        self.assertEqual(ledger.put("b20-g2", review_record("B20-2", out, run_g2())), "duplicate")
        self.assertEqual(digest(out), DG2)
