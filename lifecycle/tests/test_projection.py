from copy import deepcopy
from itertools import permutations
import json
import unittest

from lifecycle import project, project_window
from lifecycle.fixtures import BOARD, MIRROR, delivery, fixture, panel


def civil():
    seen = "2026-09-15T09:00:00Z"
    original = delivery("draft", "published", "2026-07-24", "Park works issued",
                        deadline="2026-08-20T17:00", observed=seen)
    first = delivery("update", "extension", "2026-08-02", "Lot 07 submission extended",
                     scope="07", previous_deadline="2026-08-20T17:00", predecessor="draft",
                     deadline="2026-08-28T12:30", observed="2026-09-16T12:14:50Z",
                     processed="2026-09-16T12:20:00Z")
    second = delivery("late", "extension", "2026-08-25", "Lot 07 further extension",
                      scope="07", previous_deadline="2026-08-28T12:30", predecessor="update",
                      deadline="2026-09-05T10:30", observed="2026-09-15T10:00:00Z")
    return panel(second, first, original, clock="issuer_local", lots=["7", "07"],
                 as_of="2026-08-23T12:00", known_at="2026-09-17T10:00:00Z")


class ProjectionTests(unittest.TestCase):
    def test_reconstructed_deadline_keeps_two_clocks_and_lot_scope(self):
        batch = civil()
        original = deepcopy(batch)
        unseen = project(dict(batch, known_at="2026-08-23T12:00:00Z"))
        self.assertFalse(unseen["rounds"])
        self.assertEqual(unseen["warnings"], [{"code": "no_effective_evidence"}])
        early = project(dict(batch, known_at="2026-09-16T12:19:59Z"))["rounds"][0]
        self.assertEqual(early["lots"]["07"]["status"], "elapsed")
        report = project(batch)
        self.assertNotIn("Lot 07 further", json.dumps(report))
        self.assertEqual(len(report["observations"]), 2)
        revised = report["rounds"][0]
        self.assertEqual(early["tender_id"], revised["tender_id"])
        self.assertEqual(early["lots"]["7"], revised["lots"]["7"])
        lot = revised["lots"]["07"]
        self.assertEqual((lot["status"], lot["origin"], lot["deadline"], lot["reopened"]),
                         ("open", "inferred", "2026-08-28T12:30", True))
        self.assertEqual(lot["explanation"][0]["effective_at"], "2026-08-02")
        self.assertFalse(report["fetch_allowed"] or report["publication_allowed"])
        self.assertEqual(original, batch)
        later = project(dict(batch, as_of="2026-08-26T06:00"))
        self.assertEqual(later["rounds"][0]["lots"]["07"]["deadline"], "2026-09-05T10:30")
        self.assertEqual(later["rounds"][0]["lots"]["7"], revised["lots"]["7"])

    def test_issuer_local_cannot_be_silently_read_as_utc(self):
        with self.assertRaises(ValueError):
            project(dict(civil(), clock="utc", as_of="2026-08-23T12:00:00Z"))
        with self.assertRaises(ValueError):
            project(dict(civil(), as_of="2026-08-23T12:00Z"))

    def test_expiry_at_exact_boundary_does_not_create_an_action(self):
        p = fixture(1)
        p["as_of"] = "2026-05-06T12:00:00Z"
        result = project(p)
        self.assertEqual([e["kind"] for e in result["timeline"]], ["published"])
        lot = result["rounds"][0]["lots"]["N"]
        self.assertEqual((lot["status"], lot["origin"], lot["award"]), ("elapsed", "inferred", None))

    def test_previous_view_elapsed_before_reopening(self):
        p = fixture(18)
        earlier = project(dict(p, known_at="2026-05-08T08:59:59Z"))["rounds"][0]
        later = project(p)["rounds"][0]
        self.assertEqual(earlier["tender_id"], later["tender_id"])
        self.assertEqual(earlier["lots"]["N"]["status"], "elapsed")
        self.assertEqual(later["lots"]["N"]["status"], "open")
        self.assertTrue(later["lots"]["N"]["reopened"])
        self.assertEqual(later["lots"]["N"]["timeline"], ["notice", "late"])

    def test_order_same_instant_dependency_and_nonchronological_receipt(self):
        instant = "2026-04-04T09:00:00Z"
        root = delivery("Z", "clarification", instant, "First answer", observed="2026-04-09T09:00:00Z")
        next_row = delivery("A", "clarification", instant, "Revised answer", predecessor="Z")
        independent = delivery("C", "clarification", instant, "Additional answer")
        results = [project(panel(*p)) for p in permutations([root, next_row, independent])]
        self.assertTrue(all(r == results[0] for r in results))
        self.assertEqual([e["id"] for e in results[0]["timeline"]], ["C", "Z", "A"])

    def test_repeated_delivery_never_changes_first_seen(self):
        p = fixture(16)
        p["deliveries"].append(deepcopy(p["deliveries"][-1]))
        r = project(p)
        self.assertEqual(len(r["timeline"]), 2)
        self.assertEqual(len(r["timeline"][-1]["observation_ids"]), 3)
        self.assertEqual(r["timeline"][-1]["observed_at"], "2026-04-04T10:00:00Z")
        self.assertEqual(r, project(dict(p, deliveries=p["deliveries"][::-1])))

    def test_different_content_cannot_reuse_event_id(self):
        p = fixture(1)
        p["deliveries"].append(delivery("notice", "cancelled", "2026-04-02T09:00:00Z",
                                        "Cancelled", envelope="later"))
        with self.assertRaisesRegex(ValueError, "Conflicting event ID"):
            project(p)

    def test_unrelated_source_issuer_or_scope(self):
        for override in (dict(tenant="east"), dict(source_id="copy"), dict(selector="other"),
                         dict(buyer="roads")):
            with self.subTest(override=override), self.assertRaises(ValueError):
                project(dict(fixture(1), issuer=dict(BOARD, **override)))
        with self.assertRaisesRegex(ValueError, "Invalid lot scope"):
            project(dict(civil(), lots=["7"]))
        with self.assertRaisesRegex(ValueError, "Unsupported event or publisher"):
            project(panel(delivery("x", "withdrawn", "2026-04-01T01:00:00Z",
                                   "Withdraw", source=MIRROR), mirrors=[MIRROR.copy()]))

    def test_wrong_reference_and_wrong_prior_value(self):
        for changes in ({"reference": "NW-017B"}, {"previous_deadline": "2026-05-01T12:00:00Z"}):
            facts = dict(previous_deadline="2026-05-06T12:00:00Z", deadline="2026-05-20T12:00:00Z",
                         predecessor="notice")
            facts.update(changes)
            p = fixture(1)
            p["deliveries"].append(delivery("x", "extension", "2026-04-05T12:00:00Z",
                                            "More time", **facts))
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                project(p)

    def test_cyclic_or_dangling_link_is_rejected(self):
        a = delivery("a", "clarification", "2026-04-02T12:00:00Z", "Alternate", predecessor="b")
        b = delivery("b", "clarification", "2026-04-02T12:00:00Z", "Initial", predecessor="a")
        with self.assertRaisesRegex(ValueError, "Cyclic"):
            project(panel(a, b))
        with self.assertRaisesRegex(ValueError, "Missing applicable"):
            project(panel(a))

    def test_deadline_cannot_revive_explicit_withdrawal(self):
        p = fixture(18)
        p["deliveries"].append(delivery("pull", "withdrawn", "2026-05-07T09:00:00Z",
                                        "Withdraw west section", scope="west"))
        lots = project(dict(p, lots=["west", "east"]))["rounds"][0]["lots"]
        self.assertEqual(lots["west"]["status"], "conflict")
        self.assertFalse(lots["west"]["reopened"])
        self.assertTrue(lots["west"]["review_required"])
        self.assertTrue(lots["east"]["reopened"])

    def test_unconfirmed_award_even_as_a_source_label(self):
        p = panel(delivery("label", "status", "2026-04-06T09:00:00Z",
                           "Result: awarded", native_state=" Awarded  "))
        lot = project(p)["rounds"][0]["lots"]["N"]
        self.assertEqual((lot["status"], lot["award"]), ("unknown", None))
        self.assertIn("unverified_award", lot["warnings"])

    def test_signed_award_and_cancellation_are_held(self):
        p = fixture(8)
        p["deliveries"].append(fixture(5)["deliveries"][-1])
        lot = project(p)["rounds"][0]["lots"]["N"]
        self.assertEqual(lot["status"], "conflict")
        self.assertIsNone(lot["award"])
        self.assertEqual([e["id"] for e in lot["explanation"]], ["decision", "order"])

    def test_award_correction_must_target_current_signed_amount(self):
        p = fixture(8)
        p["deliveries"].append(delivery("fix", "award_correction", "2026-05-09T10:00:00Z",
                                        "Amount corrected", signed_award="Change notice",
                                        previous_amount="INR 42010", amount="INR 44,000",
                                        predecessor="decision"))
        with self.assertRaisesRegex(ValueError, "Incorrect award predecessor"):
            project(p)

    def test_portal_label_preserves_whitespace_and_raw_extras(self):
        p = panel(delivery("label", "status", "2026-04-06T09:00:00Z", "Native listing",
                           native_state=" Tender  under REVIEW ", column="क्षेत्र"))
        report = project(p)
        self.assertEqual(report["timeline"][0]["native_state"], " Tender  under REVIEW ")
        self.assertEqual(report["observations"][0]["fields"]["extra_column"]["raw"], "क्षेत्र")
        self.assertEqual(report["rounds"][0]["lots"]["N"]["status"], "under_review")

    def test_knowledge_gate_includes_profile_evidence(self):
        p = fixture(1)
        p["deliveries"][0]["profile"]["evidence"]["observed_at"] = "2026-07-03T01:00:00Z"
        self.assertEqual(project(p)["timeline"], [])

    def test_window_rejects_unbound_predecessor_digest_and_cross_source(self):
        e = dict(id="a", effective_at="2026-05-01", observed_at="2026-05-01T07:00:00Z",
                 processed_at="2026-05-01T07:01:00Z", deadline="2026-05-06T16:00",
                 evidence=dict(source_key="one", url="https://works.example/list", sha256="a"*64))
        b = dict(e, id="b", predecessor="a", previous_deadline=e["deadline"],
                 deadline="2026-05-10T16:00")
        args = dict(clock="issuer_local", as_of="2026-05-07T00:00", known_at="2026-05-01T07:01:00Z")
        self.assertTrue(project_window([b, e], **args)["reopened"])
        for invalid in ([b], [e, b, dict(b, id="c")], [e, dict(b, evidence={})],
                        [e, dict(b, evidence=dict(b["evidence"], source_key="two"))]):
            with self.assertRaises(ValueError):
                project_window(invalid, **args)
