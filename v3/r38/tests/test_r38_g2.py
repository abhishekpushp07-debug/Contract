"""R38 group 2 (partial changes): scoped cancellations and withdrawals leave sibling packages open and findable."""
import tempfile
import unittest

from v3.r38 import fixtures as F
from v3.r38 import partial as P
from v3.r38.core import PrivateRecord, Rejected, digest
from v3.r38.reuse import cancellation_case, site_rows, site_search

K, S = "bsptcl-35", "bsptcl-34"
ORDER = F.order("ORD-35-C1", "Cancellation order p1 para 2")


class TestR38_06(unittest.TestCase):
    """R38.06 A cancellation naming package B writes an event for B only; A and C stay available."""

    def test_a_original(self):
        led = F.ledger()
        event = P.bind_packages(led, K, {"packages": "Entire tender", "order": ORDER}, "EV-35-C1", 2)
        self.assertEqual(event["lots"], ["A", "B", "C"])
        self.assertEqual(led.open_lots(K), [])

    def test_b_changed(self):
        led = F.ledger()
        event = P.bind_packages(led, K, {"packages": ["Package B"], "order": ORDER}, "EV-35-C1", 2)
        self.assertEqual(event["lots"], ["B"])
        lots = led.state(K)["lots"]
        self.assertEqual({c: (r["status"], r["by"]) for c, r in lots.items()},
                         {"A": ("open", None), "B": ("cancelled", "EV-35-C1"), "C": ("open", None)})
        with self.assertRaises(Rejected) as refused:
            P.bind_packages(led, K, {"packages": ["Package D"], "order": F.order("ORD-35-C2")}, "EV-35-C2", 3)
        self.assertEqual(refused.exception.reason, "unknown_package")
        self.assertEqual((len(led.events), led.open_lots(S)), (1, ["1"]))

    def test_a_replay(self):
        led = F.ledger()
        P.bind_packages(led, K, {"packages": "Entire tender", "order": ORDER}, "EV-35-C1", 2)
        first = digest(led.state(K))
        P.bind_packages(led, K, {"packages": "entire NIT", "order": ORDER}, "EV-35-C1", 2)
        fresh = F.ledger()
        P.bind_packages(fresh, K, {"packages": "Entire tender", "order": ORDER}, "EV-35-C1", 2)
        self.assertEqual((digest(led.state(K)), digest(fresh.state(K)), len(led.events)), (first, first, 1))


WITHDRAW = F.order("ORD-35-Q1", "Partial withdrawal order p1 item 4")


class TestR38_07(unittest.TestCase):
    """R38.07 Withdrawing ten of thirty identical units leaves twenty visible; an overdraw is refused."""

    def test_a_original(self):
        q = P.Quantities(F.tender())
        self.assertTrue(q.withdraw(WITHDRAW, "A", "breaker", 10, "nos"))
        self.assertEqual(q.visible()["A/breaker"], {"original": 30, "withdrawn": 10, "remaining": 20, "unit": "nos",
                                                    "orders": ["ORD-35-Q1"]})

    def test_b_changed(self):
        q = P.Quantities(F.tender())
        before = q.visible()
        with self.assertRaises(Rejected) as refused:
            q.withdraw(WITHDRAW, "A", "breaker", 31, "nos")
        self.assertEqual((refused.exception.reason, refused.exception.detail), ("negative_remaining", {"remaining": -1}))
        with self.assertRaises(Rejected) as unit:
            q.withdraw(WITHDRAW, "A", "breaker", 10, "sets")
        self.assertEqual(unit.exception.reason, "unit_mismatch")
        self.assertEqual(q.visible(), before)
        self.assertEqual(q.visible()["A/breaker"]["remaining"], 30)
        self.assertEqual(q.visible()["B/tower"], {"original": 12, "withdrawn": 0, "remaining": 12, "unit": "nos", "orders": []})

    def test_a_replay(self):
        q = P.Quantities(F.tender())
        q.withdraw(WITHDRAW, "A", "breaker", 10, "nos")
        first = digest(q.visible())
        self.assertFalse(q.withdraw(WITHDRAW, "A", "breaker", 10, "nos"))
        fresh = P.Quantities(F.tender())
        fresh.withdraw(WITHDRAW, "A", "breaker", 10, "nos")
        self.assertEqual((q.visible()["A/breaker"]["remaining"], digest(q.visible()), digest(fresh.visible())),
                         (20, first, first))


def cancel(code, seq):
    return F.event(f"EV-35-C{code}", "cancelled", [code], seq, F.order(f"ORD-35-C{code}", "Order p1"))


class TestR38_08(unittest.TestCase):
    """R38.08 A parent with one eligible open lot stays discoverable after partial cancellation."""

    def test_a_original(self):
        view = P.parent_state(F.ledger(cancel("B", 2)), K)
        self.assertEqual(view, {"tender": K, "status": "open", "discoverable": True, "open_lots": ["A", "C"],
                                "closed_lots": {"B": "cancelled"}})

    def test_b_changed(self):
        led = F.ledger(cancel("B", 2), cancel("C", 3))
        view = P.parent_state(led, K)
        self.assertEqual((view["status"], view["discoverable"], view["open_lots"]), ("open", True, ["A"]))
        self.assertEqual(view["closed_lots"], {"B": "cancelled", "C": "cancelled"})
        self.assertEqual(P.parent_state(led, S)["open_lots"], ["1"])
        led.append(cancel("A", 4))
        self.assertEqual((P.parent_state(led, K)["status"], P.parent_state(led, K)["discoverable"]), ("closed", False))

    def test_a_replay(self):
        first = digest(P.parent_state(F.ledger(cancel("B", 2)), K))
        led = F.ledger(cancel("B", 2))
        self.assertFalse(led.append(cancel("B", 2)))
        self.assertEqual((digest(P.parent_state(led, K)), len(led.events)), (first, 1))


ORDERS = {"ORD-35-WB": {"1": {"citation": "Withdrawal order p1 para 3", "url": F.HOST + "/orders/ORD-35-WB/v1"},
                        "2": {"citation": "Revised withdrawal order p1 para 2", "url": F.HOST + "/orders/ORD-35-WB/v2"}},
          "ORD-35-WC": {"1": {"citation": "Withdrawal order p2 para 1", "url": F.HOST + "/orders/ORD-35-WC/v1"}}}


def withdrawn():
    return F.ledger(F.event("EV-35-WB", "withdrawn", ["B"], 2, F.order("ORD-35-WB", "Revised order", version=2)),
                    F.event("EV-35-WC", "withdrawn", ["C"], 3, F.order("ORD-35-WC", "Order p2")))


class TestR38_09(unittest.TestCase):
    """R38.09 The detail page shows each withdrawn lot with its governing order version and citation."""

    def test_a_original(self):
        led = withdrawn()
        page = P.render_detail(led.tenders[K], P.order_lot_join(led, K), ORDERS)
        self.assertEqual(page["page"].splitlines(), [
            "BSPTCL 35/2026-27: Grid substation strengthening (synthetic)",
            "A | open",
            "B | withdrawn by ORD-35-WB v2 (Revised withdrawal order p1 para 2) https://bsptcl.invalid/orders/ORD-35-WB/v2",
            "C | withdrawn by ORD-35-WC v1 (Withdrawal order p2 para 1) https://bsptcl.invalid/orders/ORD-35-WC/v1"])

    def test_b_changed(self):
        led = withdrawn()
        published = P.render_detail(led.tenders[K], P.order_lot_join(led, K), ORDERS)
        join = P.order_lot_join(led, K)
        join["C"]["order"] = None
        with self.assertRaises(Rejected) as refused:
            P.render_detail(led.tenders[K], join, ORDERS)
        self.assertEqual((refused.exception.reason, refused.exception.detail), ("withdrawn_lot_without_order", {"lot": "C"}))
        join["C"] = {"status": "open", "order": None, "version": None}
        rows = {r["lot"]: r for r in P.render_detail(led.tenders[K], join, ORDERS)["rows"]}
        self.assertEqual((rows["B"]["order"], rows["B"]["version"]), ("ORD-35-WB", 2))
        again = P.render_detail(led.tenders[K], P.order_lot_join(led, K), ORDERS)
        self.assertEqual(again["sha256"], published["sha256"])
        self.assertEqual(P.render_detail(led.tenders[S], P.order_lot_join(led, S), ORDERS)["page"].splitlines()[1], "1 | open")

    def test_a_replay(self):
        led = withdrawn()
        first = P.render_detail(led.tenders[K], P.order_lot_join(led, K), ORDERS)["sha256"]
        fresh = withdrawn()
        self.assertEqual(P.render_detail(fresh.tenders[K], P.order_lot_join(fresh, K), ORDERS)["sha256"], first)
        self.assertEqual(len(fresh.events), 2)


class TestR38_10(unittest.TestCase):
    """R38.10 Filtering by an unaffected lot's district still returns the open package after a sibling cancellation."""

    def test_a_original(self):
        idx = P.SearchIndex()
        idx.rebuild(F.ledger(), [K, S])
        self.assertEqual((idx.filter("Gaya"), idx.filter("Nalanda")), ([[S, "1"], [K, "A"]], [[K, "B"]]))
        self.assertEqual(idx.facets[K], ["Gaya", "Nalanda", "Patna"])

    def test_b_changed(self):
        led = F.ledger(cancel("B", 2))
        idx = P.SearchIndex()
        idx.rebuild(led, [K, S])
        self.assertEqual((idx.filter("Gaya"), idx.filter("Nalanda")), ([[S, "1"], [K, "A"]], []))
        self.assertEqual((idx.facets[K], idx.facets[S]), (["Gaya", "Patna"], ["Gaya"]))
        # The archive site's own search library (Node, offline) agrees for its no-withdrawal filter.
        site = site_search(site_rows(led, [K]), ["state=Bihar&district=Gaya&lotStatus=unmarked",
                                                 "state=Bihar&district=Nalanda&lotStatus=unmarked"])
        self.assertEqual(list(site.values()), [[[K, "A"]], []])

    def test_a_replay(self):
        first = P.SearchIndex().rebuild(F.ledger(), [K, S])
        P.SearchIndex().rebuild(F.ledger(cancel("B", 2)), [K, S])
        idx = P.SearchIndex()
        self.assertEqual((idx.rebuild(F.ledger(), [K, S]), idx.rebuild(F.ledger(), [K, S])), (first, first))


class TestGroupR38_2(unittest.TestCase):
    """R38-2 A cancelled lot cannot remove its still-open siblings from state, quantities, detail or search."""

    def scenario(self, root):
        led, idx, q = F.ledger(), P.SearchIndex(), P.Quantities(F.tender())
        idx.rebuild(led, [K, S])
        before = {"parent": P.parent_state(led, K), "gaya": idx.filter("Gaya"), "patna": idx.filter("Patna")}
        P.bind_packages(led, K, {"packages": ["Package B"], "order": ORDER}, "EV-35-C1", 2)
        q.withdraw(WITHDRAW, "A", "breaker", 10, "nos")
        idx.rebuild(led, [K, S])
        page = P.render_detail(led.tenders[K], P.order_lot_join(led, K),
                               {"ORD-35-C1": {"1": {"citation": "Cancellation order p1 para 2", "url": F.HOST + "/o/C1"}}})
        after = {"parent": P.parent_state(led, K), "gaya": idx.filter("Gaya"), "patna": idx.filter("Patna")}
        site = site_search(site_rows(led, [K]), ["q=Grid&lotStatus=unmarked", "state=Bihar&district=Patna&lotStatus=unmarked"])
        result = {"before": before, "after": after, "quantities": q.visible()["A/breaker"], "page": page["page"],
                  "site": site, "reducer": cancellation_case(10)}
        diff = {"open_lots": [before["parent"]["open_lots"], after["parent"]["open_lots"]],
                "A/breaker_remaining": [30, result["quantities"]["remaining"]]}
        record = PrivateRecord(root)
        wrote = [record.write("r38-2-diff", diff),
                 record.write("r38-2-review", {"check": "R38-2", "reviewer": "builder-only", "diff": digest(diff),
                                               "verdict": "siblings_stay_open"})]
        return result, diff, wrote, record

    def test_group(self):
        with tempfile.TemporaryDirectory() as root:
            result, diff, wrote, record = self.scenario(root)
            self.assertEqual(diff, {"open_lots": [["A", "B", "C"], ["A", "C"]], "A/breaker_remaining": [30, 20]})
            self.assertEqual((result["after"]["parent"]["status"], result["after"]["gaya"], result["after"]["patna"]),
                             ("open", [[S, "1"], [K, "A"]], [[K, "C"]]))
            self.assertIn("B | cancelled by ORD-35-C1 v1 (Cancellation order p1 para 2)", result["page"])
            self.assertIn("A | open\n", result["page"])
            self.assertEqual(result["site"], {"q=Grid&lotStatus=unmarked": [[K, "A"]],
                                              "state=Bihar&district=Patna&lotStatus=unmarked": [[K, "C"]]})
            self.assertEqual((result["reducer"]["lots"], result["reducer"]["active"]),
                             ({"A": "open", "B": "cancelled", "C": "open"}, ["A", "C"]))
            self.assertEqual(wrote, [True, True])
            again = self.scenario(root)
            self.assertEqual(digest(again[:2]), digest((result, diff)))
            self.assertEqual((again[2], record.names()), ([False, False], ["r38-2-diff", "r38-2-review"]))


if __name__ == "__main__":
    unittest.main()
