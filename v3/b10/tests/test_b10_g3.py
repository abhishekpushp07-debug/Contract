"""B10 group 3 (other public services): A, B and A-prime runs on synthetic bank, postal, storage and cleaning inputs."""
from v3.b10 import fixtures as F
from v3.b10 import services as S
from v3.b10.common import digest, review_record
from v3.b10.tests.base import B10Case

D11 = "58125ff14fb4177b016ad4b050558936bc65f685114981bb2ec664862ff7edf4"
D12 = "125e5a150059a2dae1ebe54f61d03d0025b0e1980a62842e2a95c9b2c9f11bda"
D13 = "59a2a7c842881896aab3589013aebcec3df49670a83bc415c2d7197a383cc878"
D14 = "2a7b284a3355a178502fb81af18ec06711bce63afbabb8f70bc217587898ea24"
D15 = "1d76288dfa872ec8fb10f5d6a802975c413a30c37e958a26d0dbb9dba4944a8c"
DG3 = "e97f865710f253af9d38751d600c1cf0658964c8e0c9b2f6c2dbd56817a9ac1a"


def run_11(sale=False):
    return S.bank_board(F.bank_entries(sale))


def run_12(reuse=False, notices=None):
    return S.postal_roles(notices or F.postal_notices(reuse), F.NETWORKS)


def run_13(grain_lot=False, entries=None):
    return S.storage_register(entries or F.storage_entries(grain_lot), F.STORAGE_AGENCIES)


def run_14(own_link=False, links=None):
    return S.institute_boards(F.RESEARCH_DIRECTORY, F.PARENT_LINKS, links or F.research_links(own_link))


def run_15(sealed=False, notice=None):
    return S.service_notice(notice or F.cleaning_notice(sealed), F.CLEANING_ANNEX)


def run_g3(sale=False):
    return S.service_purchases(F.bank_entries(sale), (F.postal_notices(True), F.NETWORKS),
                               (F.storage_entries(True), F.STORAGE_AGENCIES),
                               (F.RESEARCH_DIRECTORY, F.PARENT_LINKS, F.research_links(True)),
                               F.cleaning_notice(True), F.CLEANING_ANNEX)


class TestB10_11(B10Case):
    """B10.11 A bank branch property sale is an asset disposal, never a service purchase, even on its tender page."""

    def test_a_original(self):
        out = run_11()
        self.assertEqual(out["categories"], {"service-purchase": ["BK-01", "IN-01"], "asset-disposal": [],
                                             "unclassified": []})
        self.assertEqual(out["rows"]["BK-01"]["direction"], "purchase")
        self.assertEqual(digest(out), D11)

    def test_b_changed(self):
        original = run_11()
        out = run_11(sale=True)
        self.assertEqual(out["rows"]["BK-01"], {"institution": "BANK-ALPHA", "page_section": "Tenders",
                                                "direction": "disposal", "category": "asset-disposal"})
        self.assertEqual(out["categories"]["service-purchase"], ["IN-01"])
        self.assertEqual(out["rows"]["IN-01"], original["rows"]["IN-01"])

    def test_a_replay(self):
        self.assert_replay("b10-11", run_11, D11, changed=lambda: run_11(sale=True))


class TestB10_12(B10Case):
    """B10.12 A local postal or telecom office keeps its own purchasing role under its national network."""

    def test_a_original(self):
        out = run_12()
        self.assertEqual({n: (r["network"], r["division"], r["ordering_office"]) for n, r in out["notices"].items()},
                         {"PO-1": ("POSTAL-NATIONAL-SYN", "AL-01", "Senior Superintendent of Post Offices"),
                          "PO-2": ("POSTAL-NATIONAL-SYN", "BE-02", "Superintendent of Post Offices"),
                          "TL-1": ("TELECOM-NATIONAL-SYN", "TS-07", "General Manager Telecom District")})
        self.assertEqual((out["distinct_roles"], out["shared_references"]), (3, []))
        self.assertEqual(digest(out), D12)

    def test_b_changed(self):
        original = run_12()
        out = run_12(reuse=True)
        po1, po2 = out["notices"]["PO-1"], out["notices"]["PO-2"]
        self.assertEqual((po1["reference"], po2["reference"]), ("AL/CLN/2026/5", "AL/CLN/2026/5"))
        self.assertNotEqual(po1["role_key"], po2["role_key"])
        self.assertEqual((po2["division"], po2["purchasing_role"], po2["parent"]),
                         ("BE-02", "local-office", "POST-HQ-SYN"))
        self.assertEqual((out["distinct_roles"], out["shared_references"]), (3, ["AL/CLN/2026/5"]))
        self.assertEqual((po1, out["notices"]["TL-1"]), (original["notices"]["PO-1"], original["notices"]["TL-1"]))
        bare = [dict(F.postal_notices()[0], text="Office of the Postmaster (no code)\nRef: X/1\n")]
        self.assertEqual(self.rejected(run_12, notices=bare).reason, "division-code-missing")
        odd = [dict(F.postal_notices()[0], text=F.postal_notices()[0]["text"].replace("AL-01", "ZZ-99"))]
        self.assertEqual(self.rejected(run_12, notices=odd).detail["code"], "ZZ-99")

    def test_a_replay(self):
        self.assert_replay("b10-12", run_12, D12, changed=lambda: run_12(reuse=True))


class TestB10_13(B10Case):
    """B10.13 A storage agency buying handling services stays separate from a commodity sale lot."""

    def test_a_original(self):
        out = run_13()
        self.assertEqual([(h["entry"], h["buyer"], h["service"]) for h in out["handling"]],
                         [("ST-1", "SA-CENTRAL", "handling and transport"), ("ST-3", "FA-NATIONAL", "handling")])
        self.assertEqual((out["commodity_sales"], out["procurement_count"]), ([], 2))
        self.assertEqual(digest(out), D13)

    def test_b_changed(self):
        original = run_13()
        out = run_13(grain_lot=True)
        self.assertEqual(out["commodity_sales"], [{"entry": "ST-2", "seller": "FA-NATIONAL", "commodity": "wheat",
                                                   "lot": "Lot 7", "quantity_mt": 500}])
        self.assertEqual((out["handling"], out["service_buyers"], out["procurement_count"]),
                         (original["handling"], original["service_buyers"], 2))
        junk = F.storage_entries() + [{"id": "ST-9", "text": "Notice: depot timings revised\n"}]
        self.assertEqual(self.rejected(run_13, entries=junk).reason, "unclassified-storage-entry")

    def test_a_replay(self):
        self.assert_replay("b10-13", run_13, D13, changed=lambda: run_13(grain_lot=True))


class TestB10_14(B10Case):
    """B10.14 A research institute procuring on its own route keeps its own board under its directory department."""

    def test_a_original(self):
        out = run_14()
        self.assertEqual({i: (r["department"], r["procurement"], r["parent_listing"]) for i, r in out.items()},
                         {"INST-ENV-B": ("DEPT-ENV-SYN", "via-parent", None),
                          "INST-WATER-A": ("DEPT-WATER-SYN", "independent", "listed")})
        self.assertEqual(digest(out), D14)

    def test_b_changed(self):
        original = run_14()
        out = run_14(own_link=True)
        self.assertEqual(out["INST-ENV-B"], {"department": "DEPT-ENV-SYN", "buyer": "INST-ENV-B",
                                             "directory_citation": "synthetic official department directory p5 row 1",
                                             "board": "https://env-research-beta.invalid/procurement",
                                             "procurement": "independent", "parent_listing": "absent"})
        self.assertEqual(out["INST-WATER-A"], original["INST-WATER-A"])
        off_host = dict(F.research_links(), **{"INST-ENV-B": "https://aggregator.invalid/env-b"})
        self.assertEqual(self.rejected(run_14, links=off_host).reason, "route-not-on-institute-host")
        self.assertEqual(self.rejected(run_14, links={"INST-UNLISTED": None}).reason, "not-in-directory")

    def test_a_replay(self):
        self.assert_replay("b10-14", run_14, D14, changed=lambda: run_14(own_link=True))


class TestB10_15(B10Case):
    """B10.15 A cleaning contract keeps its service area, issuing authority and official submission instruction."""

    def test_a_original(self):
        out = run_15()
        self.assertEqual((out["authority"], out["reference"]),
                         ("Municipal Services Office (Synthetic) Delta, Public Health Division", "MSD/PH/2026/88"))
        self.assertEqual(out["service_area"], ["Civic Centre (synthetic)", "Ward Office 4 (synthetic)",
                                               "Dispensary block (synthetic)"])
        self.assertEqual((out["submission"]["method"], out["submission"]["cutoff"]), ("online", "2026-12-30 15:00 IST"))
        self.assertEqual(digest(out), D15)

    def test_b_changed(self):
        original = run_15()
        out = run_15(sealed=True)
        self.assertEqual(out["submission"]["method"], "offline-sealed")
        self.assertEqual(out["submission"]["delivery_office"],
                         "Office of the Executive Engineer, Public Health Division (synthetic)")
        self.assertIn("sealed envelopes", out["submission"]["instruction"])
        self.assertEqual(out["submission"]["cutoff"], original["submission"]["cutoff"])
        for f in ("authority", "reference", "service_area", "area_source"):
            self.assertEqual(out[f], original[f])
        bare = dict(F.cleaning_notice(), text=F.cleaning_notice()["text"].split("Submission:")[0])
        self.assertEqual(self.rejected(run_15, notice=bare).reason, "submission-instruction-missing")

    def test_a_replay(self):
        self.assert_replay("b10-15", run_15, D15, changed=lambda: run_15(sealed=True))


class TestGroupB10_3(B10Case):
    """B10-3 A bank branch selling property is not buying a service; the original replays unchanged."""

    def test_group_check(self):
        original = run_g3()
        self.assertEqual(original["service_purchases"],
                         ["bank:BK-01", "bank:IN-01", "postal:PO-1", "postal:PO-2", "postal:TL-1", "storage:ST-1",
                          "storage:ST-3", "cleaning:CL-88"])
        self.assertEqual(original["outside"], {"asset-disposal": [], "commodity-sale": ["ST-2"]})
        changed = run_g3(sale=True)
        self.assertNotIn("bank:BK-01", changed["service_purchases"])
        self.assertEqual((changed["count"], changed["outside"]["asset-disposal"]), (7, ["BK-01"]))
        self.assertEqual(changed["service_purchases"], [p for p in original["service_purchases"] if p != "bank:BK-01"])
        self.assertEqual((changed["independent_boards"], changed["submission"]),
                         (["INST-ENV-B", "INST-WATER-A"], "offline-sealed"))
        replay = run_g3()
        record = review_record("B10-3", original, changed, replay)
        self.assertEqual((record["replay_equal"], record["original"]), (True, DG3))
        self.assertEqual(record["diff"], ["/count", "/outside/asset-disposal", "/service_purchases"])
        ledger = self.ledger()
        self.assertEqual(ledger.put("b10-3-review", record), "written")
        self.assertEqual(ledger.put("b10-3-review", review_record("B10-3", original, changed, run_g3())), "duplicate")
