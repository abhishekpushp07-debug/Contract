from copy import deepcopy
from hashlib import sha256
from itertools import permutations
import unittest

from lots import inspect
from rounds import trace
from rounds.fixtures import fixture, invitation, order


def only(panel):
    one, = trace(panel)["rounds"]
    return one


def replace_text(item, old, new):
    item["text"] = item["text"].replace(old, new)
    item["receipt"]["sha256"] = sha256(item["text"].encode()).hexdigest()


class TraceTests(unittest.TestCase):
    def test_exact_package_and_historical_register(self):
        panel = fixture(2)
        before = deepcopy(panel)
        result = only(panel)
        original = only(dict(panel, orders=[]))
        self.assertEqual(before, panel)
        self.assertEqual(result["register"], inspect(panel["invitations"][0]))
        self.assertEqual(result["lots"]["2"]["status"], "cancelled")
        for code in ("1", "02", "8"):
            self.assertEqual(result["lots"][code], original["lots"][code])
        result["timeline"][1]["observations"][0]["receipt"]["url"] = "changed"
        self.assertEqual(before, panel)

    def test_different_round_and_issuer(self):
        panel = fixture(1)
        panel["invitations"].append(invitation(call="II"))
        first = trace(panel)
        self.assertEqual(len(first["rounds"]), 3)
        for item in first["rounds"]:
            buyer = item["register"]["parent"]["profile"]["buyer"]
            targeted = (buyer, item["round"]) == ("parks", "I")
            for code in ("1", "2", "02"):
                self.assertEqual(item["lots"][code]["status"], "cancelled" if targeted else "open")
            self.assertEqual(item["lots"]["8"]["status"], "withdrawn")
        panel["invitations"].reverse()
        self.assertEqual(trace(panel), first)

    def test_custom_register_different_code_kind_and_no_qualifiers(self):
        from identity.fixtures import delivery
        from lots import scope
        panel = fixture(2)
        invite = panel["invitations"][0]
        notice = delivery(buyer="roads", title="Bus stands", reference="R-94")
        issue = invite["events"][0]
        invite["delivery"] = notice
        issue.update(scope=scope(notice), expected=["A/03", "A/3"], documents=[],
                     add=[dict(label="Group " + k, deadline="2026-07-01T12:00", citation="A")
                          for k in ("A/03", "A/3")])
        item = panel["orders"][0]
        item["scope"] = scope(notice)
        replace_text(item, "Buyer: parks\nReference: FP-16\nYear: 2026-27\nRound: I",
                     "Buyer: roads\nReference: R-94")
        replace_text(item, "Package 2", "Group A/03")
        state = only(panel)["lots"]
        self.assertEqual(state["A/03"]["status"], "cancelled")
        self.assertTrue(state["A/3"]["active"])

    def test_effective_and_known_boundaries(self):
        panel = fixture(3)
        baseline = only(dict(panel, orders=[]))
        at = dict(panel, as_of="2026-04-08T10:00:00", known_at="2026-04-09T12:00:00Z")
        self.assertEqual(only(at)["lots"]["1"]["status"], "withdrawn")
        self.assertEqual(only(dict(at, as_of="2026-04-08T09:59:59")), baseline)
        self.assertEqual(only(dict(at, known_at="2026-04-09T11:59:59Z")), baseline)
        early = trace(dict(panel, known_at="2026-04-02T11:59:59Z"))
        self.assertFalse(early["rounds"])
        self.assertTrue(early["review_required"])

    def test_expiry_and_absent_deadline_never_imply_termination(self):
        panel = fixture(2)
        del panel["invitations"][0]["events"][0]["add"][0]["deadline"]
        result = only(dict(panel, as_of="2026-05-20T11:00:00"))
        self.assertEqual(result["lots"]["02"]["status"], "elapsed")
        self.assertEqual(result["lots"]["2"]["status"], "cancelled")
        self.assertEqual(result["lots"]["1"]["status"], "published")
        self.assertTrue(result["lots"]["1"]["review_required"])
        self.assertFalse(any(row["active"] for row in result["lots"].values()))

    def test_partial_conflict_retains_both_claims(self):
        panel = fixture(3)
        panel["orders"].append(order(panel["invitations"][0], "Cancel only Package 2", "Z-11",
                                     effective="2026-04-08T10:00:00"))
        report = trace(panel)
        self.assertTrue(report["review_required"])
        lots = report["rounds"][0]["lots"]
        self.assertEqual(lots["2"]["status"], "conflict")
        self.assertEqual(lots["2"]["timeline"], ["issue", "W-7", "Z-11"])
        self.assertFalse(lots["2"]["active"])
        self.assertEqual(lots["1"]["status"], "withdrawn")
        self.assertEqual(lots["02"]["status"], "withdrawn")
        panel["orders"].reverse()
        self.assertEqual(trace(panel), report)

    def test_exact_retries_and_new_observations(self):
        panel = fixture(2)
        first = panel["orders"][0]
        second = deepcopy(first)
        second["receipt"]["observed_at"] = "2026-04-10T10:00:00Z"
        second["processed_at"] = "2026-04-11T11:00:00Z"
        result = only(dict(panel, orders=[second, first]))
        self.assertEqual(len(result["timeline"][1]["observations"]), 2)
        self.assertEqual(result["lots"]["2"]["timeline"], ["issue", "C-4"])
        for reading in permutations([first, second, deepcopy(first)]):
            self.assertEqual(only(dict(panel, orders=list(reading))), result)

    def test_conflicting_capture_and_logical_order(self):
        panel = fixture(2)
        other = order(panel["invitations"][0], "Cancel entire NIT", effective="2026-06-23")
        panel["orders"].append(other)
        with self.assertRaisesRegex(ValueError, "Conflicting capture"):
            trace(panel)
        other["receipt"]["observed_at"] = "2026-04-09T10:30:00Z"
        with self.assertRaisesRegex(ValueError, "Conflicting issuer order"):
            trace(panel)

    def test_malformed_or_detached_orders_fail(self):
        for old, new in [("FP-16", "FP-016"), ("parks", "water"), ("Round: I", "Round: II"),
                         ("2026-27", "2025-26"), ("C-4", "issue"), ("Package 2", "Lot 2"),
                         ("Package 2", "Package 8"), ("Package 2", "Package 2, 02"),
                         ("Package 2", "Package 12"), ("2026-04-07", "2026-04-09"),
                         ("2026-04-07", "2026-03-30"), ("Cancel only Package 2", "Open"),
                         ("Cancel only Package 2", "Cancel entire NIT\nAction: Cancel only Package 2")]:
            with self.subTest(change=new), self.assertRaises(ValueError):
                panel = fixture(2)
                replace_text(panel["orders"][0], old, new)
                trace(panel)

    def test_no_widening_or_unverifiable_evidence(self):
        for changes in [dict(scope={"selector": "west"}), dict(scope={"source_key": "unknown"}),
                        dict(scope={"tender_id": "unknown"}), dict(receipt={"sha256": "a" * 64}),
                        dict(receipt={"observed_at": "2026-04-09T12:00:01Z"}),
                        dict(receipt={"url": "https://elsewhere.example/order"}),
                        dict(receipt={"url": "https://board.example/x?id=1"}),
                        dict(receipt={"access": "copy"})]:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                panel = fixture(2)
                for field, change in changes.items():
                    panel["orders"][0][field].update(change)
                trace(panel)
        for n in range(3):
            with self.subTest(n=n), self.assertRaises(ValueError):
                panel = fixture(2)
                item = panel["invitations"][0]
                if n == 0:
                    item["events"][0]["expected"].append("3")
                elif n == 1:
                    item["select"] = "2"
                else:
                    panel["orders"] *= 129
                trace(panel)
