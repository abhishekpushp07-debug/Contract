"""B28 group 4 (Tripura): A, B and A-prime runs on open counts, notice status, funders, reposts and cancellations."""
from v3.b28 import fixtures as F
from v3.b28 import tripura as T
from v3.b28.common import diff, digest
from v3.b28.tests.base import B28Case

D16 = "62f2bbfee2bb622df3aa7320ae6583d57cf2639fa3f64f2626e79983d3053ca6"
D17 = "a82c4af0bc449364e43dc2d961a20e67c511c003923f4d28ecfd16eb743bb9d5"
D18 = "7a720405d936ca537005a83924ba9179a88edee472a49952fd668b256cb35d84"
D19 = "15140661e407a53003b21edf2c3daef9cf6f0ba6ad528893494fa9d793821a37"
D20 = "1ee6ed9e28cd9972a154ac84e29852feec783bbf7c99e21b73231f5046a08fd7"
DG4 = "15a386feab255a166b1fe09a48c6d2a3352d10ac59a5d27bc33e756323bfe9be"
OBSERVED = "2026-11-16T10:00"
AT20 = "2026-11-20T12:00"


def run_16(keep_withdrawn=False):
    return T.open_count(F.tr_hits(keep_withdrawn), F.tr_events(), F.TR_AT)


def run_17(summary="closed"):
    return T.confirm_from_notice(F.tr_department_notice(), F.tr_search_summary(summary), OBSERVED)


def run_18(funder_first=False):
    return T.read_electrification(F.tr_electrification(funder_first), F.TR_OFFICES)


def run_19(cover=False):
    return T.read_repost(F.tr_district_original(), F.tr_council_repost(cover))


def run_20(cancel=False):
    return T.bid_state(F.TR_LISTING, F.tr_bid_events(cancel), AT20)


def run_g4(withdrawn_visible=False):
    return T.group_check(F.tr_group(withdrawn_visible))


class TestB28_16(B28Case):
    """B28.16 Open status comes from the newest confirmed lifecycle event, not the search badge."""

    def test_a_original(self):
        out = run_16()
        self.assertEqual((out["open"], out["open_count"], out["excluded"]), (["TR-T1", "TR-T2"], 2, []))
        self.assertEqual(out["unverified_events"], ["TR-T2:withdrawn"])
        self.assertEqual(digest(out), D16)

    def test_b_changed(self):
        original = run_16()
        out = run_16(keep_withdrawn=True)
        self.assertEqual(out["rows"][2], {"id": "TR-T3", "ref": "SYN-EE/RD-BLN/NIT-13/2026-27",
                                          "search_status": "active", "status": "withdrawn",
                                          "deadline": "2026-11-28T15:00"})
        self.assertEqual((out["open"], out["open_count"]), (original["open"], 2))
        self.assertEqual(out["excluded"], [{"id": "TR-T3", "reason": "withdrawn"}])
        self.assertEqual(out["rows"][:2], original["rows"])
        events = F.tr_events()
        events[-1]["verified"] = False
        unproven = T.open_count(F.tr_hits(True), events, F.TR_AT)
        self.assertEqual(unproven["open_count"], 3)

    def test_a_replay(self):
        again = self.assert_replay("b28-16", run_16, D16, between=lambda: run_16(keep_withdrawn=True))
        self.assertEqual(again["open_count"], 2)


class TestB28_17(B28Case):
    """B28.17 The departmental notice confirms issuing office and submission status independently of search."""

    def test_a_original(self):
        out = run_17()
        self.assertEqual((out["issuing_office"], out["deadline"], out["per"]),
                         ("SYN Khowai Division", "2026-11-14T15:00", "Corrigendum-1"))
        self.assertEqual((out["status"], out["search_says"], out["search_agrees"]), ("closed", "closed", True))
        self.assertEqual(digest(out), D17)

    def test_b_changed(self):
        original = run_17()
        out = run_17("open")
        self.assertEqual((out["status"], out["search_says"], out["search_agrees"]), ("closed", "open", False))
        for field in ("ref", "issuing_office", "deadline", "per", "observed_at"):
            self.assertEqual(out[field], original[field])
        self.assertEqual(sorted(diff(original, out)), ["search_agrees", "search_says"])
        notice = F.tr_department_notice()
        notice["header"] = "Rural Development Department"
        err = self.rejected(T.confirm_from_notice, notice, F.tr_search_summary("open"), OBSERVED)
        self.assertEqual((err.reason, err.detail), ("issuing-office-unreadable", {"ref": "SYN-EE/RD-KHW/NIT-09/2026-27"}))

    def test_a_replay(self):
        again = self.assert_replay("b28-17", run_17, D17, between=lambda: run_17("open"))
        self.assertEqual(again["status"], "closed")


class TestB28_18(B28Case):
    """B28.18 A rural electrification tender keeps the electricity buyer apart from the funding office."""

    def test_a_original(self):
        out = run_18()
        self.assertEqual(out["buyer"], {"office_code": "SYN-TR-TSECL-ED-UDP", "agency": "SYN-TR-TSECL",
                                        "name": "SYN Electrical Division, Udaipur"})
        self.assertEqual(out["funding_sources"], [{"office_code": "SYN-TR-RD-GOMATI", "agency": "SYN-TR-RD"}])
        self.assertEqual(digest(out), D18)

    def test_b_changed(self):
        original = run_18()
        out = run_18(funder_first=True)
        self.assertTrue(F.tr_electrification(True)["heading"].startswith("SYN Rural Development Department"))
        self.assertEqual(out, original)
        tender = F.tr_electrification(True)
        tender["inviting_authority"] = {"office_code": "SYN-TR-RD-GOMATI"}
        err = self.rejected(T.read_electrification, tender, F.TR_OFFICES)
        self.assertEqual((err.reason, err.detail), ("buyer-is-funder", {"ref": "SYN-TSECL/ED-UDP/T-17/2026-27"}))

    def test_a_replay(self):
        again = self.assert_replay("b28-18", run_18, D18, between=lambda: run_18(funder_first=True), same=True)
        self.assertEqual(again["buyer"]["agency"], "SYN-TR-TSECL")


class TestB28_19(B28Case):
    """B28.19 A council repost keeps the district signatory as buyer and the council as republication source."""

    def test_a_original(self):
        out = run_19()
        self.assertEqual((out["buyer"], out["signatory"], out["forwarded_by"]),
                         ("SYN-TR-DIST-DHALAI", "District Magistrate and Collector", []))
        self.assertEqual(out["sources"][1], {"url": F.TR_COUNCIL + "/repost/nit-12", "role": "republication",
                                             "by": "SYN-TR-TTAADC"})
        self.assertEqual(digest(out), D19)

    def test_b_changed(self):
        original = run_19()
        out = run_19(cover=True)
        self.assertEqual(out["forwarded_by"], ["SYN-TR-TTAADC"])
        self.assertEqual((out["buyer"], out["signatory"], out["sources"]),
                         (original["buyer"], original["signatory"], original["sources"]))
        self.assertEqual(list(diff(original, out)), ["forwarded_by"])
        repost = F.tr_council_repost(True)
        repost["pages"][1]["signature"]["buyer_code"] = "SYN-TR-TTAADC"
        err = self.rejected(T.read_repost, F.tr_district_original(), repost)
        self.assertEqual((err.reason, err.detail), ("signature-differs", {"ref": "SYN-DM/DHL/NIT-12/2026-27"}))

    def test_a_replay(self):
        again = self.assert_replay("b28-19", run_19, D19, between=lambda: run_19(cover=True))
        self.assertEqual(again["buyer"], "SYN-TR-DIST-DHALAI")


class TestB28_20(B28Case):
    """B28.20 A cancellation supersedes an earlier extension while the listing still shows a future deadline."""

    def test_a_original(self):
        out = run_20()
        self.assertEqual((out["status"], out["deadline"], out["applied"]), ("open", "2026-11-28T15:00", ["EV1", "EV2"]))
        self.assertFalse(out["listing_disagrees"])
        self.assertEqual(digest(out), D20)

    def test_b_changed(self):
        original = run_20()
        out = run_20(cancel=True)
        self.assertEqual((out["status"], out["applied"]), ("cancelled", ["EV1", "EV2", "EV3"]))
        self.assertEqual((out["listing_deadline"], out["listing_disagrees"]), ("2026-11-28T15:00", True))
        self.assertEqual(out["ref"], original["ref"])
        events = list(reversed(F.tr_bid_events(True)))
        self.assertEqual(T.bid_state(F.TR_LISTING, events, AT20), out)
        late = F.tr_bid_events(True) + [{"id": "EV4", "type": "extended", "effective": "2026-11-19T10:00",
                                         "deadline": "2026-12-05T15:00", "verified": True}]
        after = T.bid_state(F.TR_LISTING, late, AT20)
        self.assertEqual((after["status"], after["ignored"]), ("cancelled", [{"event": "EV4", "reason": "after-cancelled"}]))

    def test_a_replay(self):
        again = self.assert_replay("b28-20", run_20, D20, between=lambda: run_20(cancel=True))
        self.assertEqual(again["status"], "open")


class TestGroupB28_4(B28Case):
    """B28-4 A withdrawn listing still visible in search is never counted as an open opportunity."""

    def test_group_check(self):
        original = run_g4()
        self.assertEqual((original["open"], original["open_count"]), (["TR-T1", "TR-T2", "TR-T3"], 3))
        changed = run_g4(withdrawn_visible=True)
        self.assertEqual(changed["visible"], original["visible"])
        self.assertEqual((changed["open"], changed["open_count"]), (["TR-T1", "TR-T2"], 2))
        self.assertEqual(changed["visible_not_open"], [{"id": "TR-T3", "reason": "withdrawn"}])
        self.assertEqual(changed["department_notice"], {"ref": "SYN-EE/RD-KHW/NIT-09/2026-27", "status": "closed",
                                                        "search_agrees": False})
        self.assertEqual(sorted(diff(original, changed)), ["open", "open_count", "visible_not_open"])
        self.assert_replay("b28-g4", run_g4, DG4, between=lambda: run_g4(withdrawn_visible=True))
