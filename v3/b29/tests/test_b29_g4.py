"""B29 group 4 (marginal capture): A, B and A-prime runs on shared outages, increments, event support, ranking, requests."""
from v3.b29 import capture as M
from v3.b29 import fixtures as F
from v3.b29.common import diff, digest
from v3.b29.tests.base import B29Case

D16 = "f86a2446a72a9c6ccb5ec5974a225de67f63d873f1d818f6b5b1b05df74a9300"
D17 = "89a9f225a946fc4f23d9c2f4cdbe7572fe78e9544b441ee97baddb3f14c6ee4f"
D18 = "fa89057ef0122802a0e8f021c086570a570dcaf29c61866722ae29b1ec80fe25"
D19 = "67df81537e6af3dce404d6094710fd976ef32c8ad0a84e7d4f4a49e934c604a1"
D20 = "7751a76c8453822f810d802071898c3e1e82758c338379529331f0fd1a4c7488"
DG4 = "84e5ebe98ef0436431ad2716da76519a084091b380acca9881b79f18a2c3a52d"
PRINT = "SYN-PUB-PRINT"


def run_16(same=False):
    return M.independent_incidents(F.capture_sources(), F.mirror_failures(same))


def run_17(late=False):
    return M.incremental_timely(F.route_observations(late), F.bid_closes())


def run_18(drop=False):
    return M.event_support(F.active_buyers(), F.buyer_routes(), F.event_evidence(drop))


def run_19(cancellation=False):
    return M.rank_gaps(F.channel_gaps(cancellation))


def run_20():
    specs = F.acquisition_specs()
    return {p: M.prepare_request(p, s) for p, s in sorted(specs.items())}


def run_g4(stress=False):
    return M.group_check(F.group4(stress))


class TestB29_16(B29Case):
    """B29.16 One syndicated outage reported by three mirrors is one incident, not three confirmations."""

    def test_a_original(self):
        out = run_16()
        self.assertEqual(out["incidents"], 4)
        self.assertEqual([(r["origin"], r["outage_id"], r["copies"]) for r in out["rows"]],
                         [("SYN-REG-DIST", "UO-9", 1), ("SYN-REG-STATE", "UO-1", 1), ("SYN-REG-STATE", "UO-2", 1),
                          ("SYN-REG-STATE", "UO-3", 1)])
        self.assertEqual(digest(out), D16)

    def test_b_changed(self):
        original = run_16()
        out = run_16(same=True)
        self.assertEqual(out["incidents"], 2)
        self.assertEqual(out["rows"][1], {"origin": "SYN-REG-STATE", "outage_id": "UO-1",
                                          "reports": ["SYN-MIRROR-1", "SYN-MIRROR-2", "SYN-MIRROR-3"],
                                          "first_seen": "2026-11-03T10:00", "independent_confirmations": 1,
                                          "copies": 3})
        self.assertEqual(out["rows"][0], original["rows"][0])
        sources = F.capture_sources()
        sources["SYN-MIRROR-1"]["upstream"] = "SYN-MIRROR-3"
        sources["SYN-MIRROR-2"]["upstream"] = "SYN-MIRROR-1"
        err = self.rejected(M.independent_incidents, sources, F.mirror_failures(True))
        self.assertEqual(err.reason, "upstream-cycle")

    def test_a_replay(self):
        again = self.assert_replay("b29-16", run_16, D16, between=lambda: run_16(same=True))
        self.assertEqual(again["incidents"], 4)


class TestB29_17(B29Case):
    """B29.17 Copies, backfills and after-close finds add nothing to a route's incremental timely count."""

    def test_a_original(self):
        out = run_17()
        self.assertEqual(out["ALT"], {"timely": ["BID-4"], "incremental": ["BID-4"],
                                      "excluded": [{"bid": "BID-2", "reason": "copy"},
                                                   {"bid": "BID-5", "reason": "backfill"}]})
        self.assertEqual((out["DIST"]["incremental"], out["PRIMARY"]["incremental"]), ([], ["BID-1", "BID-2"]))
        self.assertEqual(digest(out), D17)

    def test_b_changed(self):
        original = run_17()
        out = run_17(late=True)
        self.assertEqual((out["ALT"]["timely"], out["ALT"]["incremental"]), ([], []))
        self.assertIn({"bid": "BID-4", "reason": "after-close"}, out["ALT"]["excluded"])
        self.assertEqual(out["PRIMARY"], original["PRIMARY"])
        self.assertEqual(out["DIST"], original["DIST"])

    def test_a_replay(self):
        again = self.assert_replay("b29-17", run_17, D17, between=lambda: run_17(late=True))
        self.assertEqual(again["ALT"]["incremental"], ["BID-4"])


class TestB29_18(B29Case):
    """B29.18 An invitation-only route keeps a change type amber until a real change of that type is checked."""

    def test_a_original(self):
        out = run_18()
        self.assertEqual({b: v["status"] for b, v in out.items()}, {"BU-1": "green", "BU-2": "amber", "BU-3": "red"})
        self.assertEqual(out["BU-3"]["reason"], "no-verified-route")
        self.assertEqual(out["BU-2"]["events"], {"cancellation": "amber", "corrigendum": "amber", "extension": "amber"})
        self.assertNotIn("BU-4", out)
        self.assertEqual(digest(out), D18)

    def test_b_changed(self):
        original = run_18()
        out = run_18(drop=True)
        self.assertEqual(out["BU-1"]["events"], {"cancellation": "green", "corrigendum": "amber", "extension": "green"})
        self.assertEqual(out["BU-1"]["status"], "amber")
        self.assertEqual((out["BU-2"], out["BU-3"]), (original["BU-2"], original["BU-3"]))

    def test_a_replay(self):
        again = self.assert_replay("b29-18", run_18, D18, between=lambda: run_18(drop=True))
        self.assertEqual(again["BU-1"]["status"], "green")


class TestB29_19(B29Case):
    """B29.19 A low-volume channel with a verified missed cancellation outranks harmless duplicate cleanup."""

    def test_a_original(self):
        out = run_19()
        self.assertEqual([(g["channel"], g["harm"], g["confirmed_misses"], g["recurrence"]) for g in out],
                         [("CH-MID", 1, 1, 1), ("CH-DUP", 0, 0, 6), ("CH-LOW", 0, 0, 0)])
        self.assertEqual(digest(out), D19)

    def test_b_changed(self):
        original = run_19()
        out = run_19(cancellation=True)
        self.assertEqual([g["channel"] for g in out], ["CH-LOW", "CH-MID", "CH-DUP"])
        self.assertEqual(out[0], {"channel": "CH-LOW", "harm": 1, "confirmed_misses": 1, "recurrence": 1, "effort": 1,
                                  "volume": 6, "rank": 1})
        dup = [g for g in out if g["channel"] == "CH-DUP"][0]
        self.assertEqual({k: v for k, v in dup.items() if k != "rank"},
                         {k: v for k, v in original[1].items() if k != "rank"})

    def test_a_replay(self):
        again = self.assert_replay("b29-19", run_19, D19, between=lambda: run_19(cancellation=True))
        self.assertEqual(again[0]["channel"], "CH-MID")


class TestB29_20(B29Case):
    """B29.20 A prepared or ready request never contacts, buys or transfers anything."""

    def test_a_original(self):
        out = run_20()
        self.assertEqual(out[PRINT]["status"], "draft")
        self.assertEqual(out[PRINT]["actions"], {"contact": "disabled", "purchase": "disabled", "transfer": "disabled"})
        self.assertEqual(out[PRINT]["request"]["territory"], ["SYN-KA"])
        self.assertEqual(digest(out), D20)

    def test_b_changed(self):
        original = run_20()
        outbox = []
        ready = M.mark_ready(original[PRINT], {})
        self.assertEqual((ready["status"], ready["contact"]), ("ready-for-review", "not-approved"))
        self.assertEqual(ready["actions"], original[PRINT]["actions"])
        self.assertEqual(ready["request_digest"], original[PRINT]["request_digest"])
        err = self.rejected(M.dispatch, ready, outbox)
        self.assertEqual((err.reason, err.detail), ("contact-not-approved", {"publisher": PRINT, "outbox": 0}))
        self.assertEqual(outbox, [])
        approved = M.mark_ready(original[PRINT], {PRINT: {"contact_approval": "SYN owner approval ref"}})
        err = self.rejected(M.dispatch, approved, outbox)
        self.assertEqual(err.reason, "delivery-disabled-offline")
        self.assertEqual((outbox, approved["actions"]["contact"]), ([], "disabled"))
        self.assertEqual(run_20()["SYN-PUB-ARCHIVE"], original["SYN-PUB-ARCHIVE"])
        spec = dict(F.acquisition_specs()[PRINT], licence="")
        err = self.rejected(M.prepare_request, PRINT, spec)
        self.assertEqual((err.reason, err.detail), ("request-incomplete", {"publisher": PRINT, "missing": ["licence"]}))

    def test_a_replay(self):
        again = self.assert_replay("b29-20", run_20, D20,
                                   between=lambda: M.dispatch(M.mark_ready(run_20()[PRINT], {}), []))
        self.assertEqual(again[PRINT]["status"], "draft")


class TestGroupB29_4(B29Case):
    """B29-4 A relabelled copy of one feed adds no independent origin, increment or incident."""

    def test_group_check(self):
        original = run_g4()
        self.assertEqual(original["independent_origins"], ["SYN-REG-DIST", "SYN-REG-STATE"])
        self.assertEqual(original["increments"], {"SYN-REG-DIST": ["BID-4"], "SYN-REG-STATE": ["BID-1", "BID-2", "BID-3"]})
        self.assertEqual(original["relabelled_copies"], ["SYN-MIRROR-1"])
        stressed = run_g4(stress=True)
        self.assertNotIn("SYN-NEWS-FEED", stressed["increments"])
        self.assertEqual(stressed["relabelled_copies"], ["SYN-MIRROR-1", "SYN-NEWS-FEED"])
        self.assertEqual(stressed["increments"]["SYN-REG-STATE"], original["increments"]["SYN-REG-STATE"])
        self.assertEqual(stressed["increments"]["SYN-REG-DIST"], [])
        self.assertEqual(stressed["incidents"], [["SYN-REG-DIST", "UO-9", 1], ["SYN-REG-STATE", "UO-1", 3]])
        self.assertEqual(stressed["top_gap"], "CH-LOW")
        self.assertEqual(stressed["requests"], {"SYN-PUB-ARCHIVE": ["ready-for-review", "disabled"],
                                                PRINT: ["ready-for-review", "disabled"]})
        self.assertEqual(sorted(diff(original, stressed)), ["incidents", "increments", "independent_origins",
                                                            "relabelled_copies", "requests", "support", "top_gap"])
        self.assert_replay("b29-g4", run_g4, DG4, between=lambda: run_g4(stress=True))
