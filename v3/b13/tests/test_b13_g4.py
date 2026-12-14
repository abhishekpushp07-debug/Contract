"""B13 group 4 (rounds and events): A, B and A-prime runs on synthetic calls, clarifications, versions and lot events."""
from v3.b13 import chains as R
from v3.b13 import fixtures as F
from v3.b13.common import digest
from v3.b13.tests.base import B13Case

D16 = "87159a804597942e06a2d252e9e058e611db3eeb7923703ece00e8fcab463981"
D17 = "718617c9dadf5e2742fb09fa613c2db71fe489d749883c2b0fd1a27dee7cff99"
D18 = "a57c5049659090fac3e4523cc602736b7a0d8890e07b3804c2e79f199ea00b38"
D19 = "2b490f305ceadcb3fd51f34fad739d9bc8d7783b8f55bef3a2189603aaeff426"
D20 = "baa29bb5dc0a8a79ddaf36e9435594392fbb5853497f317374d8f1390e5b5cfd"
DG4 = "901ff9da8e78df485c3f10da5c8b6d23194fae764b83edabb9d8fab014bc9a58"
LOT1, LOT2 = F.TENDER + "#1", F.TENDER + "#2"
PUBLISHED = "2026-11-25T10:00"


def run_16(same_title_other_work=False, extra=()):
    return [R.link_second_call(call, F.july_notices(same_title_other_work) + list(extra)) for call in F.SECOND_CALLS]


def run_17(drop_prior_reference=False):
    return R.call_lineage(F.up07_calls(drop_prior_reference))


def run_18(extra_no=False):
    return R.apply_clarifications(F.TRADE_TERMS, F.clarifications(extra_no), F.RFP_CLAUSES)


def run_19(open_plus_one=False):
    return R.milestone_history(F.davos_versions(open_plus_one))


def run_20(cancel_lot_two=False):
    return R.lot_states(F.lot_events(cancel_lot_two), F.NOW)


def run_g4(responses=None):
    return R.no_correction_check(F.TRADE_BID, F.TRADE_TERMS, responses or F.clarifications(extra_no=True),
                                 F.RFP_CLAUSES, PUBLISHED, F.NOW)


class TestB13_16(B13Case):
    """B13.16 The 30 Aug 2024 Second Call links to July only on reference, work ID and package; title alone is rejected."""

    def test_a_original(self):
        zone3, zone5 = run_16()
        self.assertEqual((zone3["predecessor"], zone3["state"], zone3["rejected"]),
                         ("SYN-LMC-2024-07-15", "linked", []))
        self.assertEqual(zone5["predecessor"], "SYN-LMC-2024-07-22")
        decoy = dict(F.july_notices()[0], id="SYN-LMC-2024-07-29", date="2024-07-29", reference="SYN/LMC/2024/131",
                     title=F.SECOND_CALLS[0]["title"])
        guarded = run_16(extra=[decoy])[0]
        self.assertEqual((guarded["predecessor"], guarded["rejected"]),
                         ("SYN-LMC-2024-07-15", [{"id": "SYN-LMC-2024-07-29", "reasons": ["title-only"]}]))
        self.assertEqual(digest(run_16()), D16)

    def test_b_changed(self):
        original = run_16()
        zone3, zone5 = run_16(same_title_other_work=True)
        self.assertEqual((zone3["predecessor"], zone3["state"]), (None, "unlinked"))
        self.assertEqual(zone3["rejected"], [{"id": "SYN-LMC-2024-07-15", "reasons": ["work-id-mismatch"]}])
        self.assertEqual(zone5, original[1])

    def test_a_replay(self):
        again = self.assert_replay("b13-16", run_16, D16)
        self.assertEqual(again[0]["state"], "linked")


class TestB13_17(B13Case):
    """B13.17 Empanelment and re-tender calls stay separate; supersession needs the later call to cite the earlier one."""

    def test_a_original(self):
        out = run_17()
        self.assertEqual(out["calls"]["CALL-EMP-1"]["state"], "superseded")
        self.assertEqual(out["calls"]["CALL-EMP-1"]["replaced_by"], "CALL-EMP-2")
        self.assertEqual(out["links"], [{"from": "CALL-EMP-1", "to": "CALL-EMP-2", "basis": "cites SYN-IUP/EMP/2026/03"}])
        self.assertEqual((len(out["calls"]), out["review"]), (3, []))
        self.assertEqual(digest(out), D17)

    def test_b_changed(self):
        original = run_17()
        out = run_17(drop_prior_reference=True)
        self.assertEqual(out["links"], [])
        self.assertEqual({k: v["state"] for k, v in out["calls"].items()},
                         {"CALL-EMP-1": "active", "CALL-EMP-2": "active", "CALL-TS-1": "active"})
        self.assertEqual(out["review"], [{"earlier": "CALL-EMP-1", "later": "CALL-EMP-2",
                                          "reason": "similar-title-no-reference"}])
        self.assertEqual(out["calls"]["CALL-TS-1"], original["calls"]["CALL-TS-1"])

    def test_a_replay(self):
        again = self.assert_replay("b13-17", run_17, D17)
        self.assertEqual(len(again["links"]), 1)


class TestB13_18(B13Case):
    """B13.18 Committee responses marked No for corrigendum change no term and never move the deadline."""

    def test_a_original(self):
        out = run_18()
        self.assertEqual(out["terms"], {"close": "2026-12-18T15:00", "opening": "2026-12-19T15:00",
                                        "emd": "INR 1,00,000"})
        self.assertEqual(out["updates"], [{"q": 2, "field": "emd", "from": "INR 2,00,000", "to": "INR 1,00,000",
                                           "clause": "RFP 5.2"}])
        self.assertFalse(out["deadline_extended"])
        self.assertEqual(digest(out), D18)

    def test_b_changed(self):
        original = run_18()
        out = run_18(extra_no=True)
        self.assertEqual(out["terms"], original["terms"])
        self.assertEqual(out["terms"]["close"], "2026-12-18T15:00")
        self.assertIn({"q": 3, "clause": "RFP 3.1", "reason": "corrigendum-no"}, out["unchanged"])
        self.assertEqual(out["updates"], original["updates"])
        self.assertFalse(out["deadline_extended"])

    def test_a_replay(self):
        again = self.assert_replay("b13-18", run_18, D18)
        self.assertFalse(again["deadline_extended"])


class TestB13_19(B13Case):
    """B13.19 The Davos closing (14 Dec 21:00) and opening (15 Dec 21:00) histories are compared separately."""

    def test_a_original(self):
        out = run_19()
        self.assertEqual(out["bid_id"], "GEM/2026/B/8355364")
        self.assertEqual((out["current"]["bid_close"], out["current"]["bid_open"]),
                         ("2026-12-14T21:00", "2026-12-15T21:00"))
        self.assertEqual(out["changes"], [{"label": "pre_bid", "version": 2, "from": "2026-12-03T11:00",
                                           "to": "2026-12-04T11:00"}])
        self.assertEqual(self.rejected(R.milestone_history, F.davos_versions() + [
            dict(F.davos_versions()[0], version=9, bid_id="GEM/2026/B/8355390")]).reason, "mixed-bid-ids")
        self.assertEqual(digest(out), D19)

    def test_b_changed(self):
        original = run_19()
        out = run_19(open_plus_one=True)
        self.assertEqual((out["current"]["bid_close"], out["current"]["bid_open"]),
                         ("2026-12-14T21:00", "2026-12-16T21:00"))
        self.assertEqual(out["changes"][-1], {"label": "bid_open", "version": 3, "from": "2026-12-15T21:00",
                                              "to": "2026-12-16T21:00"})
        self.assertEqual([c["label"] for c in out["changes"]], ["pre_bid", "bid_open"])
        self.assertEqual(out["history"]["bid_close"], original["history"]["bid_close"])
        self.assertEqual(out["history"]["pre_bid"], original["history"]["pre_bid"])

    def test_a_replay(self):
        again = self.assert_replay("b13-19", run_19, D19)
        self.assertEqual(again["current"]["bid_close"], "2026-12-14T21:00")


class TestB13_20(B13Case):
    """B13.20 Cancelling lot two keeps its earlier terms, blocks its alert and leaves lot one open."""

    def test_a_original(self):
        out = run_20()
        self.assertEqual({k: v["state"] for k, v in out["lots"].items()}, {LOT1: "open", LOT2: "open"})
        self.assertEqual([a["lot"] for a in out["alerts"]], [LOT1, LOT2])
        self.assertEqual([r["seq"] for r in out["lots"][LOT2]["revisions"]], [2, 4])
        self.assertEqual(digest(out), D20)

    def test_b_changed(self):
        original = run_20()
        out = run_20(cancel_lot_two=True)
        lot2 = out["lots"][LOT2]
        self.assertEqual((lot2["state"], lot2["cancelled_on"]), ("cancelled", "2026-12-05"))
        self.assertEqual(lot2["terms"], {"close": "2026-12-15T15:00", "emd": "INR 75,000"})
        self.assertEqual(lot2["revisions"], original["lots"][LOT2]["revisions"])
        self.assertEqual((out["alerts"], out["blocked"]), ([original["alerts"][0]], [LOT2]))
        self.assertEqual(out["lots"][LOT1], original["lots"][LOT1])

    def test_a_replay(self):
        again = self.assert_replay("b13-20", run_20, D20)
        self.assertEqual(R.lot_states(F.lot_events() + F.lot_events(), F.NOW), again)


class TestGroupB13_4(B13Case):
    """B13-4 A response stating that no correction is needed creates no version, no lot revision and no extension."""

    def test_group(self):
        out = run_g4()
        self.assertFalse(out["extension"])
        self.assertEqual((out["history"]["changes"], len(out["history"]["history"]["bid_close"])), ([], 1))
        self.assertEqual(out["lots"]["lots"][F.TRADE_BID + "#1"]["revisions"][-1]["kind"], "published")
        self.assertEqual(out["lots"]["alerts"], [{"lot": F.TRADE_BID + "#1", "kind": "active",
                                                  "close": "2026-12-18T15:00"}])
        yes = F.clarifications(extra_no=True) + [{"q": 4, "clause": "RFP 3.1", "query": "Extend", "response": "Extended",
                                                  "corrigendum": "Yes",
                                                  "change": {"field": "close", "value": "2026-12-22T15:00"}}]
        moved = run_g4(yes)
        self.assertTrue(moved["extension"])
        self.assertEqual(moved["lots"]["alerts"][0]["close"], "2026-12-22T15:00")
        self.assertEqual(moved["history"]["current"]["bid_open"], out["history"]["current"]["bid_open"])
        self.assert_replay("b13-g4", run_g4, DG4)
