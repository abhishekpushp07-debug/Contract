"""R38 group 1 (terminal events): A, B and A-prime runs on a synthetic replica of BSPTCL notice 35."""
import tempfile
import unittest

from v3.r38 import fixtures as F
from v3.r38 import terminal as T
from v3.r38.core import PrivateRecord, Rejected, digest
from v3.r38.reuse import award_case, cancellation_case

K = "bsptcl-35"
ALL = {"A": "cancelled", "B": "cancelled", "C": "cancelled"}


def cancelled():
    return F.ledger(F.cancellation())


class TestR38_01(unittest.TestCase):
    """R38.01 The bound, signed cancellation order governs notice 35 whatever the template badge says."""

    def test_a_original(self):
        led = cancelled()
        view = T.govern(led, K, {"badge": "Cancelled", "observed_at": "2026-12-12T08:00:00Z"})
        self.assertEqual((view["issuer"], view["notice"], view["lots"]), ("BSPTCL", "35/2026-27", ALL))
        self.assertEqual((view["governed_by"], view["template_disagrees"], view["warnings"]), (["ORD-35-C1"], [], []))
        for wrong, field in ((F.order("ORD-X", issuer="BSPGCL"), "issuer"), (F.order("ORD-Y", notice="36/2026-27"), "notice")):
            with self.assertRaises(Rejected) as refused:
                led.append(F.event("EV-" + field, "cancelled", ["A"], 3, wrong))
            self.assertEqual(refused.exception.reason, "order_not_bound")
        self.assertEqual(len(led.events), 1)

    def test_b_changed(self):
        led = cancelled()
        sibling = led.state("bsptcl-34")
        view = T.govern(led, K, {"badge": "Active", "observed_at": "2026-12-12T08:00:00Z"})
        self.assertEqual(view["lots"], ALL)
        self.assertEqual(view["governed_by"], ["ORD-35-C1"])
        self.assertEqual(view["template_disagrees"], ["A", "B", "C"])
        self.assertEqual(view["warnings"], ["template_active_after_order"])
        badge = dict(F.order("TPL-35"), source="template")
        with self.assertRaises(Rejected) as refused:
            led.append(F.event("EV-TPL", "reinstated", ["A"], 3, badge, target="EV-35-C1"))
        self.assertEqual(refused.exception.reason, "not_an_order")
        self.assertEqual(T.govern(led, "bsptcl-34", {"badge": "Active"})["lots"], {"1": "open"})
        self.assertEqual(led.state("bsptcl-34"), sibling)
        self.assertEqual(len(led.events), 1)

    def test_a_replay(self):
        first = digest(T.govern(cancelled(), K, {"badge": "Cancelled", "observed_at": "2026-12-12T08:00:00Z"}))
        led = cancelled()
        self.assertFalse(led.append(F.cancellation()))
        self.assertEqual(len(led.events), 1)
        self.assertEqual(digest(T.govern(led, K, {"badge": "Cancelled", "observed_at": "2026-12-12T08:00:00Z"})), first)


WITHDRAWAL = {"operative": "Package B of NIT 35/2026-27 is hereby withdrawn.", "lots": ["B"],
              "order": F.order("ORD-35-W2", "Order p1 para 1")}
SUSPENSION = {"operative": "The process for Package B is suspended pending review by the technical committee.",
              "lots": ["B"], "order": F.order("ORD-35-S2", "Order p1 para 1"),
              "review": "Technical committee review of a complaint (synthetic)",
              "resume_on": "A further issuer order lifting the suspension"}


class TestR38_02(unittest.TestCase):
    """R38.02 A suspension stays a separate, non-terminal event that keeps its review and resumption conditions."""

    def test_a_original(self):
        led = F.ledger()
        event = T.lifecycle_event(WITHDRAWAL, "EV-35-W2", 2, K)
        self.assertEqual((event["kind"], "conditions" in event), ("withdrawn", False))
        self.assertTrue(led.append(event))
        self.assertEqual(T.describe(led, K, "B"), {"status": "withdrawn", "terminal": True, "conditions": None,
                                                   "order": "ORD-35-W2"})
        self.assertEqual(T.describe(led, K, "A")["status"], "open")

    def test_b_changed(self):
        led = F.ledger()
        event = T.lifecycle_event(SUSPENSION, "EV-35-S2", 2, K)
        self.assertEqual(event["kind"], "suspended")
        led.append(event)
        self.assertEqual(T.describe(led, K, "B"), {
            "status": "suspended", "terminal": False, "order": "ORD-35-S2",
            "conditions": {"review": "Technical committee review of a complaint (synthetic)",
                           "resume_on": "A further issuer order lifting the suspension"}})
        self.assertEqual([T.describe(led, K, c)["status"] for c in ("A", "C")], ["open", "open"])
        self.assertEqual(led.open_lots("bsptcl-34"), ["1"])
        bare = dict(SUSPENSION, review=None)
        with self.assertRaises(Rejected) as refused:
            led.append(T.lifecycle_event(bare, "EV-35-S3", 3, K))
        self.assertEqual(refused.exception.reason, "suspension_without_conditions")
        with self.assertRaises(Rejected) as mixed:
            T.lifecycle_event(dict(SUSPENSION, operative="Package B is withdrawn and suspended."), "EV-x", 3, K)
        self.assertEqual(mixed.exception.reason, "ambiguous_action")
        led.append(F.event("EV-35-R2", "resumed", ["B"], 4, F.order("ORD-35-R2", "Order p1"), target="EV-35-S2"))
        self.assertEqual(T.describe(led, K, "B")["status"], "open")

    def test_a_replay(self):
        led = F.ledger(T.lifecycle_event(WITHDRAWAL, "EV-35-W2", 2, K))
        first = digest(T.describe(led, K, "B"))
        self.assertFalse(led.append(T.lifecycle_event(WITHDRAWAL, "EV-35-W2", 2, K)))
        fresh = F.ledger(T.lifecycle_event(WITHDRAWAL, "EV-35-W2", 2, K))
        self.assertEqual((digest(T.describe(fresh, K, "B")), len(led.events)), (first, 1))


BEFORE, AFTER = "2026-12-15T10:00:00Z", "2026-12-21T10:00:00Z"


class TestR38_03(unittest.TestCase):
    """R38.03 An elapsed cutoff closes submission but never supplies a cancellation."""

    def test_a_original(self):
        view = T.classify(F.ledger(), K, BEFORE)
        self.assertEqual(view["A"], {"status": "open", "submission_closed": False, "cancelled": False, "evidence": None})
        self.assertEqual({c: v["status"] for c, v in view.items()}, {"A": "open", "B": "open", "C": "open"})

    def test_b_changed(self):
        led = F.ledger()
        view = T.classify(led, K, AFTER)
        self.assertEqual(view, {c: {"status": "expired", "submission_closed": True, "cancelled": False, "evidence": None}
                                for c in "ABC"})
        clock = dict(F.order("CLOCK-35"), source="clock")
        with self.assertRaises(Rejected) as refused:
            led.append(F.event("EV-CLK", "cancelled", ["A", "B", "C"], 2, clock))
        self.assertEqual(refused.exception.reason, "not_an_order")
        self.assertEqual(T.classify(led, "bsptcl-34", AFTER)["1"]["status"], "open")
        led.append(F.cancellation(lots=("C",)))
        view = T.classify(led, K, AFTER)
        self.assertEqual((view["C"]["status"], view["C"]["evidence"], view["A"]["status"]), ("cancelled", "ORD-35-C1", "expired"))

    def test_a_replay(self):
        first = digest(T.classify(F.ledger(), K, BEFORE))
        T.classify(F.ledger(), K, AFTER)
        led = F.ledger()
        self.assertEqual((digest(T.classify(led, K, BEFORE)), led.events), (first, []))


CLOSE = F.event("EV-35-CL", "closed", ["A", "B", "C"], 2, F.order("ORD-35-CL", "Closure notice p1", signed=False))
DECISION = {"id": "DEC-35-07", "issuer": "BSPTCL", "date": "2026-12-28"}


def award(**change):
    e = F.event("EV-35-AW", "awarded", ["A"], 3, F.order("ORD-35-AW", "Award letter p1"), decision=DECISION,
                winner="Bidder-07 (synthetic firm)")
    e.update(change)
    return e


class TestR38_04(unittest.TestCase):
    """R38.04 An award names its supporting decision; an ordinary closure names no winner."""

    def test_a_original(self):
        out = T.outcome(F.ledger(CLOSE, award()), K)
        self.assertEqual(out["A"], {"status": "awarded", "winner": "Bidder-07 (synthetic firm)", "decision": "DEC-35-07",
                                    "decision_date": "2026-12-28"})
        self.assertEqual(out["B"], {"status": "closed", "winner": None, "decision": None, "decision_date": None})
        self.assertEqual((award_case(1)["reference"], award_case(4)), ("CN/46", {"outcome": "provisional_ranking",
                                                                               "lifecycle": "closed", "reference": None}))

    def test_b_changed(self):
        led = F.ledger(CLOSE)
        before = T.outcome(led, K)
        for bad in (award(decision=None), award(decision=dict(DECISION, issuer="BSPGCL"))):
            with self.assertRaises(Rejected) as refused:
                led.append(bad)
            self.assertEqual(refused.exception.reason, "award_without_decision")
        out = T.outcome(led, K)
        self.assertEqual(out, before)
        self.assertEqual(out["A"], {"status": "closed", "winner": None, "decision": None, "decision_date": None})
        self.assertEqual((len(led.events), T.outcome(led, "bsptcl-34")["1"]["status"]), (1, "open"))

    def test_a_replay(self):
        first = digest(T.outcome(F.ledger(CLOSE, award()), K))
        led = F.ledger(CLOSE, award())
        self.assertEqual([led.append(CLOSE), led.append(award())], [False, False])
        self.assertEqual((digest(T.outcome(led, K)), len(led.events)), (first, 2))


OK1 = {"at": "2026-12-10T06:00:00Z", "http": 200, "status": "active", "url": F.HOST + "/tenders/35"}
OK2 = dict(OK1, at="2026-12-12T06:00:00Z")
DENIED = {"at": "2026-12-12T06:00:00Z", "http": 403, "url": F.HOST + "/tenders/35"}


class TestR38_05(unittest.TestCase):
    """R38.05 An access failure leaves the current status unresolved and keeps the last verified observation."""

    def test_a_original(self):
        obs = T.Observations()
        self.assertEqual([obs.observe(K, OK1), obs.observe(K, OK2)], [True, True])
        self.assertEqual(obs.view(K), {"current": "active", "health": {"state": "ok", "at": OK2["at"], "http": 200},
                                       "last_verified": {"status": "active", "at": OK2["at"], "url": OK1["url"]}})

    def test_b_changed(self):
        obs, led = T.Observations(), F.ledger()
        obs.observe("bsptcl-34", dict(OK1, url=F.HOST + "/tenders/34"))
        sibling = obs.view("bsptcl-34")
        obs.observe(K, OK1)
        obs.observe(K, DENIED)
        self.assertEqual(obs.view(K), {"current": "unresolved",
                                       "health": {"state": "access_failed", "at": DENIED["at"], "http": 403},
                                       "last_verified": {"status": "active", "at": OK1["at"], "url": OK1["url"]}})
        obs.observe(K, dict(DENIED, at="2026-12-13T06:00:00Z", http=404))
        self.assertEqual((obs.view(K)["current"], obs.view(K)["health"]["state"]), ("unresolved", "vanished"))
        self.assertEqual(obs.view(K)["last_verified"]["at"], OK1["at"])
        self.assertEqual(obs.view("bsptcl-34"), sibling)
        self.assertEqual((led.open_lots(K), led.events), (["A", "B", "C"], []))

    def test_a_replay(self):
        obs = T.Observations()
        obs.observe(K, OK1)
        obs.observe(K, OK2)
        first = digest(obs.view(K))
        self.assertEqual([obs.observe(K, OK1), obs.observe(K, OK2)], [False, False])
        fresh = T.Observations()
        fresh.observe(K, OK1)
        fresh.observe(K, OK2)
        self.assertEqual((digest(obs.view(K)), digest(fresh.view(K))), (first, first))


class TestGroupR38_1(unittest.TestCase):
    """R38-1 A vanished webpage alone is not evidence of cancellation; only the bound order is."""

    def scenario(self, root):
        led, obs = F.ledger(), T.Observations()
        obs.observe(K, OK1)
        obs.observe(K, dict(DENIED, http=404))
        vanished = obs.view(K)
        try:
            led.append(F.event("EV-GONE", "cancelled", ["A", "B", "C"], 2, dict(F.order("PAGE-404"), source="page_missing")))
            refused = None
        except Rejected as exc:
            refused = exc.reason
        before = {"listing": vanished["current"], "lots": T.classify(led, K, "2026-12-12T07:00:00Z"),
                  "template": T.govern(led, K, {"badge": "Active"})["template_disagrees"]}
        led.append(F.cancellation())
        led.append(T.lifecycle_event(dict(SUSPENSION, lots=["1"], order=F.order("ORD-34-S1", "Order p1",
                                                                                 notice="34/2026-27")), "EV-34-S1", 2, "bsptcl-34"))
        after = {"listing": obs.view(K)["current"], "lots": T.classify(led, K, AFTER),
                 "template": T.govern(led, K, {"badge": "Active"})["template_disagrees"]}
        result = {"refused": refused, "vanished": vanished, "before": before, "after": after,
                  "outcome": T.outcome(led, K), "sibling": T.describe(led, "bsptcl-34", "1"),
                  "reducer": cancellation_case(20)}
        diff = {code: [before["lots"][code]["status"], after["lots"][code]["status"]] for code in "ABC"}
        record = PrivateRecord(root)
        wrote = [record.write("r38-1-diff", diff),
                 record.write("r38-1-review", {"check": "R38-1", "reviewer": "builder-only", "diff": digest(diff),
                                               "verdict": "vanished_page_not_cancellation"})]
        return result, diff, wrote, record

    def test_group(self):
        with tempfile.TemporaryDirectory() as root:
            result, diff, wrote, record = self.scenario(root)
            self.assertEqual(result["refused"], "not_an_order")
            self.assertEqual((result["vanished"]["current"], result["vanished"]["health"]["state"]), ("unresolved", "vanished"))
            self.assertEqual(result["vanished"]["last_verified"]["status"], "active")
            self.assertEqual({c: v["cancelled"] for c, v in result["before"]["lots"].items()}, {"A": False, "B": False, "C": False})
            self.assertEqual(diff, {c: ["open", "cancelled"] for c in "ABC"})
            self.assertEqual({c: v["evidence"] for c, v in result["after"]["lots"].items()}, {c: "ORD-35-C1" for c in "ABC"})
            self.assertEqual((result["before"]["template"], result["after"]["template"]), ([], ["A", "B", "C"]))
            self.assertEqual({c: v["winner"] for c, v in result["outcome"].items()}, {"A": None, "B": None, "C": None})
            self.assertEqual((result["sibling"]["status"], result["sibling"]["terminal"]), ("suspended", False))
            # Existing reducer agrees: an active listing never overrides the issuer order (its synthetic case 20).
            self.assertEqual((result["reducer"]["status"], result["reducer"]["conflicts"]), ("cancelled", [True]))
            self.assertIn("active_listing_conflict", result["reducer"]["warnings"])
            self.assertEqual(wrote, [True, True])
            again = self.scenario(root)
            self.assertEqual(digest(again[:2]), digest((result, diff)))
            self.assertEqual(again[2], [False, False])
            self.assertEqual(record.names(), ["r38-1-diff", "r38-1-review"])


if __name__ == "__main__":
    unittest.main()
