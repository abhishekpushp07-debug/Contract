"""B06 group 4 (lifecycle sources): A, B and A-prime runs on synthetic bid/RA links, extensions, cancellations and corrigenda."""
from v3.b06 import fixtures as F
from v3.b06 import lifecycle_src as L
from v3.b06.common import Rejected, digest
from v3.b06.tests.base import B06Case

D16 = "7b562c7f16e6b6a9a866efc6af980d32bdeb88ad9e17e45c76f35ee9ad408186"
D17 = "bc615a622a878d19281eb6acf433faf7fc4ff1d33597620483ff72659e58d8d9"
D18 = "f23b5d7ec0a95bf059568122d7d4838eff526b00a5ff3f85c8186a8de64ba127"
D19 = "a55509e30f26c9474418a41fc0c70e61b2e2208bbf7946cc3298916a179e9bdb"
D20 = "fd67acf3cba720392bd44fb1c6db03473b10a51ea92c4d1f77d699bd12e25259"
DG4 = "2072013291d991dc0b12dd9115d5ca4346cbc269221d4c0129adda951d9ba232"
P1, P2 = "PROC:" + F.LC_BID, "PROC:" + F.LC_OTHER


def run_16(unrelated=False):
    index = L.index_identifiers(F.lifecycle_records(unrelated=unrelated))
    return {"index": index, "bid": L.search(index, F.LC_BID), "ra": L.search(index, F.LC_RA),
            "p1": L.procurement_numbers(index, P1)}


def run_17(link=True):
    return L.lifecycle_stages(F.lifecycle_records(link=link))


def run_18(signals=(), revisions=()):
    return {"ext": L.effective_deadline(F.EXT_BID, F.EXT_CLOSE, F.EXT_CLAUSE, signals, revisions),
            "sibling": L.effective_deadline("GEM/2026/B/9900432", "2026-12-23T15:00:00+05:30", F.EXT_CLAUSE)}


def run_19(snapshots=()):
    return {"bsptcl": L.issuer_cancellation(F.BSPTCL_BID, F.bsptcl_board(), snapshots),
            "sibling": L.issuer_cancellation("GEM/2026/B/9900441", F.bsptcl_board())}


def run_20(swap=False):
    return L.apply_corrigenda(F.CORR_BIDS, F.corrigendum_rows(swap))


class TestB06_16(B06Case):
    """B06.16 The bid number and its related RA number stay separately searchable against one procurement."""

    def test_a_original(self):
        out = run_16()
        self.assertEqual((out["bid"]["procurement"], out["ra"]["procurement"]), (P1, P1))
        self.assertEqual(out["index"][F.LC_RA]["namespace"], "reverse_auction")
        self.assertEqual(out["p1"], [F.LC_BID, F.LC_RA])
        self.assertEqual(digest(out), D16)

    def test_b_changed(self):
        original, out = run_16(), run_16(unrelated=True)
        self.assertEqual(out["p1"], original["p1"])
        self.assertEqual((out["bid"], out["ra"]), (original["bid"], original["ra"]))
        same = L.search(out["index"], F.SAME_SUFFIX_RA)
        self.assertEqual((same["hits"], same["procurement"]), ([F.SAME_SUFFIX_RA], P2))
        bare = L.search(out["index"], "9900411")
        self.assertEqual((bare["hits"], bare["procurement"], bare["ambiguous"]),
                         ([F.LC_BID, F.SAME_SUFFIX_RA], None, True))
        self.assertEqual(out["index"][F.LC_OTHER], original["index"][F.LC_OTHER])

    def test_a_replay(self):
        self.assert_replay("b06-16", run_16, D16)


class TestB06_17(B06Case):
    """B06.17 A reverse auction counts as a later stage of its parent, not a new tender."""

    def test_a_original(self):
        out = run_17()
        self.assertEqual(out["unique_invitations"], 2)
        self.assertEqual([s["stage"] for s in out["stages"][F.LC_BID]], ["bid", "reverse_auction"])
        self.assertEqual(out["held"], [])
        self.assertEqual(digest(out), D17)

    def test_b_changed(self):
        original, out = run_17(), run_17(link=False)
        self.assertEqual(out["held"], [{"number": F.LC_RA, "reason": "no-parent-link"}])
        self.assertEqual([s["stage"] for s in out["stages"][F.LC_BID]], ["bid"])
        self.assertEqual((out["unique_invitations"], out["invitations"]),
                         (original["unique_invitations"], original["invitations"]))
        self.assertEqual(out["stages"][F.LC_OTHER], original["stages"][F.LC_OTHER])
        rows = F.lifecycle_records(link=False)
        self.assertEqual({k: rows[1][k] for k in F.TEXT}, F.TEXT)

    def test_a_replay(self):
        self.assert_replay("b06-17", run_17, D17)


class TestB06_18(B06Case):
    """B06.18 An if-then extension rule moves no end date until a dated revision shows it took effect."""

    def test_a_original(self):
        out = run_18()
        self.assertEqual((out["ext"]["deadline"], out["ext"]["condition"], out["ext"]["revision"]),
                         (F.EXT_CLOSE, "dormant", None))
        self.assertEqual(digest(out), D18)

    def test_b_changed(self):
        original, met = run_18(), run_18([F.participation(2)])
        self.assertEqual((met["ext"]["deadline"], met["ext"]["condition"], met["ext"]["revision"]),
                         (F.EXT_CLOSE, "met-awaiting-revision", None))
        self.assertEqual(met["sibling"], original["sibling"])
        self.assertEqual(run_18([F.participation(4)])["ext"]["condition"], "dormant")
        other = run_18([F.participation(2)], [F.extension_revision(bid="GEM/2026/B/9900432")])
        self.assertEqual(other["ext"]["deadline"], F.EXT_CLOSE)
        not_live = [dict(F.extension_revision(), source="buyer-portal"), dict(F.extension_revision(), posted_at=None)]
        held = run_18([F.participation(2)], not_live)
        self.assertEqual((held["ext"]["deadline"], held["ext"]["condition"], held["ext"]["revision"]),
                         (F.EXT_CLOSE, "met-awaiting-revision", None))
        live = run_18([F.participation(2)], [F.extension_revision()])
        self.assertEqual((live["ext"]["deadline"], live["ext"]["previous"], live["ext"]["revision"]),
                         ("2026-12-29T15:00:00+05:30", F.EXT_CLOSE, "SYN-GEM-REV-AX1"))

    def test_a_replay(self):
        self.assert_replay("b06-18", run_18, D18)


class TestB06_19(B06Case):
    """B06.19 BSPTCL's cancellation of the GeM bid stays visible when the marketplace state is unchecked or stale."""

    def test_a_original(self):
        out = run_19()["bsptcl"]
        self.assertEqual(out["issuer"], {"state": "cancelled", "issuer": "BSPTCL", "notice": "SYN-BSPTCL-CAN-01",
                                         "published_at": "2026-11-18T17:00:00+05:30"})
        self.assertEqual((out["marketplace"], out["display"]), ({"state": "unchecked"}, "cancelled-by-issuer"))
        self.assertEqual(out["unmatched_cancellations"], ["SYN-BSPTCL-CAN-03"])
        self.assertEqual(digest(run_19()), D19)

    def test_b_changed(self):
        original, out = run_19(), run_19([F.older_active_snapshot()])
        b = out["bsptcl"]
        self.assertEqual((b["display"], b["issuer"]), ("cancelled-by-issuer", original["bsptcl"]["issuer"]))
        self.assertEqual(b["marketplace"], {"state": "active", "as_of": "2026-11-15T09:00:00+05:30",
                                            "observed_at": "2026-11-25T10:00:00+05:30",
                                            "relation": "predates-issuer-cancellation"})
        self.assertFalse(b["review"])
        self.assertEqual(out["sibling"], original["sibling"])
        self.assertIsNone(out["sibling"]["issuer"])
        later = dict(F.older_active_snapshot(), as_of="2026-11-24T09:00:00+05:30")
        flagged = L.issuer_cancellation(F.BSPTCL_BID, F.bsptcl_board(), [later])
        self.assertEqual((flagged["display"], flagged["review"]), ("cancelled-by-issuer", True))

    def test_a_replay(self):
        self.assert_replay("b06-19", run_19, D19)


class TestB06_20(B06Case):
    """B06.20 A corrigendum PDF filed under the wrong row changes nothing on that row."""

    def test_a_original(self):
        out = run_20()
        self.assertEqual([(a["bid"][-7:], a["field"], a["after"]) for a in out["applied"]],
                         [("9900421", "closes_at", "2026-12-24T15:00:00+05:30"), ("9900422", "emd", 60000),
                          ("9900423", "closes_at", "2026-12-27T15:00:00+05:30")])
        self.assertEqual(out["rejected"], [])
        self.assertEqual(digest(out), D20)

    def test_b_changed(self):
        original, out = run_20(), run_20(swap=True)
        self.assertEqual([(r["listed_under"][-7:], r["filename"], r["names"][-7:]) for r in out["rejected"]],
                         [("9900421", "corrigendum-9900421.pdf", "9900422"),
                          ("9900422", "corrigendum-9900422.pdf", "9900421")])
        for bid in ("GEM/2026/B/9900421", "GEM/2026/B/9900422"):
            self.assertEqual(out["terms"][bid], F.CORR_BIDS[bid])
        self.assertEqual(out["terms"]["GEM/2026/B/9900423"], original["terms"]["GEM/2026/B/9900423"])
        self.assertEqual(out["applied"], original["applied"][2:])
        rows = F.corrigendum_rows()
        rows[2]["lines"][2] = "Clause 9.9: warranty = 5"
        with self.assertRaises(Rejected) as caught:
            L.apply_corrigenda(F.CORR_BIDS, rows)
        self.assertEqual(caught.exception.reason, "unknown-field")

    def test_a_replay(self):
        self.assert_replay("b06-20", run_20, D20)


def run_g4():
    records = F.lifecycle_records(unrelated=True)
    unlinked = dict(F.lifecycle_records(link=False)[1], number="GEM/2026/R/9900589")
    stages = L.lifecycle_stages(records + [unlinked])
    index = L.index_identifiers(records + [unlinked])
    return {"unique_invitations": stages["unique_invitations"], "stages": stages["stages"], "held": stages["held"],
            "p1": L.procurement_numbers(index, P1), "p2": L.procurement_numbers(index, P2)}


class TestGroupB06_4(B06Case):
    """B06-4 Auctions linked to earlier bids add stages but never extra unique invitations."""

    def test_group_check(self):
        out = run_g4()
        self.assertEqual(out["unique_invitations"], 2)
        self.assertEqual([s["number"] for s in out["stages"][F.LC_BID]], [F.LC_BID, F.LC_RA])
        self.assertEqual([s["number"] for s in out["stages"][F.LC_OTHER]], [F.LC_OTHER, F.SAME_SUFFIX_RA])
        self.assertEqual(out["held"], [{"number": "GEM/2026/R/9900589", "reason": "no-parent-link"}])
        self.assertEqual((out["p1"], out["p2"]), ([F.LC_BID, F.LC_RA], [F.LC_OTHER, F.SAME_SUFFIX_RA]))
        self.assert_replay("b06-g4", run_g4, DG4)
