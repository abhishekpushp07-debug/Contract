"""B16 group 3 (municipal and utility routes): A, B and A-prime runs on synthetic civic, district and utility pages."""
from v3.b16 import civic as C
from v3.b16 import fixtures as F
from v3.b16.common import digest
from v3.b16.tests.base import B16Case

D11 = "54d1c64273f5f9cb39be7076e8014d9e0390bd23d9d11fa8f3a5f62624211ef3"
D12 = "fc31a8d12d7ca7124036332d850cfdbe254e86910273d4d88b8b61f9be509a51"
D13 = "c05b6f8a543d11d27e1fa53b4279c25331710a56b57d561033ab2d0c71bff4fe"
D14 = "87560d276addc5ae93a52da860d7983da7450e1a1bab7d7314feab336a694a70"
D15 = "6c03e78a72a92363d5983208a40604226bcdbc15b63d5f3dcd93f74e3222e8dc"
DG3 = "f75ed0896a8f4cc0b2217eb7a53b14376d92a1e69b525ad831a619116d9e0bd9"
NEW_DEST = "https://bids.other-host.invalid/msedcl"


def run_11(iview=False):
    return C.register_routes(F.civic_offices(), F.civic_responses(iview))


def run_12(sand=False):
    return C.district_notices(F.local_registers(), F.district_lists(sand))


def run_13(same_titles=False):
    return {"menu": C.map_menu(F.mhada_menu(), F.MHADA_ISSUERS),
            "quotes": C.quotation_keys(F.mhadb_quotations(same_titles))}


def run_14(destination="https://etender.msedcl.invalid/bids"):
    return C.utility_channels(F.TRANSCO_ROWS, "7000042411", F.msedcl_notice(destination), F.CHANNELS)


def run_15(drop_reply=False):
    return C.classify_requests(F.issuer_docs(drop_reply))


def run_g3(with_district=True, response=F.ASHTI_RESPONSE):
    return C.civic_procurement(F.ashti_notice(with_district), F.ASHTI_OFFICE, response, F.LOCAL_BODIES,
                               F.DISTRICT_MARATHI)


class TestB16_11(B16Case):
    """B16.11 The MyBMC iView failure is recorded apart; a route is usable only with observed tender rows."""

    def test_a_original(self):
        out = run_11()
        self.assertEqual(out["usable"], ["MMRDA", "MyBMC", "NMC", "PMC"])
        self.assertEqual(out["routes"]["MyBMC"]["latest_row"]["id"], "BMC-SYN-2026-1101")
        self.assertEqual(out["routes"]["BMC K/East ward"]["state"], "no-rows")
        self.assertEqual(out["failures"], [])
        self.assertEqual(digest(out), D11)

    def test_b_changed(self):
        original = run_11()
        out = run_11(iview=True)
        self.assertEqual(out["routes"]["MyBMC"], {"kind": "municipal", "url": "https://mybmc.invalid/tenders",
                                                  "state": "iview-failure", "latest_row": None})
        self.assertEqual(out["failures"], [{"office": "MyBMC", "kind": "iview-failure", "status": 200,
                                            "url": "https://mybmc.invalid/tenders"}])
        self.assertEqual(out["usable"], ["MMRDA", "NMC", "PMC"])
        for office in ("PMC", "NMC", "MMRDA", "BMC K/East ward"):
            self.assertEqual(out["routes"][office], original["routes"][office])

    def test_a_replay(self):
        again = self.assert_replay("b16-11", run_11, D11)
        self.assertEqual(again["failures"], [])


class TestB16_12(B16Case):
    """B16.12 Pune's July 2025 stationery purchase is recovered; the adjacent sand auction raises no purchase alert."""

    def test_a_original(self):
        out = run_12()
        self.assertIn({"id": "ZP-PUNE-2025-07-018", "district": "Pune", "date": "2025-07-14", "list": "archive"},
                      out["alerts"])
        self.assertEqual(len(out["alerts"]), 5)
        self.assertEqual((out["districts"]["Pune"]["state"], out["districts"]["Pune"]["archive"]), ("checked", 2))
        self.assertEqual(out["districts"]["Wardha"]["state"], "archive-unchecked")
        self.assertFalse(out["districts"]["Mumbai City"]["zp"])
        self.assertEqual((len(out["districts"]), len(out["unchecked"])), (36, 34))
        self.assertEqual(digest(out), D12)

    def test_b_changed(self):
        original = run_12()
        out = run_12(sand=True)
        self.assertEqual(out["districts"]["Pune"]["excluded"], [{"id": "COLL-PUNE-2025-07-019", "reason": "sale"}])
        self.assertEqual(out["alerts"], original["alerts"])
        self.assertEqual(out["districts"]["Pune"]["archive"], 3)
        self.assertIn("निविदा", F.district_lists(sand=True)["Pune"]["archive"][1]["title"])
        for name in ("Nashik", "Wardha", "Beed"):
            self.assertEqual(out["districts"][name], original["districts"][name])
        self.assertEqual(C.transaction("supply and auction of scrap"), "unclassified")

    def test_a_replay(self):
        again = self.assert_replay("b16-12", run_12, D12)
        self.assertEqual(len(again["alerts"]), 5)


class TestB16_13(B16Case):
    """B16.13 Nine MHADA menu labels map to signing issuers; the two 8 December MHADB quotations stay distinct."""

    def test_a_original(self):
        out = run_13()
        self.assertEqual((out["menu"]["verified"], out["menu"]["unverified"]), (9, []))
        self.assertEqual((out["menu"]["labels"]["Mumbai Board"], out["menu"]["labels"]["Repairs Board"]),
                         ("MHADB", "MBRRB"))
        dec8 = [k for k, v in out["quotes"]["quotations"].items() if v["date"] == "2026-12-08"]
        self.assertEqual(len(dec8), 2)
        self.assertEqual(out["quotes"]["count"], 3)
        self.assertEqual(digest(out), D13)

    def test_b_changed(self):
        original = run_13()
        out = run_13(same_titles=True)
        self.assertEqual(sorted(out["quotes"]["quotations"]), sorted(original["quotes"]["quotations"]))
        self.assertEqual(out["quotes"]["count"], 3)
        self.assertEqual(out["quotes"]["possible_duplicates"], [])
        self.assertEqual(out["menu"], original["menu"])
        self.assertEqual(out["quotes"]["quotations"]["MHADB|MB/EE/Q-12/2026"],
                         original["quotes"]["quotations"]["MHADB|MB/EE/Q-12/2026"])
        twin = F.mhadb_quotations()
        twin[1] = dict(twin[0], title="other")
        self.assertEqual(len(C.quotation_keys(twin)["possible_duplicates"]), 1)
        menu = F.mhada_menu()
        menu[2]["documents"] = [{"signed_by": "Executive Engineer, Unknown Synthetic Board"}]
        self.assertEqual(C.map_menu(menu, F.MHADA_ISSUERS)["unverified"], ["Konkan Board"])

    def test_a_replay(self):
        again = self.assert_replay("b16-13", run_13, D13)
        self.assertEqual(again["menu"]["verified"], 9)


class TestB16_14(B16Case):
    """B16.14 Karad RFx 7000042411 ends 19 December 2026; MSEDCL's bidding link is a separate channel."""

    def test_a_original(self):
        out = run_14()
        self.assertEqual(out["grid"], {"rfx": "7000042411", "zone": "Karad",
                                       "office": "Superintending Engineer, EHV Construction Circle, Karad",
                                       "end": "2026-12-19T15:00", "channel": "mahatransco-rfx"})
        self.assertEqual((out["distribution"]["channel"], out["distribution"]["state"]),
                         ("msedcl-bidding", "known-destination"))
        self.assertEqual(digest(out), D14)

    def test_b_changed(self):
        original = run_14()
        out = run_14(NEW_DEST)
        self.assertEqual(out["distribution"], {"notice": "MSEDCL-SYN-EXT-2026-27-01", "link": NEW_DEST,
                                               "host": "bids.other-host.invalid", "channel": "msedcl-bidding",
                                               "state": "destination-changed-recheck"})
        self.assertEqual(out["grid"], original["grid"])
        err = self.rejected(C.utility_channels, F.TRANSCO_ROWS, "7000099999", F.msedcl_notice(), F.CHANNELS)
        self.assertEqual(err.reason, "rfx-not-unique")

    def test_a_replay(self):
        again = self.assert_replay("b16-14", run_14, D14)
        self.assertEqual(again["grid"]["end"], "2026-12-19T15:00")


class TestB16_15(B16Case):
    """B16.15 Request type and reply method come from the issuer document with pages; unknown replies stay unverified."""

    def test_a_original(self):
        out = run_15()
        self.assertEqual(out["DOC-RATE-03"], {"type": "rate-enquiry", "type_page": 1, "reply": "portal",
                                              "reply_page": 2, "state": "verified"})
        self.assertEqual((out["DOC-QTN-01"]["reply"], out["DOC-EMP-02"]["reply_page"]), ("sealed-by-hand", 3))
        self.assertEqual(digest(out), D15)

    def test_b_changed(self):
        original = run_15()
        out = run_15(drop_reply=True)
        self.assertEqual(out["DOC-RATE-03"], {"type": "rate-enquiry", "type_page": 1, "reply": None,
                                              "reply_page": None, "state": "unverified"})
        self.assertEqual((out["DOC-QTN-01"], out["DOC-EMP-02"]), (original["DOC-QTN-01"], original["DOC-EMP-02"]))

    def test_a_replay(self):
        again = self.assert_replay("b16-15", run_15, D15)
        self.assertEqual(again["DOC-RATE-03"]["state"], "verified")


class TestGroupB16_3(B16Case):
    """B16-3 Ashti is placed in Beed by the notice's district, not Wardha; its own civic purchase is verified."""

    def test_group_check(self):
        out = run_g3()
        self.assertEqual(out["place"], {"state": "placed", "code": "SYN-LB-BED-ASHTI", "district": "Beed"})
        self.assertEqual((out["route"], out["transaction"], out["listed_on_own_page"]), ("usable", "purchase", True))
        self.assertTrue(out["independent"])
        bare = run_g3(with_district=False)
        self.assertEqual(bare["place"]["state"], "ambiguous")
        self.assertEqual(bare["place"]["candidates"], ["SYN-LB-BED-ASHTI", "SYN-LB-WDA-ASHTI"])
        self.assertFalse(bare["independent"])
        broken = run_g3(response=dict(F.ASHTI_RESPONSE, text=F.IVIEW_TEXT))
        self.assertEqual(broken["route"], "iview-failure")
        self.assertFalse(broken["independent"])
        self.assert_replay("b16-g3", run_g3, DG3)
