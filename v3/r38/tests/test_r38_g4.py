"""R38 group 4 (conflicts and reversals): issuer orders outrank fresher copies; reversals append, never erase."""
import tempfile
import unittest

from v3.r38 import conflicts as C
from v3.r38 import fixtures as F
from v3.r38.core import PrivateRecord, Rejected, digest
from v3.r38.reuse import cancellation_case

K, S = "bsptcl-35", "bsptcl-34"
ORDER = {"source": "issuer_order", "status": "cancelled", "order": "ORD-35-C1", "verified": True, "seq": 2,
         "captured_at": "2026-12-12T08:00:00Z"}
PAGE = {"source": "issuer_page", "status": "active", "captured_at": "2026-12-10T08:00:00Z"}
MIRROR = {"source": "mirror", "status": "active", "captured_at": "2026-12-14T08:00:00Z", "copy_of": "2026-12-09 listing"}


class TestR38_16(unittest.TestCase):
    """R38.16 An older active mirror copy cannot override a verified issuer cancellation."""

    def test_a_original(self):
        view = C.effective_status([PAGE, ORDER])
        self.assertEqual(view, {"status": "cancelled", "source": "issuer_order", "governed_by": "ORD-35-C1",
                                "overridden": [{"source": "issuer_page", "status": "active",
                                                "captured_at": "2026-12-10T08:00:00Z"}]})

    def test_b_changed(self):
        sibling = C.effective_status([dict(PAGE, captured_at="2026-12-11T08:00:00Z")])
        view = C.effective_status([PAGE, ORDER, MIRROR])
        self.assertEqual((view["status"], view["governed_by"]), ("cancelled", "ORD-35-C1"))
        self.assertEqual(view["overridden"][-1], {"source": "mirror", "status": "active", "captured_at": "2026-12-14T08:00:00Z"})
        with self.assertRaises(Rejected) as refused:
            C.effective_status([dict(ORDER, verified=False), MIRROR])
        self.assertEqual(refused.exception.reason, "unverified_order")
        self.assertEqual(C.effective_status([dict(PAGE, captured_at="2026-12-11T08:00:00Z")]), sibling)
        self.assertEqual(sibling["status"], "active")

    def test_a_replay(self):
        first = digest(C.effective_status([PAGE, ORDER]))
        C.effective_status([PAGE, ORDER, MIRROR])
        self.assertEqual(digest(C.effective_status([ORDER, PAGE])), first)


T1, T2 = "2026-12-12T08:00:00Z", "2026-12-12T09:30:00Z"


def book(second="withdrawn"):
    b = C.ConflictBook()
    for lot, first, other in (("A", "active", "active"), ("B", "withdrawn", second)):
        b.record(K, lot, "portal-1", first, T1)
        b.record(K, lot, "portal-2", other, T2)
    return b


class TestR38_17(unittest.TestCase):
    """R38.17 Conflicting portal statuses keep their sources and times until an order explains them."""

    def test_a_original(self):
        self.assertEqual(book().conflicts(), {})

    def test_b_changed(self):
        b = book("active")
        self.assertEqual(b.conflicts(), {"bsptcl-35/B": {"state": "unresolved", "explanation": None, "claims": [
            {"source": "portal-1", "status": "withdrawn", "at": T1}, {"source": "portal-2", "status": "active", "at": T2}]}})
        self.assertNotIn("bsptcl-35/A", b.conflicts())
        with self.assertRaises(Rejected):
            b.explain(K, "B", "ORD-35-WB", "")
        b.explain(K, "B", "ORD-35-WB", "Withdrawal order p1 para 3")
        got = b.conflicts()["bsptcl-35/B"]
        self.assertEqual((got["state"], len(got["claims"]), got["explanation"]["order"]), ("explained", 2, "ORD-35-WB"))

    def test_a_replay(self):
        b = book()
        first = digest(b.conflicts())
        self.assertEqual([b.record(K, "B", "portal-1", "withdrawn", T1), b.record(K, "B", "portal-2", "withdrawn", T2)],
                         [False, False])
        self.assertEqual((digest(b.conflicts()), len(b.claims["bsptcl-35/B"])), (first, 2))


REINSTATE = {"target": "EV-35-C1", "order": F.order("ORD-35-RI", "Reinstatement order p1 para 1")}


class TestR38_18(unittest.TestCase):
    """R38.18 A signed reinstatement is a separate event; the cancellation stays in the history."""

    def test_a_original(self):
        led = F.ledger(F.cancellation())
        event = C.reinstate(led, REINSTATE, "EV-35-RI", 3)
        state = led.state(K)
        self.assertEqual((event["target"], state["applied"]), ("EV-35-C1", ["EV-35-C1", "EV-35-RI"]))
        self.assertEqual({c: (r["status"], r["history"]) for c, r in state["lots"].items()},
                         {c: ("open", ["EV-35-C1", "EV-35-RI"]) for c in "ABC"})
        self.assertEqual(led.event("EV-35-C1"), F.cancellation())

    def test_b_changed(self):
        led = F.ledger(F.cancellation())
        unsigned = dict(REINSTATE, order=F.order("ORD-35-RI", "Reinstatement order p1 para 1", signed=False))
        with self.assertRaises(Rejected) as refused:
            C.reinstate(led, unsigned, "EV-35-RI", 3)
        self.assertEqual((refused.exception.reason, refused.exception.detail), ("unsigned_order", {"kind": "reinstated"}))
        self.assertEqual({c: r["status"] for c, r in led.state(K)["lots"].items()}, {c: "cancelled" for c in "ABC"})
        self.assertEqual((len(led.events), led.open_lots(S)), (1, ["1"]))

    def test_a_replay(self):
        led = F.ledger(F.cancellation())
        C.reinstate(led, REINSTATE, "EV-35-RI", 3)
        first = digest(led.state(K))
        C.reinstate(led, REINSTATE, "EV-35-RI", 3)
        fresh = F.ledger(F.cancellation())
        C.reinstate(fresh, REINSTATE, "EV-35-RI", 3)
        self.assertEqual((digest(led.state(K)), digest(fresh.state(K)), len(led.events)), (first, first, 2))


ROSTER = {"BSPTCL": "reviewer-role:bsptcl-lifecycle (synthetic)"}
OBJECTION = {"id": "OBJ-1", "against": "EV-35-C1", "lots": ["B"], "claim": "Objection: keep package B active (synthetic)",
             "filed_at": "2026-12-13T09:00:00Z"}
OPEN = ["bsptcl-34/1", "bsptcl-35/A", "bsptcl-35/C"]


class TestR38_19(unittest.TestCase):
    """R38.19 A contested cancellation keeps the lot out of open results and is routed to an assigned reviewer role."""

    def test_a_original(self):
        led, q = F.ledger(F.cancellation(lots=("B",))), C.ReviewQueue(ROSTER)
        self.assertEqual(q.status(led, K)["B"], {"status": "cancelled", "reviewer": None, "underlying": "cancelled"})
        self.assertEqual((q.open_results(led, [K, S]), q.items), (OPEN, {}))

    def test_b_changed(self):
        led, q = F.ledger(F.cancellation(lots=("B",))), C.ReviewQueue(ROSTER)
        self.assertTrue(q.route(led, OBJECTION))
        self.assertEqual(q.status(led, K)["B"], {"status": "disputed", "underlying": "cancelled",
                                                 "reviewer": "reviewer-role:bsptcl-lifecycle (synthetic)"})
        self.assertEqual(q.open_results(led, [K, S]), OPEN)
        self.assertEqual(q.status(led, K)["A"]["status"], "open")
        with self.assertRaises(Rejected) as refused:
            C.ReviewQueue({}).route(led, OBJECTION)
        self.assertEqual(refused.exception.reason, "no_responsible_reviewer")

    def test_a_replay(self):
        led, q = F.ledger(F.cancellation(lots=("B",))), C.ReviewQueue(ROSTER)
        first = digest([q.status(led, K), q.open_results(led, [K, S])])
        q2 = C.ReviewQueue(ROSTER)
        q2.route(led, OBJECTION)
        self.assertFalse(q2.route(led, OBJECTION))
        self.assertEqual((len(q2.items), digest([q.status(led, K), q.open_results(led, [K, S])])), (1, first))


D1 = {"id": "DEC-35-1", "date": "2026-12-12", "rationale": "Estimate revision required (synthetic)",
      "order": "ORD-35-C1", "kind": "cancel"}
REV = {"id": "DEC-35-2", "date": "2026-12-16", "rationale": "Revised estimate approved (synthetic)",
       "order": "ORD-35-RI", "kind": "reverse", "reverses": "DEC-35-1"}
OTHER = {"id": "DEC-34-1", "date": "2026-12-11", "rationale": "Cable scope unchanged (synthetic)", "order": "ORD-34-1",
         "kind": "note"}


def log():
    d = C.DecisionLog()
    for item in (OTHER, D1, REV):
        d.record(item)
    return d


class TestR38_20(unittest.TestCase):
    """R38.20 A reversed decision keeps its original rationale, supporting order and date."""

    def test_a_original(self):
        self.assertEqual(log().view("DEC-35-1"), dict(D1, reversed_by=["DEC-35-2"]))

    def test_b_changed(self):
        d = log()
        with self.assertRaises(Rejected) as refused:
            d.record(dict(D1, rationale=REV["rationale"]))
        self.assertEqual(refused.exception.reason, "prior_decision_altered")
        self.assertEqual(d.view("DEC-35-1")["rationale"], "Estimate revision required (synthetic)")
        self.assertEqual((d.view("DEC-35-1")["order"], d.view("DEC-35-1")["date"]), ("ORD-35-C1", "2026-12-12"))
        self.assertEqual(d.view("DEC-34-1"), dict(OTHER, reversed_by=[]))
        with self.assertRaises(Rejected) as orphan:
            d.record(dict(REV, id="DEC-35-3", reverses="DEC-35-9"))
        self.assertEqual(orphan.exception.reason, "reversal_target_unknown")

    def test_a_replay(self):
        d = log()
        first = digest(d.view("DEC-35-1"))
        self.assertEqual([d.record(x) for x in (OTHER, D1, REV)], [False, False, False])
        self.assertEqual((digest(d.view("DEC-35-1")), len(d.items), digest(log().view("DEC-35-1"))), (first, 3, first))


class TestGroupR38_4(unittest.TestCase):
    """R38-4 A stale active copy never reopens a cancelled tender; only a signed issuer reinstatement does."""

    def scenario(self, root):
        led, b, q, d = F.ledger(F.cancellation()), C.ConflictBook(), C.ReviewQueue(ROSTER), C.DecisionLog()
        d.record(D1)
        before = {c: r["status"] for c, r in led.state(K)["lots"].items()}
        effective = C.effective_status([PAGE, ORDER, MIRROR])
        b.record(K, "B", "issuer", "cancelled", T1)
        b.record(K, "B", "mirror", "active", MIRROR["captured_at"])
        refused = []
        for order in (dict(F.order("MIRROR-COPY"), source="mirror"), F.order("ORD-35-RI", "Reinstatement p1", signed=False)):
            try:
                C.reinstate(led, {"target": "EV-35-C1", "order": order}, "EV-35-RI", 3)
            except Rejected as exc:
                refused.append(exc.reason)
        held = {"lots": {c: r["status"] for c, r in led.state(K)["lots"].items()}, "open": q.open_results(led, [K, S])}
        C.reinstate(led, REINSTATE, "EV-35-RI", 3)
        d.record(REV)
        after = {c: r["status"] for c, r in led.state(K)["lots"].items()}
        result = {"effective": effective, "conflicts": b.conflicts(), "refused": refused, "held": held,
                  "after": after, "history": led.state(K)["applied"], "decision": d.view("DEC-35-1"),
                  "reducer": [cancellation_case(20), cancellation_case(19)]}
        diff = {c: [before[c], held["lots"][c], after[c]] for c in "ABC"}
        record = PrivateRecord(root)
        wrote = [record.write("r38-4-diff", diff),
                 record.write("r38-4-review", {"check": "R38-4", "reviewer": "builder-only", "diff": digest(diff),
                                               "verdict": "copy_cannot_revive"})]
        return result, diff, wrote, record

    def test_group(self):
        with tempfile.TemporaryDirectory() as root:
            result, diff, wrote, record = self.scenario(root)
            self.assertEqual((result["effective"]["status"], result["effective"]["overridden"][-1]["source"]),
                             ("cancelled", "mirror"))
            self.assertEqual(result["conflicts"]["bsptcl-35/B"]["state"], "unresolved")
            self.assertEqual(result["refused"], ["not_an_order", "unsigned_order"])
            self.assertEqual(diff, {c: ["cancelled", "cancelled", "open"] for c in "ABC"})
            self.assertEqual(result["held"]["open"], ["bsptcl-34/1"])
            self.assertEqual(result["history"], ["EV-35-C1", "EV-35-RI"])
            self.assertEqual((result["decision"]["rationale"], result["decision"]["reversed_by"]),
                             ("Estimate revision required (synthetic)", ["DEC-35-2"]))
            # Existing reducer: an active listing stays a conflict (case 20); a revocation keeps the cancellation (case 19).
            self.assertEqual((result["reducer"][0]["status"], result["reducer"][0]["conflicts"]), ("cancelled", [True]))
            self.assertEqual((result["reducer"][1]["status"], [k for _, k in result["reducer"][1]["audit"]]),
                             ("open", ["cancelled", "reinstated"]))
            self.assertEqual(wrote, [True, True])
            again = self.scenario(root)
            self.assertEqual(digest(again[:2]), digest((result, diff)))
            self.assertEqual((again[2], record.names()), ([False, False], ["r38-4-diff", "r38-4-review"]))


if __name__ == "__main__":
    unittest.main()
