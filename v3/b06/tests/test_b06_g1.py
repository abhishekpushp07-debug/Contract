"""B06 group 1 (channel decision): A, B and A-prime runs on synthetic GeM searches, copies, routes and terms."""
from v3.b06 import channel as C
from v3.b06 import fixtures as F
from v3.b06.common import Rejected, digest
from v3.b06.tests.base import B06Case

D01 = "adb1f3ccfe9749dc4c2fb9bc9bb1cf91c911b7c5a2b1946b0b1062bc77cbde18"
D02 = "3998ba8c29471e7613c441b84f8fef07bce01e9d37ed01725b809dad9f6663d2"
D03 = "01ff13222a70289333610b3c71ee632947c26d4c85b246ad40ce5ff45f3e7006"
D04 = "376d9eba2f3c45b26bc9b52c1ef0a7784dc8bd8e63a8867a9754583b63f9afd0"
D05 = "8f7306fe863befee5aeeb78e996f5c56f2731312b6836a0fc46e184ca9acafbe"
DG1 = "7362489b84bd9b0311db6c4b77e0e657c0b9982c7caeb66f89309ad8b0977179"
BID, RA = F.BID_ROUTE["id"], F.RA_ROUTE["id"]
T1, T2 = "2026-12-10T09:00:00Z", "2026-12-10T10:00:00Z"
IREL = ("IREL (India) Limited", "OSCOM", "SYN-IREL-PUR-0042")


def run_01():
    records = [C.visibility_check(F.bid_search())]
    return {"records": records, "irel_bid_route": C.visibility(records, F.IREL_BID, BID),
            "irel_ra_route": C.visibility(records, F.IREL_BID, RA),
            "other_bid": C.visibility(records, "GEM/2026/B/9900103", BID)}


def run_02(stale=False):
    return C.compare_copies(F.copy_rows(stale))


def run_03(expire=None):
    board = C.new_board([F.BID_ROUTE, F.RA_ROUTE])
    for at in (T1, T2):
        for rid in (BID, RA):
            board = C.check_route(board, F.route_response(rid, at, expired=(at == T2 and rid == expire)))
    return board


def run_04(storage=True):
    return C.data_use(F.gem_terms(storage), F.GEM_ASSETS, F.USES, F.AT, F.ACTIONS)


def run_05(extra=()):
    return C.pair_references([F.irel_entry()] + list(extra))


class TestB06_01(B06Case):
    """B06.01 A public search result shows visibility only for the observed bid on that route."""

    def test_a_original(self):
        out = run_01()
        rec = out["records"][0]
        self.assertEqual((rec["route"], rec["url"], rec["observed_at"]),
                         (BID, "https://gem.invalid/bidlists", "2026-12-10T09:30:00Z"))
        self.assertEqual(rec["params"], {"category": "SYN-CAT-RARE-EARTH-PROCESSING", "page": 1,
                                         "sort": "bid-end-date-asc"})
        self.assertEqual(rec["result_ids"], ["SYN-RES-0001", "SYN-RES-0002"])
        self.assertEqual(out["irel_bid_route"]["status"], "observed")
        self.assertEqual(out["irel_ra_route"]["status"], "unobserved")
        self.assertEqual(out["other_bid"]["status"], "unobserved")
        self.assertEqual(digest(out), D01)

    def test_b_changed(self):
        ledger = self.ledger()
        first = run_01()["records"][0]
        self.assertEqual(ledger.put(first["id"], first), "written")
        receipt = ledger.bytes()
        empty = C.visibility_check(F.empty_other_category())
        self.assertEqual((empty["outcome"], empty["bids"], empty["params"]["page"]), ("empty-page-unverified", [], 3))
        self.assertNotEqual(empty["id"], first["id"])
        both = [first, empty]
        self.assertEqual(C.category_absence(both, "SYN-CAT-OFFICE-FURNITURE"),
                         {"category": "SYN-CAT-OFFICE-FURNITURE", "status": "not-established", "pages": [3]})
        self.assertEqual(C.visibility(both, F.IREL_BID, BID)["records"], [first["id"]])
        self.assertEqual(C.visibility(both, F.IREL_BID, RA)["status"], "unobserved")
        self.assertEqual(C.visibility(both, "GEM/2026/B/9900103", BID)["status"], "unobserved")
        self.assertEqual(ledger.put(empty["id"], empty), "written")
        self.assertTrue(ledger.bytes().startswith(receipt))
        self.assertEqual(ledger.put(first["id"], first), "duplicate")
        with self.assertRaises(Rejected) as caught:
            C.visibility_check(F.bid_search(rows=[{"result_id": "SYN-RES-0009", "bid": "8292996"}]))
        self.assertEqual(caught.exception.reason, "not-a-full-gem-number")

    def test_a_replay(self):
        self.assert_replay("b06-01", run_01, D01)


class TestB06_02(B06Case):
    """B06.02 Feed, buyer and CPPP copies are compared per field; a shared stale upstream counts once."""

    def test_a_original(self):
        out = run_02()[F.COPY_BID]
        close = out["fields"]["closes_at"]
        self.assertEqual(close["state"], "agree")
        self.assertEqual((close["values"][0]["copies"], close["values"][0]["independent"]), (3, 2))
        self.assertEqual(close["values"][0]["inherited"], ["cppp-mirror"])
        self.assertEqual((out["disputed"], out["inherited_discrepancies"]), ([], []))
        self.assertEqual(digest(run_02()), D02)

    def test_b_changed(self):
        original, stale = run_02(), run_02(stale=True)
        close = stale[F.COPY_BID]["fields"]["closes_at"]
        self.assertEqual(close["state"], "disputed")
        self.assertEqual([(v["value"], v["copies"], v["independent"], v["upstreams"]) for v in close["values"]],
                         [("2026-12-21T15:00+05:30", 2, 1, ["gem-feed@rev1"]),
                          ("2026-12-28T15:00+05:30", 1, 1, ["buyer-file:SYN-BUYER-NIT-17"])])
        self.assertEqual(stale[F.COPY_BID]["inherited_discrepancies"], ["cppp-mirror"])
        self.assertEqual(stale[F.COPY_BID]["fields"]["title"]["state"], "agree")
        self.assertEqual(stale[F.SIBLING_BID], original[F.SIBLING_BID])
        rows = F.copy_rows()
        rows[0].pop("grant")
        with self.assertRaises(Rejected) as caught:
            C.compare_copies(rows)
        self.assertEqual((caught.exception.reason, caught.exception.detail), ("feed-row-not-permitted",
                                                                              {"bid": F.COPY_BID}))

    def test_a_replay(self):
        self.assert_replay("b06-02", run_02, D02)


class TestB06_03(B06Case):
    """B06.03 Bid and reverse-auction routes keep separate status when either becomes inaccessible."""

    def test_a_original(self):
        out = run_03()
        for rid in (BID, RA):
            self.assertEqual((out[rid]["state"], out[rid]["last_success"], out[rid]["reason"]), ("ok", T2, None))
        self.assertEqual((out[BID]["kind"], out[RA]["kind"]), ("bid", "reverse_auction"))
        self.assertEqual(digest(out), D03)

    def test_b_changed(self):
        original, expired = run_03(), run_03(expire=RA)
        self.assertEqual(expired[RA], {"kind": "reverse_auction", "state": "inaccessible", "last_check": T2,
                                       "last_success": T1, "reason": "session-expired"})
        self.assertEqual(expired[BID], original[BID])
        other = run_03(expire=BID)
        self.assertEqual((other[BID]["state"], other[BID]["last_success"]), ("inaccessible", T1))
        self.assertEqual(other[RA], original[RA])
        with self.assertRaises(Rejected) as caught:
            C.check_route(original, F.route_response("gem-award-search", T2))
        self.assertEqual(caught.exception.reason, "unknown-route")

    def test_a_replay(self):
        self.assert_replay("b06-03", run_03, D03)


class TestB06_04(B06Case):
    """B06.04 A public document link gives no authority to retain or redistribute the file."""

    def test_a_original(self):
        out = run_04()
        pdf = out["bid-pdf"]
        self.assertEqual({u: (d["status"], d["reason"]) for u, d in pdf.items()},
                         {"view": ("allow", "granted"), "extraction": ("allow", "granted"),
                          "retention": ("allow", "granted"), "reuse": ("pending", "no_grant")})
        self.assertEqual(pdf["retention"]["terms"], ["t-retain-doc"])
        self.assertEqual(digest(out), D04)

    def test_b_changed(self):
        original, link_only = run_04(), run_04(storage=False)
        pdf = link_only["bid-pdf"]
        self.assertTrue(F.GEM_ASSETS[0]["public"])
        self.assertEqual((pdf["view"]["status"], pdf["view"]["terms"]), ("allow", ["t-link-doc"]))
        self.assertEqual((pdf["retention"]["status"], pdf["retention"]["reason"]), ("pending", "no_grant"))
        self.assertEqual((pdf["reuse"]["status"], pdf["reuse"]["reason"]), ("pending", "no_grant"))
        self.assertEqual(C.gate(link_only, "bid-pdf", "view")["action"], "link")
        for use in ("retention", "reuse"):
            with self.assertRaises(Rejected) as caught:
                C.gate(link_only, "bid-pdf", use)
            self.assertEqual((caught.exception.reason, caught.exception.detail["why"]),
                             ("action-not-authorised", "no_grant"))
        self.assertEqual(link_only["bid-list"], original["bid-list"])
        self.assertEqual(pdf["extraction"], original["bid-pdf"]["extraction"])

    def test_a_replay(self):
        self.assert_replay("b06-04", run_04, D04)


class TestB06_05(B06Case):
    """B06.05 IREL's OSCOM entry maps to the GeM number; marketplace verification is marked separately."""

    def test_a_original(self):
        out = run_05()
        pair = out["pairs"]["|".join(IREL)]
        self.assertEqual((pair["bid"], pair["unit"]), (F.IREL_BID, "OSCOM"))
        self.assertEqual(pair["marketplace"], {"state": "unverified", "reason": "marketplace-detail-unavailable"})
        self.assertEqual(pair["citation"]["page"], 1)
        self.assertEqual(out["held"], [])
        seen = C.pair_references([F.irel_entry()], {F.IREL_BID: {"unit": "OSCOM", "observed_at": "2026-12-11T08:00:00Z"}})
        self.assertEqual(seen["pairs"]["|".join(IREL)]["marketplace"]["state"], "verified")
        self.assertEqual(digest(out), D05)

    def test_b_changed(self):
        original, moved = run_05(), run_05([F.irel_other_unit()])
        self.assertEqual(moved["pairs"], original["pairs"])
        self.assertEqual(moved["held"], [{"key": "IREL (India) Limited|Chavara|SYN-IREL-PUR-0042",
                                          "reason": "reference-under-other-unit", "not_assigned": [F.IREL_BID]}])
        self.assertIsNone(C.lookup(moved, "IREL (India) Limited", "Chavara", "SYN-IREL-PUR-0042"))
        self.assertEqual(C.lookup(moved, *IREL), F.IREL_BID)
        both = C.pair_references([F.irel_entry(), F.irel_entry(unit="Chavara")])
        self.assertEqual((both["pairs"], sorted(h["reason"] for h in both["held"])), ({}, ["unit-conflict"] * 2))

    def test_a_replay(self):
        self.assert_replay("b06-05", run_05, D05)


def run_g1():
    records = [C.visibility_check(F.bid_search())]
    board = C.check_route(C.new_board([F.BID_ROUTE, F.RA_ROUTE]), F.route_response(BID, T1))
    uses = run_04()
    return {"visible": C.visibility(records, F.IREL_BID, BID), "route": board[BID],
            "bulk": C.bulk_request(F.gem_terms(), F.BID_ROUTE, F.AT),
            "document": {u: d["status"] for u, d in uses["bid-pdf"].items()},
            "listing": {u: d["status"] for u, d in uses["bid-list"].items()},
            "pairing": run_05()["pairs"]["|".join(IREL)]["marketplace"]}


class TestGroupB06_1(B06Case):
    """B06-1 A publicly visible bid and route still give no bulk listing or mirroring authority."""

    def test_group_check(self):
        out = run_g1()
        self.assertEqual((out["visible"]["status"], out["route"]["state"]), ("observed", "ok"))
        self.assertTrue(F.BID_ROUTE["public"])
        self.assertEqual(out["bulk"], {"bulk-listing": "pending:no_grant", "bulk-mirror": "pending:no_grant"})
        self.assertEqual(out["document"]["reuse"], "pending")
        self.assertEqual(out["listing"], {"view": "allow", "metadata": "allow", "reuse": "pending"})
        self.assertEqual(out["pairing"]["state"], "unverified")
        self.assert_replay("b06-g1", run_g1, DG1)
