"""B06 group 3 (bid capture): A, B and A-prime runs on synthetic buyer PDFs, notices, revisions and documents."""
from v3.b06 import capture as K
from v3.b06 import fixtures as F
from v3.b06.common import Rejected, digest
from v3.b06.tests.base import B06Case

D11 = "8760a78384f07b1d299249f6f6faaaaa4f22c5d183c6d15152cb0d4746dbe95a"
D12 = "3eec67a9079a3c727496ec41070e1be2a20b5eac2d4fa506f4a1e3628db92df7"
D13 = "d7bb3afee30e5cec02ad93ce9e0f8421eb3d27cfda7985fde755edf2a297d083"
D14 = "0e1e30382746bba0ecb2c9360984633d627706add992edaa5f606fd76bc868c4"
D15 = "27ce0fcefdc029f6fec6120eb56125baae618204f9082f6fac59c2ee22ae0bf3"
DG3 = "bcb9117438431fcb4b13513228508e8d1f1ee958e495220a00639072f5055269"
REF = {"reference": "SYN/BUYER/STORES/2026/118", "line": 2}
OTHER_BID = "GEM/2026/B/9900316"


def run_11(broken=False):
    return {"main": K.scan_pdf(F.buyer_pdf(broken)), "other": K.scan_pdf(F.second_pdf())}


def run_12(products=False):
    return [K.classify_notice(F.bid_notice()), K.classify_notice(F.seller_notice(products))]


def run_13(revs=()):
    state = K.open_bid(F.CLOCK_BID, F.PUBLISHED, F.FIRST_CLOSE)
    for rev in revs:
        state, _ = K.revise(state, rev)
    return state


def run_14(custom=False):
    return [K.solicitation(F.service_bid(custom)), K.solicitation(F.other_service_bid())]


def run_15(extra=()):
    reg = {}
    for doc in [F.bid_document(), F.bid_document(bid=OTHER_BID)] + list(extra):
        reg, _, _ = K.cite(reg, doc)
    return reg


class TestB06_11(B06Case):
    """B06.11 A bid number found only inside a buyer PDF is kept with its page and nearby buyer reference."""

    def test_a_original(self):
        out = run_11()
        self.assertEqual(out["main"], [{"doc": "SYN-BUYER-DOC-118", "page": 2, "lines": [4], "token": F.PDF_BID,
                                        "raw": F.PDF_BID, "joined": False, "status": "exact", "near": REF}])
        self.assertEqual(out["other"][0]["token"], "GEM/2026/B/9900312")
        self.assertEqual(digest(out), D11)

    def test_b_changed(self):
        original, broken = run_11(), run_11(broken=True)
        self.assertEqual(broken["main"], [{"doc": "SYN-BUYER-DOC-118", "page": 2, "lines": [4, 5], "token": F.PDF_BID,
                                           "raw": "GEM/2026/B/99\n00311", "joined": True, "status": "needs-review",
                                           "near": REF}])
        self.assertNotIn("GEM/2026/B/99", [t["token"] for t in broken["main"]])
        whole = {"doc_id": "SYN-WHOLE-AT-EOL", "permitted": True, "synthetic": True,
                 "pages": [["bid " + F.PDF_BID, "2. Delivery within 30 days"]]}
        self.assertEqual([(t["token"], t["joined"], t["status"]) for t in K.scan_pdf(whole)],
                         [(F.PDF_BID, False, "exact")])
        self.assertEqual(broken["other"], original["other"])
        closed = dict(F.buyer_pdf(), permitted=False)
        with self.assertRaises(Rejected) as caught:
            K.scan_pdf(closed)
        self.assertEqual(caught.exception.reason, "document-not-permitted")

    def test_a_replay(self):
        self.assert_replay("b06-11", run_11, D11)


class TestB06_12(B06Case):
    """B06.12 A vendor-onboarding notice listing products is never indexed as a bid."""

    def test_a_original(self):
        bid, seller = run_12()
        self.assertEqual((bid["kind"], bid["event"], bid["bids"]), ("invitation", True, [F.PDF_BID]))
        self.assertEqual((bid["category"], bid["audience"]), ("Laboratory Chemicals",
                                                              "All registered sellers; MSE preference applies"))
        self.assertEqual((seller["kind"], seller["event"], seller["audience"]),
                         ("seller-registration", False, "Startups and MSEs"))
        self.assertEqual(digest(run_12()), D12)

    def test_b_changed(self):
        original, (bid, seller) = run_12(), run_12(products=True)
        self.assertEqual(seller["category"], bid["category"])
        self.assertEqual(seller["item"], "Analytical reagents, glassware, solvents")
        self.assertEqual((seller["kind"], seller["event"], seller["reason"], seller["bids"]),
                         ("seller-registration", False, "no-invitation-to-bid", []))
        self.assertEqual(bid, original[0])

    def test_a_replay(self):
        self.assert_replay("b06-12", run_12, D12)


class TestB06_13(B06Case):
    """B06.13 Close-time reissues append history; the first publication time never moves."""

    def test_a_original(self):
        out = run_13()
        self.assertEqual((out["published_at"], out["current_close"], len(out["closes"])),
                         (F.PUBLISHED, F.FIRST_CLOSE, 1))
        self.assertEqual(digest(out), D13)

    def test_b_changed(self):
        original, revs = run_13(), F.same_day_reissues()
        out = run_13(revs)
        self.assertEqual(out["published_at"], F.PUBLISHED)
        self.assertEqual([r["rev_id"] for r in out["closes"]], ["ORIGINAL", "SYN-REV-1", "SYN-REV-2"])
        self.assertEqual(out["current_close"], "2026-12-29T13:00:00+05:30")
        self.assertEqual(out["closes"][0], original["closes"][0])
        self.assertEqual(K.revise(out, revs[1]), (out, "duplicate"))
        for field, reason in (("published_at", "publication-immutable"), ("closes_at", "revision-id-conflict")):
            bad = dict(revs[0], field=field, value="2026-12-20T10:00:00+05:30")
            with self.assertRaises(Rejected) as caught:
                K.revise(out, bad)
            self.assertEqual(caught.exception.reason, reason)

    def test_a_replay(self):
        self.assert_replay("b06-13", run_13, D13)


class TestB06_14(B06Case):
    """B06.14 Switching to a custom form changes the format field only, not what is being bought."""

    def test_a_original(self):
        out = run_14()
        self.assertEqual((out[0]["subject"], out[0]["format"]),
                         ("Housekeeping and facility management services at the institute campus", "standard-services"))
        self.assertEqual(digest(out), D14)

    def test_b_changed(self):
        original, custom = run_14(), run_14(custom=True)
        self.assertEqual(custom[0]["subject"], original[0]["subject"])
        self.assertEqual((custom[0]["format"], original[0]["format"]), ("custom-services", "standard-services"))
        self.assertEqual(custom[1], original[1])
        with self.assertRaises(Rejected) as caught:
            K.solicitation(dict(F.service_bid(), heading="Expression of Interest"))
        self.assertEqual(caught.exception.reason, "unknown-solicitation-format")

    def test_a_replay(self):
        self.assert_replay("b06-14", run_14, D14)


class TestB06_15(B06Case):
    """B06.15 A replacement bid document keeps the original issued copy's reference and version history."""

    def test_a_original(self):
        out = run_15()
        self.assertEqual([(v["version"], v["issued_on"], v["predecessor"]) for v in out[F.CLOCK_BID]],
                         [("v1", "2026-12-05", None)])
        self.assertEqual(out[F.CLOCK_BID][0]["digest"], "b8cfcb32142f51a35a2801d80da4c1d2d758965611fc104bca2722e4e1493833")
        self.assertEqual(digest(out), D15)

    def test_b_changed(self):
        original, out = run_15(), run_15([F.bid_document(revised=True)])
        chain = out[F.CLOCK_BID]
        self.assertEqual([(v["version"], v["filename"], v["predecessor"]) for v in chain],
                         [("v1", "GeM-Bidding-9900313.pdf", None), ("v2", "GeM-Bidding-9900313.pdf", "v1")])
        self.assertEqual(chain[0], original[F.CLOCK_BID][0])
        self.assertNotEqual(chain[1]["digest"], chain[0]["digest"])
        self.assertEqual(out[OTHER_BID], original[OTHER_BID])
        self.assertEqual(K.cite(out, F.bid_document()), (out, "duplicate", "v1"))

    def test_a_replay(self):
        self.assert_replay("b06-15", run_15, D15)


def run_g3():
    return K.build_index([F.bid_notice(), F.seller_notice(products=True)], [F.buyer_pdf(), F.second_pdf()])


class TestGroupB06_3(B06Case):
    """B06-3 A seller registration page, even with a product list, never enters the bid index."""

    def test_group_check(self):
        out = run_g3()
        self.assertEqual(sorted(out["index"]), [F.PDF_BID, "GEM/2026/B/9900312"])
        self.assertEqual(out["excluded"], [{"id": "SYN-NOTICE-SELLER-1", "kind": "seller-registration",
                                            "reason": "no-invitation-to-bid"}])
        sources = [s for row in out["index"].values() for s in row["sources"]]
        self.assertNotIn("SYN-NOTICE-SELLER-1", [s.get("notice") for s in sources])
        self.assertEqual(len(out["index"][F.PDF_BID]["sources"]), 2)
        self.assert_replay("b06-g3", run_g3, DG3)
