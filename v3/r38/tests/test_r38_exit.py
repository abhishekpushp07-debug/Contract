"""R38 exit: offline lifecycle for a cancellation, a partial withdrawal and a replacement tender; real examples stay pending."""
import os
import unittest

from v3.r38 import fixtures as F
from v3.r38.exit_check import NEW, K, run
from v3.r38.reuse import cancellation_case, retender_case, site_rows, site_search


class TestExitR38(unittest.TestCase):
    """R38-exit Cancellation, partial withdrawal and replacement keep siblings, history and links correct."""

    def test_exit(self):
        out, replay_equal = run()
        self.assertTrue(replay_equal)
        self.assertEqual(out["events"], ["EV-35-WB", "EV-35-CC"])
        self.assertEqual(out["lots"], {"A": "open", "B": "withdrawn", "C": "cancelled"})
        self.assertEqual((out["parent"]["discoverable"], out["parent"]["open_lots"]), (True, ["A"]))
        self.assertEqual((out["remaining"]["original"], out["remaining"]["remaining"]), (30, 20))
        self.assertIn("B | withdrawn by ORD-35-WB v1 (Withdrawal order p1 para 3)", out["detail"])
        self.assertIn("C | cancelled by ORD-35-CC v1 (Cancellation order p1 para 2)", out["detail"])
        self.assertEqual(out["edge"], ["confirmed", "35/2026-27"])
        self.assertEqual((out["identity"]["tender_key"], out["identity"]["retender_of"]),
                         ("bsptcl:52/2026-27", "bsptcl:35/2026-27"))
        self.assertEqual([(e["prior"], e["new"]) for e in out["lot_edges"]["edges"]], [("bsptcl-35/C", "bsptcl-52/1")])
        self.assertEqual(out["lot_edges"]["no_successor"], ["bsptcl-35/A", "bsptcl-35/B"])
        self.assertEqual((out["link"]["url"], out["link"]["round"]), ("https://bsptcl.invalid/tenders/52-2026-27", 2))
        self.assertEqual(out["search"], {"Gaya": [[K, "A"]], "Nalanda": [], "Patna": [[NEW, "1"]]})
        self.assertEqual((out["open_cache"]["results"], out["open_cache"]["evicted"]),
                         (["bsptcl-35/A"], {"bsptcl-35/B": "withdrawn", "bsptcl-35/C": "cancelled"}))
        self.assertEqual((out["history"]["replaced_by"], [c["lot"] for c in out["history"]["closure"]]), (NEW, ["B", "C"]))
        self.assertEqual(out["rollback"], {"suppressed": ["B", "C"], "history": ["EV-35-WB", "EV-35-CC"],
                                           "restored": {"A": "open", "B": "withdrawn", "C": "cancelled"}})
        self.assertEqual(out["replacement"], {"1": "open"})
        # Existing modules agree on their own synthetic cases: scoped package cancellation, withdrawal, lineage.
        self.assertEqual(cancellation_case(3)["lots"], {"02": "open", "1": "open", "2": "cancelled"})
        self.assertEqual(cancellation_case(7)["status"], "withdrawn")
        self.assertEqual(retender_case("Replaces BR71 | Works-07 | 2026-27 | First call | Package 02 -> Package E")["successors"],
                         ["BR95"])

    def test_site_library(self):
        """R38-exit The archive site's own search library keeps the open sibling and files B under withdrawn."""
        led = F.ledger(F.event("EV-35-WB", "withdrawn", ["B"], 2, F.order("ORD-35-WB", "Order p1")),
                       F.cancellation(lots=("C",), seq=3, oid="ORD-35-CC", eid="EV-35-CC"))
        got = site_search(site_rows(led, [K]), ["q=Grid", "q=Grid&lotStatus=unmarked", "q=Grid&lotStatus=withdrawn"])
        self.assertEqual(got, {"q=Grid": [[K, "A"]], "q=Grid&lotStatus=unmarked": [[K, "A"]],
                               "q=Grid&lotStatus=withdrawn": [[K, "B"]]})

    @unittest.skipUnless(os.environ.get("RUN_BROWSER") == "1", "browser observation is opt-in (RUN_BROWSER=1)")
    def test_site(self):
        from v3.r38.site import observe
        seen = observe()
        nit82, rfp14 = seen["bsbccl-nit82-2025"], seen["bsbccl-rfp14-2026"]
        self.assertEqual((nit82["lots"], rfp14["lots"]), ([["works", "withdrawn", None]], [["works", "cancelled", None]]))
        for record, label, order in ((nit82, "Withdrawn", "Cancellation order, 19 May 2026"),
                                     (rfp14, "Cancelled", "Second corrigendum, 7 December 2026")):
            self.assertIn(label, record["detail"])
            self.assertIn("No active deadline", record["detail"])
            self.assertIn(order, record["detail"])
            self.assertEqual(record["hits"], {"default": True, "&lotStatus=unmarked": False})


if __name__ == "__main__":
    unittest.main()
