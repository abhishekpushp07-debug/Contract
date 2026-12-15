"""B23 group 2 (Gujarat): A, B and A-prime runs on synthetic nProcure tenants, bids, estates and corrections."""
from v3.b23 import checks as C
from v3.b23 import fixtures as F
from v3.b23 import gujarat as G
from v3.b23.common import digest
from v3.b23.tests.base import B23Case

D06 = "1660842a309e3504425d158bea627ac65ef68a2db3e4a47658bb46b4de7bf521"
D07 = "1438ee112f4bc352c448aed5c2d9bdb71d5f4f021358a33074c9153b6a9784d3"
D08 = "2e8a3d0862f15d4fc0a2b69701a4470c7ab26995813c5c72da531d98079656b0"
D09 = "e841e97a818fe7d4443317e524f5a872ec84e2fd95a4ede45427a3f774b76088"
D10 = "bb9921032277d7a69d1c64289e60adc9b45e685c56dca7b2c0349047ca665d34"
DG2 = "7655973341d42b01370545a0599f28b543f58ae8d4a4e91cd3c6795560fe5a42"
STATE, SURAT = "gujarat.nprocure.invalid", "surat.nprocure.invalid"


def run_06(state_503=False):
    return G.tenant_access(F.GJ_TENANTS, F.gj_probes(state_503))


def run_07(branded=False):
    return [G.bid_buyer(b, F.REGISTRY, F.OFFICERS, F.PLATFORMS) for b in (F.gj_bid(branded), F.GJ_SIBLING_BID)]


def run_08(spec_only=False):
    return [G.estate_contract(F.estate_contract(spec_only), F.REGISTRY),
            G.estate_contract(F.GMDC_CONTRACT, F.REGISTRY)]


def run_09(extended=False, history=True):
    return G.municipal_reconcile(F.smc_register(extended), F.SMC_DIVISION_ROWS,
                                 F.smc_history(extended) if history else [])


def run_10(repost=False):
    return G.correction_events(F.correction_posts(repost))


def run_g2():
    return C.group2()


class TestB23_06(B23Case):
    """B23.06 Surat's nProcure tenant qualifies on its own while the state host stays unresolved after a 503."""

    def test_a_original(self):
        out = run_06()
        self.assertEqual({h: v["outcome"] for h, v in out.items()}, {STATE: "qualified", SURAT: "qualified"})
        self.assertEqual(out[STATE]["successes"], [{"at": "2026-11-09T10:00:00+05:30", "own_notice": True}])
        self.assertEqual(digest(out), D06)

    def test_b_changed(self):
        original = run_06()
        out = run_06(state_503=True)
        self.assertEqual(out[STATE]["outcome"], "unresolved")
        self.assertEqual(out[STATE]["errors"], [{"at": "2026-11-09T10:00:00+05:30", "status": 503}])
        self.assertEqual(out[STATE]["successes"], [])
        self.assertEqual(out[SURAT], original[SURAT])
        self.assertEqual(out[SURAT]["outcome"], "qualified")
        probes = F.gj_probes() + [{"url": "https://www.surat.nprocure.invalid/search", "at": "2026-11-09T10:06:00+05:30",
                                   "status": 200, "found": []}]
        err = self.rejected(G.tenant_access, F.GJ_TENANTS, probes)
        self.assertEqual((err.reason, err.detail), ("unknown-host", {"host": "www.surat.nprocure.invalid"}))

    def test_a_replay(self):
        again = self.assert_replay("b23-06", run_06, D06,
                                   between=lambda: run_06(state_503=True))
        self.assertEqual(again[SURAT]["outcome"], "qualified")


class TestB23_07(B23Case):
    """B23.07 The issuing department stays the buyer when the page heading shows only the platform brand."""

    def test_a_original(self):
        bid, sibling = run_07()
        self.assertEqual((bid["buyer"], bid["office"], bid["platform"], bid["heading_mentions"]),
                         ("GJ-RNB", "GJ-RNB-EE3", "nProcure", []))
        self.assertEqual((sibling["buyer"], sibling["office"]), ("GJ-NWR", "GJ-NWR-SE2"))
        self.assertEqual(digest(run_07()), D07)

    def test_b_changed(self):
        original = run_07()
        bid, sibling = run_07(branded=True)
        self.assertEqual((bid["buyer"], bid["office"], bid["platform"]), ("GJ-RNB", "GJ-RNB-EE3", "nProcure"))
        self.assertEqual(bid["heading_mentions"], ["SYN-NPROCURE"])
        self.assertEqual(sibling, original[1])
        trial = dict(F.gj_bid(), attached_bid={"department": "nProcure", "officer": "Helpdesk"})
        err = self.rejected(G.bid_buyer, trial, F.REGISTRY, F.OFFICERS, F.PLATFORMS)
        self.assertEqual((err.reason, err.detail["entity"]), ("platform-as-buyer", "SYN-NPROCURE"))

    def test_a_replay(self):
        again = self.assert_replay("b23-07", run_07, D07,
                                   between=lambda: run_07(branded=True))
        self.assertEqual(again[0]["buyer"], "GJ-RNB")


class TestB23_08(B23Case):
    """B23.08 The corporation that signs an estate supply deal is the buyer; a board named in the spec is not."""

    def test_a_original(self):
        estate, gmdc = run_08()
        self.assertEqual((estate["buyer"], estate["roles"], estate["mentions"]),
                         ("GJ-GIDC", {"water-supply": ["GJ-WSB"]}, {}))
        self.assertEqual(gmdc["buyer"], "GJ-GMDC")
        self.assertEqual(digest(run_08()), D08)

    def test_b_changed(self):
        original = run_08()
        estate, gmdc = run_08(spec_only=True)
        self.assertEqual((estate["buyer"], estate["roles"], estate["mentions"]), ("GJ-GIDC", {}, {"spec": ["GJ-WSB"]}))
        self.assertEqual(gmdc, original[1])
        both = dict(F.estate_contract(), signatory="Synthetic Gujarat Industrial Development Corporation with "
                                                   "Synthetic Gujarat Water Supply Board")
        err = self.rejected(G.estate_contract, both, F.REGISTRY)
        self.assertEqual((err.reason, err.detail["found"]), ("binding-clause-not-unique", ["GJ-GIDC", "GJ-WSB"]))

    def test_a_replay(self):
        again = self.assert_replay("b23-08", run_08, D08,
                                   between=lambda: run_08(spec_only=True))
        self.assertEqual(again[0]["buyer"], "GJ-GIDC")


class TestB23_09(B23Case):
    """B23.09 A Surat deadline mismatch searches municipal amendments before any missing-division verdict."""

    def test_a_original(self):
        out = run_09()
        self.assertEqual([r["status"] for r in out["rows"]], ["matched", "matched"])
        self.assertEqual(out["amendment_searches"], [])
        self.assertEqual(digest(out), D09)

    def test_b_changed(self):
        original = run_09()
        out = run_09(extended=True)
        row = out["rows"][0]
        self.assertEqual((row["status"], row["amendment"], row["division_cutoff"]),
                         ("division-stale-amended", "SMC/HYD/2026/41/A1", "2026-12-01T18:00:00+05:30"))
        self.assertEqual(out["amendment_searches"], ["SMC/HYD/2026/41"])
        self.assertEqual(out["rows"][1], original["rows"][1])
        bare = run_09(extended=True, history=False)
        self.assertEqual(bare["rows"][0]["status"], "cutoff-mismatch-unexplained")
        self.assertEqual(bare["amendment_searches"], ["SMC/HYD/2026/41"])

    def test_a_replay(self):
        again = self.assert_replay("b23-09", run_09, D09,
                                   between=lambda: run_09(extended=True))
        self.assertEqual(again["amendment_searches"], [])


class TestB23_10(B23Case):
    """B23.10 Gujarati and English versions of one correction give one change carrying both texts."""

    def test_a_original(self):
        out = run_10()
        self.assertEqual(out["count"], 2)
        seven = out["events"][0]
        self.assertEqual((seven["number"], seven["field"], seven["value"]), ("7/2026", "bid_due", "15/01/2027"))
        self.assertEqual([(s["lang"], s["raw_value"], s["files"]) for s in seven["sources"]],
                         [("en", "15/01/2027", ["smc-corr-7-en.pdf"]), ("gu", "૧૫/૦૧/૨૦૨૭", ["smc-corr-7-gu.pdf"])])
        self.assertEqual(digest(out), D10)

    def test_b_changed(self):
        original = run_10()
        out = run_10(repost=True)
        self.assertEqual(out["count"], 2)
        seven = out["events"][0]
        self.assertEqual(seven["event"], original["events"][0]["event"])
        self.assertEqual([s["lang"] for s in seven["sources"]], ["en", "gu"])
        self.assertEqual(seven["sources"][0]["files"], ["corrigendum_7_translated.pdf", "smc-corr-7-en.pdf"])
        self.assertEqual(seven["sources"][1], original["events"][0]["sources"][1])
        self.assertEqual(out["events"][1], original["events"][1])
        posts = F.correction_posts()
        posts[0] = dict(posts[0], value="૧૬/૦૧/૨૦૨૭")
        err = self.rejected(G.correction_events, posts)
        self.assertEqual((err.reason, err.detail["values"]), ("correction-conflict", ["16/01/2027", "15/01/2027"]))

    def test_a_replay(self):
        again = self.assert_replay("b23-10", run_10, D10,
                                   between=lambda: run_10(repost=True))
        self.assertEqual(again["count"], 2)


class TestGroupB23_2(B23Case):
    """B23-2 The nProcure operator is never the purchasing department across all five controls."""

    def test_group_check(self):
        out = run_g2()
        self.assertEqual(out["buyers"], ["GJ-GIDC", "GJ-NWR", "GJ-RNB", "GJ-SMC"])
        self.assertEqual(out["platforms"], ["nProcure"])
        self.assertNotIn("SYN-NPROCURE", out["buyers"])
        self.assertFalse(out["platform_is_buyer"])
        self.assertEqual(out["platform_buyer_trial"], "platform-as-buyer")
        self.assertEqual(out["tenant_outcomes"], {STATE: "qualified", SURAT: "qualified"})
        self.assert_group_replay("B23-2", run_g2, DG2)
