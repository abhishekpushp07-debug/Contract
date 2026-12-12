"""Ordering and status decisions must agree on the issuer's effective clock."""
from itertools import product
import unittest

from lifecycle import project
from lifecycle.fixtures import delivery, panel


DAY = "2026-03-10"
MINUTE = DAY + "T09:35"
SECOND = MINUTE + ":00"
SEEN = "2026-03-15T13:00:00Z"


def local_event(key, kind, when, **details):
    return delivery(key, kind, when, key, observed=SEEN, **details)


def local_report(*events, as_of="2026-03-12T10:00", lots=None):
    return project(panel(*events, clock="issuer_local", as_of=as_of, lots=lots))


def label(key, when, value, **details):
    return local_event(key, "status", when, native_state=value, **details)


class EffectiveTimeTests(unittest.TestCase):
    def test_equivalent_civil_instants_keep_terminal_conflict_and_raw_times(self):
        notice = local_event("notice", "published", "2026-03-01", deadline="2026-03-09T13:15")
        for action, terminal, revision in product(("cancelled", "withdrawn"), (MINUTE, SECOND),
                                                  (MINUTE, SECOND)):
            with self.subTest(action=action, terminal=terminal, revision=revision):
                stop = local_event("stop", action, terminal)
                extension = local_event("delay", "extension", revision, predecessor="notice",
                                        previous_deadline="2026-03-09T13:15:00",
                                        deadline="2026-03-20T09:00")
                report = local_report(stop, extension, notice)
                self.assertEqual(report, local_report(notice, extension, stop))
                self.assertEqual([e["id"] for e in report["timeline"]], ["notice", "delay", "stop"])
                self.assertEqual([e["effective_at"] for e in report["timeline"]],
                                 ["2026-03-01", revision, terminal])
                self.assertEqual(report["timeline"][1]["previous_deadline"], "2026-03-09T13:15:00")
                lot = report["rounds"][0]["lots"]["N"]
                self.assertEqual((lot["status"], lot["origin"]), ("conflict", "held"))
                self.assertTrue(lot["review_required"])
                self.assertFalse(lot["reopened"])
                self.assertEqual([e["id"] for e in lot["explanation"]], ["stop", "delay"])

    def test_latest_label_per_lot_and_effective_cutoff(self):
        closed = label("z", "2026-03-08", "Closed")
        current = label("a", DAY, "Open", scope="02")
        earlier = local_report(current, closed, as_of="2026-03-09T22:45", lots=["01", "02"])
        self.assertEqual(earlier["rounds"][0]["lots"]["02"]["status"], "closed")
        result = local_report(current, closed, lots=["01", "02"])
        self.assertEqual([e["effective_at"] for e in result["timeline"]], ["2026-03-08", DAY])
        lots = result["rounds"][0]["lots"]
        self.assertEqual(lots["01"], earlier["rounds"][0]["lots"]["01"])
        self.assertEqual(lots["02"]["status"], "open")
        self.assertEqual(lots["02"]["origin"], "declared")
        self.assertEqual(lots["02"]["explanation"][0]["id"], "a")
        self.assertFalse(lots["02"]["review_required"])
        self.assertFalse(lots["02"]["discrepancies"])

    def test_opposed_labels_tied_then_resolved_a_second_later(self):
        closed = label("z", SECOND, "Closed")
        opened = label("a", MINUTE, "Open")
        later = label("b", MINUTE + ":01", "Open")
        tie = local_report(later, closed, opened, as_of=MINUTE)["rounds"][0]["lots"]["N"]
        self.assertTrue(tie["review_required"])
        self.assertEqual(tie["status"], "conflict")
        self.assertEqual([e["id"] for e in tie["explanation"]], ["a", "z"])
        resolved = local_report(later, closed, opened)["rounds"][0]["lots"]["N"]
        self.assertFalse(resolved["review_required"])
        self.assertEqual(resolved["status"], "open")

    def test_explicit_closing_action_keeps_discrepancy_at_same_instant(self):
        closed = local_event("desk", "closing", SECOND)
        for when in (MINUTE, SECOND, "2026-03-11"):
            with self.subTest(when=when):
                claim = label("live", when, "Open")
                lot = local_report(closed, claim)["rounds"][0]["lots"]["N"]
                self.assertEqual(lot["status"], "closed")
                self.assertTrue(lot["review_required"])
                discrepancy, = lot["discrepancies"]
                self.assertEqual(discrepancy["other"]["effective_at"], when)
                self.assertEqual(discrepancy["supporting"]["effective_at"], SECOND)

    def test_label_at_publication_instant_is_considered(self):
        published = local_event("issue", "published", SECOND, deadline="2026-03-16T10:00")
        for when in (MINUTE, SECOND):
            report = local_report(published, label("check", when, "Tender under review"))
            lot = report["rounds"][0]["lots"]["N"]
            self.assertEqual(lot["status"], "under_review")
            self.assertEqual(lot["explanation"][0]["effective_at"], when)

    def test_native_cancellation_cannot_be_replaced_by_open(self):
        report = local_report(label("stop", "2026-03-09", "Cancelled"),
                              label("off", DAY, "Closed"), label("live", "2026-03-11", "Open"))
        lot = report["rounds"][0]["lots"]["N"]
        self.assertEqual(lot["status"], "conflict")
        self.assertTrue(lot["review_required"])

    def test_label_order_uses_utc_effective_time_even_with_late_delivery(self):
        early = delivery("a", "status", "2026-03-01T09:00:00Z", "Initial",
                         observed=SEEN, native_state="Closed")
        late = delivery("b", "status", "2026-03-01T09:00:01Z", "Replacement",
                        observed="2026-03-03T15:00:00Z", native_state="Open")
        report = project(panel(early, late))
        lot = report["rounds"][0]["lots"]["N"]
        self.assertEqual(lot["status"], "open")
        self.assertEqual(lot["explanation"][0]["id"], "b")
