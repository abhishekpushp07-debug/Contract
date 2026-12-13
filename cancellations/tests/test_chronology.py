"""Regression tests for projected submission dates and active listing intervals."""
import unittest

from amendments.fixtures import pages, row
from cancellations import apply_cancellation
from cancellations.fixtures import order
from identity.model import encode
from linking import apply_deadline, parent_key
from linking.fixtures import invitation, request


class ChronologyTests(unittest.TestCase):
    def test_revoked_native_number_holds_a_revised_deadline(self):
        source = invitation("Depot-44", "AB", deadline="2026-05-10T12:00")
        amendment = request(source, "AB", native="3", issued_on="2026-05-04",
                            observed_at="2026-05-04T11:00:00Z", citation="Extension, page 1",
                            deadline=dict(before="2026-05-10T12:00", after="2026-05-30T12:00"))
        revised, = apply_deadline(amendment)
        self.assertNotEqual(revised["events"][1]["id"], "3")
        revoke = order(revised, "AB", "Corrigendum 3 hereby cancelled", native="6",
                       day="2026-05-16", seen="2026-05-16T13:07:00Z")
        panel = dict(candidates=[revised], orders=[revoke], as_of="2026-05-19T18:00",
                     known_at="2026-05-19T14:00:00Z")
        earlier = apply_cancellation(dict(panel, as_of="2026-05-15T23:59:59"))
        self.assertEqual(earlier["active_lots"], ["A", "B"])
        result = apply_cancellation(panel)
        self.assertTrue(result["review_required"])
        self.assertFalse(result["active_lots"])
        self.assertEqual(result["status"], "review")
        self.assertEqual(result["audit"][0]["target"], "3")
        self.assertEqual([w["lot"] for w in result["warnings"] if w["code"] == "deadline_rebuild_required"],
                         ["A", "B"])
        for state in result["lots"].values():
            self.assertFalse(state["bid_enabled"])
            self.assertIsNone(state["submission"])
            self.assertEqual([r["deadline"] for r in state["submission_history"]],
                             ["2026-05-10T12:00", "2026-05-30T12:00"])

    def test_hold_is_scoped_and_preserves_an_independent_cancellation(self):
        source = invitation("I-88", "ABC", deadline="2026-05-25T15:00")
        amendment = request(source, "AB", native="4", issued_on="2026-05-04",
                            observed_at="2026-05-04T11:00:00Z",
                            deadline=dict(before="2026-05-25T15:00", after="2026-05-30T12:00"))
        revised, = apply_deadline(amendment)
        revoke = order(revised, "AC", "Corrigendum 4 hereby cancelled", native="6")
        panel = dict(candidates=[revised], orders=[revoke], as_of="2026-05-19T18:00",
                     known_at="2026-05-19T14:00:00Z")
        result = apply_cancellation(panel)
        self.assertEqual(result["active_lots"], ["B", "C"])
        self.assertEqual(result["lots"]["B"]["submission"], "2026-05-30T12:00")
        self.assertEqual(result["lots"]["C"]["submission"], "2026-05-25T15:00")
        panel["orders"].append(order(revised, "A", "Cancel only Lot A", native="8",
                                    seen="2026-05-18T15:00:00Z"))
        self.assertEqual(apply_cancellation(panel)["lots"]["A"]["status"], "cancelled")

    def test_listing_conflict_tracks_the_interval_in_indian_civil_time(self):
        source = invitation("P-90", "AB")
        stop = order(source, "A", "Cancel only Lot A", native="Stop", day="2026-05-05",
                     seen="2026-05-05T14:07:00Z")
        restore = order(source, "A", "Revoke cancellation Stop", native="Back", day="2026-05-07",
                        effective="2026-05-07T10:15", seen="2026-05-07T05:07:00Z")

        def capture(at, lot="A"):
            entry = row("P-90", lot=lot, body=encode(dict(parent=parent_key(source), status="Active")))
            return pages("notices", [[entry]], at=at)[0]

        panel = dict(candidates=[source], orders=[restore, stop], as_of="2026-05-07T12:00",
                     known_at="2026-05-07T09:00:00Z",
                     listings=[capture("2026-05-01T14:00:00Z"), capture("2026-05-04T18:29:59Z"),
                               capture("2026-05-04T18:30:00Z"), capture("2026-05-07T04:44:59Z"),
                               capture("2026-05-07T04:45:00Z"), capture("2026-05-05T14:00:00Z", "B")])
        result = apply_cancellation(panel)
        self.assertEqual(result["active_lots"], ["A", "B"])
        self.assertEqual([r["conflict"] for r in result["listings"]], [False, False, True, True, False, False])
        earlier = apply_cancellation(dict(panel, as_of="2026-05-06T18:00"))
        self.assertEqual(earlier["lots"]["A"]["status"], "cancelled")
        self.assertEqual([r["conflict"] for r in earlier["listings"]], [False, False, True, False, False, False])

    def test_simultaneous_and_overlapping_orders(self):
        source = invitation("ABC-1", "AB")
        body = encode(dict(parent=parent_key(source), status="Active"))
        active = row("ABC-1", lot="B", body=body)
        orders = [order(source, "B", "Cancel only Lot B", native="S1", effective="2026-05-18T20:10"),
                  order(source, "AB", "Cancel entire NIT", native="S2", effective="2026-05-18T20:10",
                        seen="2026-05-18T14:09:00Z"),
                  order(source, "B", "Revoke cancellation S1", native="R1", effective="2026-05-18T20:11",
                        seen="2026-05-18T14:10:00Z")]
        listings = [pages("notices", [[active]], at=t)[0] for t in
                    ("2026-05-18T14:39:59Z", "2026-05-18T14:40:00Z", "2026-05-18T14:41:00Z")]
        result = apply_cancellation(dict(candidates=[source], orders=orders, as_of="2026-05-18T21:00",
                                         known_at="2026-05-18T16:00:00Z", listings=listings))
        self.assertEqual([r["conflict"] for r in result["listings"]], [False, True, True])
        self.assertEqual(result["lots"]["B"]["status"], "cancelled")
