"""R38 group 5 (visibility checks): caches, saved searches and old links are rechecked against the lifecycle."""
import tempfile
import unittest

from v3.r38 import fixtures as F
from v3.r38 import partial as P
from v3.r38 import visibility as V
from v3.r38.core import PrivateRecord, Rejected, digest, sha
from v3.r38.reuse import site_rows, site_search

K, S = "bsptcl-35", "bsptcl-34"
CACHE = {"built_at": "2026-12-10T06:00:00Z", "ids": ["bsptcl-34/1", "bsptcl-35/A", "bsptcl-35/B", "bsptcl-35/C"]}
AWARD_A = F.event("EV-35-AW", "awarded", ["A"], 3, F.order("ORD-35-AW", "Award letter p1"), winner="Bidder-07 (synthetic firm)",
                  decision={"id": "DEC-35-07", "issuer": "BSPTCL", "date": "2026-12-28"})
WITHDRAW_B = F.event("EV-35-WB", "withdrawn", ["B"], 4, F.order("ORD-35-WB", "Withdrawal order p1 para 3"))
CANCEL_C = F.cancellation(lots=("C",), seq=5, oid="ORD-35-CC", eid="EV-35-CC")


class TestR38_21(unittest.TestCase):
    """R38.21 Cached open IDs are rechecked so awarded, withdrawn or cancelled lots are dropped before serving."""

    def test_a_original(self):
        self.assertEqual(V.serve_open(CACHE, F.ledger()), {"results": CACHE["ids"], "evicted": {},
                                                           "cache_built_at": "2026-12-10T06:00:00Z"})

    def test_b_changed(self):
        before = dict(CACHE, ids=list(CACHE["ids"]))
        out = V.serve_open(CACHE, F.ledger(AWARD_A))
        self.assertEqual((out["results"], out["evicted"]),
                         (["bsptcl-34/1", "bsptcl-35/B", "bsptcl-35/C"], {"bsptcl-35/A": "awarded"}))
        out = V.serve_open(CACHE, F.ledger(AWARD_A, WITHDRAW_B, CANCEL_C))
        self.assertEqual((out["results"], out["evicted"]), (["bsptcl-34/1"], {
            "bsptcl-35/A": "awarded", "bsptcl-35/B": "withdrawn", "bsptcl-35/C": "cancelled"}))
        self.assertEqual(CACHE, before)

    def test_a_replay(self):
        first = digest(V.serve_open(CACHE, F.ledger()))
        V.serve_open(CACHE, F.ledger(AWARD_A))
        self.assertEqual(digest(V.serve_open(CACHE, F.ledger())), first)


OLD = "https://archive.invalid/tenders/bsptcl-35"
NEW = "https://archive.invalid/tenders/bsptcl-52"
ALLOWED = {"bsptcl-35", "bsptcl-52"}
RELATIONS = {"bsptcl-35": "bsptcl-52"}


def archive():
    return F.ledger(F.cancellation(), extra=[F.retender()])


class TestR38_22(unittest.TestCase):
    """R38.22 An allowed old address opens the archived notice with its closing events, never the newer round."""

    def test_a_original(self):
        view = V.resolve_historical(OLD, {}, archive(), ALLOWED, RELATIONS)
        self.assertEqual((view["invitation"], view["notice"], view["replaced_by"], view["warnings"]),
                         ("bsptcl-35", "35/2026-27", "bsptcl-52", []))
        self.assertEqual(view["closure"], [{"lot": c, "status": "cancelled", "event": "EV-35-C1", "order": "ORD-35-C1"}
                                           for c in "ABC"])

    def test_b_changed(self):
        led = archive()
        newer = V.resolve_historical(NEW, {}, led, ALLOWED, RELATIONS)
        view = V.resolve_historical(OLD, {OLD: "bsptcl-52"}, led, ALLOWED, RELATIONS)
        self.assertEqual((view["invitation"], view["lots"], view["warnings"]),
                         ("bsptcl-35", {c: "cancelled" for c in "ABC"}, ["route_retargeted"]))
        self.assertEqual(len(view["closure"]), 3)
        self.assertEqual(V.resolve_historical(NEW, {OLD: "bsptcl-52"}, led, ALLOWED, RELATIONS), newer)
        self.assertEqual((newer["closure"], newer["lots"]), ([], {"1": "open", "2": "open", "3": "open"}))
        with self.assertRaises(Rejected) as refused:
            V.resolve_historical("https://archive.invalid/tenders/bsptcl-34", {}, led, ALLOWED, RELATIONS)
        self.assertEqual(refused.exception.reason, "historical_url_not_permitted")

    def test_a_replay(self):
        first = digest(V.resolve_historical(OLD, {}, archive(), ALLOWED, RELATIONS))
        self.assertEqual(digest(V.resolve_historical(OLD, {}, archive(), ALLOWED, RELATIONS)), first)


def saved():
    return (V.SavedSearch("SS-1", {"district": "Patna", "q": "substation"}, "2026-12-10T06:00:00Z"),
            V.SavedSearch("SS-2", {"q": "cable"}, "2026-12-10T06:00:00Z"))


class TestR38_23(unittest.TestCase):
    """R38.23 A saved query reflects a later cancellation although the tender matched its criteria."""

    def test_a_original(self):
        one, _ = saved()
        self.assertEqual(one.evaluate(F.ledger(), [K, S]), {"search": "SS-1", "active": ["bsptcl-35/C"],
                                                           "closed_since_saved": {}, "baseline": ["bsptcl-35/C"]})

    def test_b_changed(self):
        one, two = saved()
        led = F.ledger()
        one.evaluate(led, [K, S])
        other = two.evaluate(led, [K, S])
        led.append(F.cancellation())
        got = one.evaluate(led, [K, S])
        self.assertEqual((got["active"], got["closed_since_saved"], got["baseline"]),
                         ([], {"bsptcl-35/C": "cancelled"}, ["bsptcl-35/C"]))
        self.assertEqual(two.evaluate(led, [K, S]), other)
        self.assertEqual(other["active"], ["bsptcl-34/1"])

    def test_a_replay(self):
        one, _ = saved()
        first = digest(one.evaluate(F.ledger(), [K, S]))
        self.assertEqual(digest(one.evaluate(F.ledger(), [K, S])), first)
        self.assertEqual(digest(saved()[0].evaluate(F.ledger(), [K, S])), first)


EVENT = {"issuer": "BSPTCL", "notice": "35/2026-27", "lots": ["B"], "kind": "withdrawn"}
ORDERS = {"ORD-35-WB": dict(EVENT, origin="replica", sha256=sha(b"synthetic replica of a withdrawal order"),
                            scope_citation="Order p1 para 3 (package B)")}
CASE = {"id": "LIFE-1", "origin": "field", "order": "ORD-35-WB", "event": EVENT}


class TestR38_24(unittest.TestCase):
    """R38.24 A simulated case never counts as live verified; it waits for a matching official order."""

    def test_a_original(self):
        self.assertEqual(V.verify_live(CASE, ORDERS), {"case": "LIFE-1", "label": "field", "live_verified": False,
                                                       "status": "replica_matched"})

    def test_b_changed(self):
        sibling = V.verify_live(dict(CASE, id="LIFE-2", event=dict(EVENT, lots=["C"])), ORDERS)
        got = V.verify_live(dict(CASE, origin="simulated", order=None), ORDERS)
        self.assertEqual(got, {"case": "LIFE-1", "label": "simulated", "live_verified": False,
                               "status": "pending_official_order"})
        self.assertEqual(V.verify_live(dict(CASE, origin="simulated"), ORDERS)["status"], "pending_official_order")
        self.assertEqual(sibling["status"], "scope_mismatch")
        self.assertEqual(V.verify_live(dict(CASE, id="LIFE-2", event=dict(EVENT, lots=["C"])), ORDERS), sibling)

    def test_a_replay(self):
        first = digest(V.verify_live(CASE, ORDERS))
        V.verify_live(dict(CASE, origin="simulated"), ORDERS)
        self.assertEqual(digest(V.verify_live(CASE, ORDERS)), first)


REINSTATE = F.event("EV-35-RI", "reinstated", ["A", "B", "C"], 3, F.order("ORD-35-RI", "Reinstatement p1"),
                    target="EV-35-C1")
WITHDRAW_LATE = dict(WITHDRAW_B, seq=4)
TENDERS = [F.tender(), F.sibling()]


class TestR38_25(unittest.TestCase):
    """R38.25 Reversing arrival order keeps the official final status and the complete ordered history."""

    def test_a_original(self):
        out = V.replay_compare(TENDERS, [F.cancellation(), REINSTATE, WITHDRAW_LATE])
        self.assertEqual(out["view"][K], {"final": {"A": "open", "B": "withdrawn", "C": "open"},
                                          "order": ["EV-35-C1", "EV-35-RI", "EV-35-WB"], "held": []})

    def test_b_changed(self):
        base = V.replay_compare(TENDERS, [F.cancellation(), REINSTATE, WITHDRAW_LATE])
        out = V.replay_compare(TENDERS, [REINSTATE, F.cancellation(), WITHDRAW_LATE], base)
        self.assertTrue(out["equal"])
        self.assertEqual(out["view"][K]["order"], ["EV-35-C1", "EV-35-RI", "EV-35-WB"])
        self.assertEqual(out["view"][S], {"final": {"1": "open"}, "order": [], "held": []})
        orphan = V.replay_compare(TENDERS, [REINSTATE, WITHDRAW_LATE])
        self.assertEqual((orphan["view"][K]["held"], orphan["view"][K]["final"]["A"]), (["EV-35-RI"], "open"))

    def test_a_replay(self):
        base = V.replay_compare(TENDERS, [F.cancellation(), REINSTATE, WITHDRAW_LATE])
        again = V.replay_compare(TENDERS, [F.cancellation(), REINSTATE, WITHDRAW_LATE, F.cancellation()], base)
        self.assertTrue(again["equal"])
        self.assertEqual(again["sha256"], base["sha256"])


class TestGroupR38_5(unittest.TestCase):
    """R38-5 A closed tender never returns to open search through a cached, saved, indexed or replayed path."""

    def scenario(self, root):
        led, idx = F.ledger(extra=[F.retender()]), P.SearchIndex()
        one, _ = saved()
        one.evaluate(led, [K, S])
        idx.rebuild(led, [K, S])
        before = {"cache": V.serve_open(CACHE, led)["results"], "patna": idx.filter("Patna")}
        arrivals = [REINSTATE, F.cancellation(), F.cancellation(seq=4, oid="ORD-35-C2", eid="EV-35-C2")]
        for e in arrivals:
            led.append(e)
        idx.rebuild(led, [K, S])
        after = {"cache": V.serve_open(CACHE, led), "patna": idx.filter("Patna"), "saved": one.evaluate(led, [K, S]),
                 "history": V.resolve_historical(OLD, {OLD: "bsptcl-52"}, led, ALLOWED, RELATIONS),
                 "replay": V.replay_compare(TENDERS, list(reversed(arrivals)))["view"][K],
                 "site": site_search(site_rows(led, [K, S]), ["q=Grid&lotStatus=unmarked", "q=Cable&lotStatus=unmarked"])}
        diff = {"open_cache": [before["cache"], after["cache"]["results"]],
                "patna": [before["patna"], after["patna"]]}
        record = PrivateRecord(root)
        wrote = [record.write("r38-5-diff", diff),
                 record.write("r38-5-review", {"check": "R38-5", "reviewer": "builder-only", "diff": digest(diff),
                                               "verdict": "closed_never_served_open"})]
        return after, diff, wrote, record

    def test_group(self):
        with tempfile.TemporaryDirectory() as root:
            after, diff, wrote, record = self.scenario(root)
            self.assertEqual(diff, {"open_cache": [CACHE["ids"], ["bsptcl-34/1"]],
                                    "patna": [[[K, "C"]], []]})
            self.assertEqual(after["cache"]["evicted"], {f"{K}/{c}": "cancelled" for c in "ABC"})
            self.assertEqual((after["saved"]["active"], after["saved"]["closed_since_saved"]), ([], {f"{K}/C": "cancelled"}))
            self.assertEqual((after["history"]["invitation"], after["history"]["warnings"], len(after["history"]["closure"])),
                             (K, ["route_retargeted"], 3))
            self.assertEqual(after["replay"], {"final": {c: "cancelled" for c in "ABC"},
                                               "order": ["EV-35-C1", "EV-35-RI", "EV-35-C2"], "held": []})
            # Archive site's own search library: the no-withdrawal filter drops the closed tender, keeps the sibling.
            self.assertEqual(after["site"], {"q=Grid&lotStatus=unmarked": [], "q=Cable&lotStatus=unmarked": [[S, "1"]]})
            self.assertEqual(wrote, [True, True])
            again = self.scenario(root)
            self.assertEqual(digest(again[:2]), digest((after, diff)))
            self.assertEqual((again[2], record.names()), ([False, False], ["r38-5-diff", "r38-5-review"]))


if __name__ == "__main__":
    unittest.main()
