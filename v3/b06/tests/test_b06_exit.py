"""B06 exit (offline): bid and buyer comparisons apart, NPL disputes open, a change, an auction link and public-only limits."""
from v3.b06 import channel as C
from v3.b06 import exit_check as E
from v3.b06 import fixtures as F
from v3.b06.tests.base import B06Case

DEXIT = "598cd0c53e51fc955160fbd1468c1fe65fefcc852ec0d3f4be847c2f7b614a61"
BID, RA = F.BID_ROUTE["id"], F.RA_ROUTE["id"]
META = {BID: {"bids": [F.IREL_BID], "observed_at": "2026-12-10T09:30:00Z"},
        RA: {"auctions": ["GEM/2026/R/9900588"], "observed_at": "2026-12-10T09:00:00Z"}}


def board(expire=None):
    out = C.new_board([F.BID_ROUTE, F.RA_ROUTE])
    for at in ("2026-12-10T09:00:00Z", "2026-12-10T10:00:00Z"):
        for rid in (BID, RA):
            out = C.check_route(out, F.route_response(rid, at, expired=(rid == expire and at.endswith("10:00:00Z"))))
    return out


def run_exit(expire=RA, primary=()):
    return E.exit_check(board(expire), {BID: "allow", RA: "allow"}, META, primary)


class TestExitB06(B06Case):
    """B06-exit Separate comparisons, open NPL disputes, a change, an auction link, public-only limits and rollback."""

    def test_exit_offline(self):
        out = run_exit()
        self.assertEqual(out["checks"], {"bid_comparison": True, "buyer_comparison": True, "npl_open": True,
                                         "change_applied": True, "auction_link": True, "public_only": True})
        self.assertTrue(out["offline_pass"])
        self.assertEqual(out["npl"], {"disputed": list(F.NPL_DISPUTED), "refused": 2, "resolved": []})
        self.assertEqual(out["buyer_comparison"], {"irel": ["IREL (India) Limited|OSCOM|SYN-IREL-PUR-0042"],
                                                   "local": "SYN-ULB-0412"})
        self.assertEqual(out["extension"], "met-awaiting-revision")
        self.assertEqual(out["limits"], {"view": "allow", "extraction": "allow", "retention": "pending",
                                         "reuse": "pending"})
        self.assert_replay("b06-exit", run_exit, DEXIT)

    def test_exit_rollback_stops_restricted_route(self):
        out = run_exit()["rollback"]
        self.assertEqual(out[RA], {"collect": False, "state": "stopped", "reasons": ["route-session-expired"],
                                   "metadata": META[RA], "metadata_as_of": "2026-12-10T09:00:00Z"})
        self.assertEqual((out[BID]["state"], out[BID]["metadata_as_of"]), ("running", "2026-12-10T10:00:00Z"))
        denied = E.exit_check(board(), {BID: "pending", RA: "allow"}, META)["rollback"][BID]
        self.assertEqual((denied["state"], denied["reasons"], denied["metadata"]), ("stopped", ["rights-pending"], META[BID]))

    def test_exit_primary_verification_settles_only_its_bid(self):
        primary = [{"bid": F.NPL_DISPUTED[0], "kind": "primary-verification", "value": "2026-12-28T16:00+05:30",
                    "source": "synthetic primary notice"}]
        out = run_exit(primary=primary)
        self.assertEqual(out["npl"], {"disputed": [F.NPL_DISPUTED[1]], "refused": 2, "resolved": [F.NPL_DISPUTED[0]]})
        self.assertTrue(out["checks"]["npl_open"])
        wrong = dict(primary[0], kind="matching-control")
        self.assertEqual(run_exit(primary=[wrong])["npl"]["disputed"], list(F.NPL_DISPUTED))
