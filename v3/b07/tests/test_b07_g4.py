"""B07 group 4 (stores and tenders): A, B and A-prime runs on synthetic stores, schedules, orders, auctions, packets."""
from v3.b07 import fixtures as F
from v3.b07 import stores as S
from v3.b07.common import digest
from v3.b07.tests.base import B07Case

D16 = "0c5c2eacdb68e5dd7237769f20b08e196ca43674d99af30b9ef45b78929f9abe"
D17 = "d79bc98329b376239f66c10e85aa580a286f968e6738a0d0414f8b6c112e8a34"
D18 = "25187b7cf9bc50c1e4f2e887ed0eb23370bf5c445ef3efc2c9aea25543220a13"
D19 = "fca807208aa8fca28d555f6c9593416a383d1a571688ce427041398a812fe2ba"
D20 = "7738b77f6206803cc6a09b8f1c992c2b07dea86c95314ed8b02aa1ff6b10fa1e"
DG4 = "3f1bc77c1802c9fb800db61273b506bd4f502c46917292cd186b7b81596d9596"
PL = "PL/ST/12/2026"


def run_16(surplus_sale=False):
    return S.stores_eligibility(F.stores_notices(surplus_sale))


def run_17(second_consignee=False, overallocate=False):
    return S.consignee_allocations(F.consignee_items(second_consignee, overallocate))


def run_18(different_periods=False):
    return S.rate_contract(F.RATE_CONTRACT, F.rc_orders(different_periods))


def run_19(reusable_title=False, extra=()):
    return S.disposal_auctions(F.unit_feed(reusable_title) + list(extra))


def run_20(login_schedule=False):
    return S.document_packet(F.PACKET_NOTICES, F.packet_files(login_schedule))


def run_g4(feed=None):
    return S.scrap_and_supply(F.stores_notices(True), feed or F.unit_feed(), F.scrap_schedules(), F.RATE_CONTRACT,
                              F.rc_orders(), F.PACKET_NOTICES, F.packet_files())


class TestB07_16(B07Case):
    """B07.16 Replacement supplies count as stores procurement only when the railway is the buyer."""

    def test_a_original(self):
        out = run_16()
        self.assertEqual(out["notices"]["BB-STR-21-2026"], {"unit": "DIV-CR-BB", "class": "stores-procurement",
                                                            "basis": ["NIT-1", "NIT-5"]})
        self.assertEqual(out["stores_count"], {"DIV-CR-BB": 1, "WS-CR-PL": 1})
        self.assertEqual(digest(out), D16)

    def test_b_changed(self):
        original = run_16()
        out = run_16(surplus_sale=True)
        self.assertEqual(out["notices"]["BB-SALE-03-2026"], {"unit": "DIV-CR-BB", "class": "excluded-sale",
                                                             "basis": ["SC-1"]})
        self.assertEqual(out["stores_count"], original["stores_count"])
        self.assertEqual(out["notices"]["BB-STR-21-2026"], original["notices"]["BB-STR-21-2026"])
        self.assertEqual(out["notices"][PL], original["notices"][PL])
        undelivered = F.stores_notices()
        del undelivered[1]["schedule"]["delivery_clause"]
        held = S.stores_eligibility(undelivered)
        self.assertEqual((held["notices"][PL]["class"], held["stores_count"]["WS-CR-PL"]), ("no-delivery-terms", 0))

    def test_a_replay(self):
        self.assert_replay("b07-16", run_16, D16)


class TestB07_17(B07Case):
    """B07.17 Changing one item's destinations leaves other items' quantities and consignees intact."""

    def test_a_original(self):
        out = run_17()
        self.assertEqual(out["allocations"], {"SCH-1/1/CON-BB-DEPOT": 80, "SCH-1/1/CON-PA-DEPOT": 40,
                                              "SCH-1/2/CON-BB-DEPOT": 50, "SCH-1/3/CON-NGP-DEPOT": 60})
        self.assertEqual(out["mismatches"], [])
        self.assertEqual(digest(out), D17)

    def test_b_changed(self):
        original = run_17()
        out = run_17(second_consignee=True)
        self.assertEqual(out["items"]["SCH-1/3"], {"line_total": 60, "allocated": 60, "balanced": True,
                                                   "consignees": ["CON-NGP-DEPOT", "CON-SUR-DEPOT"]})
        for line in ("SCH-1/1", "SCH-1/2"):
            self.assertEqual(out["items"][line], original["items"][line])
        self.assertEqual({k: v for k, v in out["allocations"].items() if not k.startswith("SCH-1/3/")},
                         {k: v for k, v in original["allocations"].items() if not k.startswith("SCH-1/3/")})
        self.assertEqual(run_17(second_consignee=True, overallocate=True)["mismatches"], ["SCH-1/3"])
        dup = F.consignee_items()
        dup[0]["allocations"].append({"consignee": "CON-BB-DEPOT", "qty": 1})
        err = self.rejected(S.consignee_allocations, dup)
        self.assertEqual((err.reason, err.detail), ("duplicate-allocation", {"key": "SCH-1/1/CON-BB-DEPOT"}))

    def test_a_replay(self):
        self.assert_replay("b07-17", run_17, D17)


class TestB07_18(B07Case):
    """B07.18 A rate contract's validity end never becomes a single order's delivery deadline."""

    def test_a_original(self):
        out = run_18()
        self.assertEqual({k: v["delivery_deadline"] for k, v in out["orders"].items()},
                         {"PO-1001": "2026-08-09", "PO-1002": "2026-10-31", "PO-1003": None})
        self.assertEqual(out["orders"]["PO-1003"]["basis"], "no-delivery-term")
        self.assertEqual(out["framework"]["valid_to"], "2027-03-31")
        self.assertEqual(digest(out), D18)

    def test_b_changed(self):
        original = run_18()
        out = run_18(different_periods=True)
        self.assertEqual(out["orders"]["PO-1002"]["delivery_deadline"], "2026-11-30")
        self.assertEqual(out["orders"]["PO-1001"], original["orders"]["PO-1001"])
        self.assertEqual(out["orders"]["PO-1003"], original["orders"]["PO-1003"])
        self.assertEqual(out["framework"], original["framework"])
        self.assertNotIn("2027-03-31", [o["delivery_deadline"] for o in out["orders"].values()])
        late = F.rc_orders() + [{"order": "PO-1009", "rc": "RC/CR/BB/2026/04", "date": "2027-04-02", "delivery_days": 30}]
        err = self.rejected(S.rate_contract, F.RATE_CONTRACT, late)
        self.assertEqual((err.reason, err.detail["order"]), ("order-outside-validity", "PO-1009"))

    def test_a_replay(self):
        self.assert_replay("b07-18", run_18, D18)


class TestB07_19(B07Case):
    """B07.19 A scrap disposal auction adds no eligible supply invitation to the unit's purchase totals."""

    def test_a_original(self):
        out = run_19()
        self.assertEqual(out["units"]["DIV-CR-BB"], {"eligible_invitations": ["BB-STR-21-2026"],
                                                     "excluded_auctions": ["AUC-BB-0091"], "purchase_total": 1})
        self.assertEqual(out["units"]["WS-CR-PL"]["excluded_auctions"], ["AUC-PL-0012"])
        self.assertEqual(out["unclassified"], [])
        self.assertEqual(digest(out), D19)

    def test_b_changed(self):
        original = run_19()
        self.assertTrue(F.unit_feed(True)[1]["title"].startswith("Reusable stores"))
        out = run_19(reusable_title=True)
        self.assertEqual(out["units"]["DIV-CR-BB"]["purchase_total"], 1)
        self.assertEqual(out["units"]["DIV-CR-BB"]["excluded_auctions"], ["AUC-BB-0091"])
        self.assertEqual(out["units"]["WS-CR-PL"], original["units"]["WS-CR-PL"])
        relabelled = {"id": "AUC-BB-0092", "unit": "DIV-CR-BB", "title": "Reusable stores: released sleepers",
                      "catalogue": "tender", "payment": "The successful bidder shall pay the sale value to the Railway."}
        out2 = run_19(extra=[relabelled])
        self.assertEqual(out2["units"]["DIV-CR-BB"]["excluded_auctions"], ["AUC-BB-0091", "AUC-BB-0092"])
        self.assertEqual(out2["units"]["DIV-CR-BB"]["purchase_total"], 1)
        silent = dict(relabelled, id="AUC-BB-0093", payment="Terms as per catalogue.")
        self.assertEqual(run_19(extra=[silent])["unclassified"], ["AUC-BB-0093"])

    def test_a_replay(self):
        self.assert_replay("b07-19", run_19, D19)


class TestB07_20(B07Case):
    """B07.20 A listed but inaccessible schedule leaves the packet incomplete and the invitation identifiable."""

    def test_a_original(self):
        out = run_20()
        self.assertEqual((out[PL]["complete"], out[PL]["identifiable"], out[PL]["missing"]), (True, True, []))
        self.assertEqual(digest(out), D20)

    def test_b_changed(self):
        original = run_20()
        out = run_20(login_schedule=True)
        self.assertEqual((out[PL]["complete"], out[PL]["identifiable"]), (False, True))
        self.assertEqual(out[PL]["missing"], ["Schedule B - Consignees"])
        self.assertEqual(out[PL]["files"]["Schedule B - Consignees"], "inaccessible-login")
        self.assertEqual(out[PL]["files"]["NIT"], "available")
        self.assertEqual(out["BB-STR-21-2026"], original["BB-STR-21-2026"])
        files = F.packet_files()
        del files[PL]["Special conditions"]
        files[PL]["Corrigendum 1"] = {"kind": "pdf", "access": "public"}
        absent = S.document_packet(F.PACKET_NOTICES, files)[PL]
        self.assertEqual((absent["files"]["Special conditions"], absent["unexpected"]), ("absent", ["Corrigendum 1"]))

    def test_a_replay(self):
        self.assert_replay("b07-20", run_20, D20)


class TestGroupB07_4(B07Case):
    """B07-4 A sale of scrap stays distinct from procurement of supplies."""

    def test_group(self):
        out = run_g4()
        self.assertEqual(out["procurement"], ["BB-STR-21-2026", PL])
        self.assertEqual(out["sales"], ["AUC-BB-0091", "AUC-PL-0012", "BB-SALE-03-2026"])
        self.assertEqual(out["purchase_totals"], {"DIV-CR-BB": 1, "WS-CR-PL": 1})
        self.assertEqual(list(out["allocated"]), ["BB-STR-21-2026"])
        self.assertEqual(out["schedules_ignored"], ["AUC-BB-0091"])
        self.assertEqual(out["packets"], ["BB-STR-21-2026", PL])
        relabel = F.unit_feed(True)
        relabel[0] = dict(relabel[0], id="BB-SALE-03-2026")
        err = self.rejected(run_g4, feed=relabel)
        self.assertEqual((err.reason, err.detail), ("sale-counted-as-procurement", {"refs": ["BB-SALE-03-2026"]}))
        self.assert_replay("b07-g4", run_g4, DG4)
