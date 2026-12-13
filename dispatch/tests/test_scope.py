"""Publication scope must agree across subscriptions without widening a watch."""
from copy import deepcopy
import unittest

from watches import replay as match
from dispatch import deliver, from_watch
from dispatch.fixtures import clock, fixture, identity, receipt, run


class WatchSelection(unittest.TestCase):
    def setUp(self):
        self.route = dict(channel="email", consent_at=clock("05:00"), offset=0)
        self.opening = dict(watch="opening", label="Opening", tenant="east", subscriber="R7",
                            sources=["town"], since=clock("06:00"), revision=1, version=1,
                            filters=dict(tender="Park"), kinds=["opening"], paused=False, route=self.route)
        self.closing = dict(self.opening, watch="closing", label="Closing", kinds=["submission"])
        before = dict(title="Park paths", sites=[], categories=[], estimate=None,
                      opening=clock("18:00"), submission=clock("16:00"))
        after = dict(before, opening=clock("19:00"), submission=clock("15:30"))
        event = dict(tenant="east", source="town", evidence="A2", tender="Park", lot="B",
                     at=clock("08:00"), access="public", origin="publication", before=before, after=after)
        self.panel = dict(rules=[self.opening], events=[event], as_of=clock("09:00"))
        self.options = dict(source="town", issuer="Town Office", host="town.example", path="/orders/A2",
                            version=2, expires_at=clock("15:00"))
        self.alert, = match(self.panel)["alerts"]

    def handoff(self, *rules, **changes):
        panel = dict(self.panel, rules=list(rules), **changes)
        return from_watch(panel, self.alert["id"], **self.options)

    def test_incidental_submission_does_not_authorize_delivery(self):
        self.assertEqual(self.alert["matches"][0]["selected"], ["opening"])
        self.assertIn("submission", self.alert["kinds"])
        for kinds in [["opening"], ["revision"], ["opening", "revision"]]:
            with self.subTest(kinds=kinds), self.assertRaisesRegex(ValueError, "selected submission"):
                self.handoff(dict(self.opening, kinds=kinds))

    def test_unmatched_or_inactive_closing_rule_cannot_authorize_opening_match(self):
        rules = [
            [dict(self.closing, filters=dict(tender="Elsewhere"))],
            [dict(self.closing, since=clock("08:01"))],
            [dict(self.closing, paused=True)],
            [self.closing, dict(self.closing, revision=2, since=clock("08:05"), paused=True)],
            [self.closing, dict(self.closing, revision=2, since=clock("08:05"), kinds=["opening"])],
            [dict(self.closing, kinds=["opening"]), dict(self.closing, revision=2, since=clock("08:05"))],
        ]
        for i, group in enumerate(rules):
            with self.subTest(group=i), self.assertRaisesRegex(ValueError, "selected submission"):
                self.handoff(self.opening, *group)
        with self.assertRaisesRegex(ValueError, "selected submission"):
            self.handoff(self.opening, self.closing, delete="closing")

    def test_mixed_matches_preserve_one_authorized_deadline(self):
        first = self.handoff(self.opening, self.closing)
        self.assertEqual(first, self.handoff(self.closing, self.opening))
        self.assertEqual(first, self.handoff(dict(self.closing, kinds=["submission", "opening"])))
        first["jobs"][0]["runs"] = [run("09:00")]
        row, = deliver(first)["messages"]
        self.assertEqual(row["key"], self.alert["id"])
        self.assertEqual(row["deadline"], clock("15:30"))
        self.assertNotIn("19:00", row["attempts"][0]["message"]["body"])

    def test_conflicting_routes_fail_before_selection(self):
        for route in [dict(self.route, channel="sms"), dict(self.route, digest="18:00"),
                      dict(self.route, invalid_at=clock("08:30"))]:
            with self.subTest(route=route), self.assertRaisesRegex(ValueError, "route policies"):
                self.handoff(self.opening, dict(self.closing, route=route))


class SharedDeadline(unittest.TestCase):
    def two_recipients(self):
        panel = fixture(18)
        panel["subscriptions"].append(dict(panel["subscriptions"][0], subscriber="R2"))
        initial, correction = deepcopy(panel["jobs"])
        initial.update(subscriber="R2", runs=[run("10:02", provider="First2")])
        correction.update(subscriber="R2", original=identity(panel, initial), runs=[run("10:12", provider="Next2")])
        panel["jobs"].extend([initial, correction])
        panel["receipts"].append(receipt(panel, initial, "First2"))
        return panel

    def test_disputed_previous_or_new_deadline_rejected_before_recording(self):
        for index in (2, 3):
            for field in ("previous", "deadline"):
                panel = self.two_recipients()
                panel["jobs"][index][field] = "2026-03-06T08:00:00Z"
                for reverse in (False, True):
                    if reverse:
                        panel["jobs"].reverse()
                    with self.subTest(index=index, field=field, reverse=reverse), self.assertRaisesRegex(
                            ValueError, "Conflicting .*deadlines"):
                        deliver(panel)

    def test_consistent_history_preserves_personal_correction_references(self):
        panel = self.two_recipients()
        rows = deliver(panel)["messages"]
        self.assertEqual(len(rows), 4)
        for subscriber, provider in [("R1", "X"), ("R2", "First2")]:
            first, last = [row for row in rows if row["subscriber"] == subscriber]
            self.assertEqual(first["status"], "delivered")
            self.assertEqual(last["original"], first["key"])
            self.assertIn(f"receipt {provider}", last["attempts"][0]["message"]["body"])

    def test_reminder_can_reuse_confirmed_current_version(self):
        panel = self.two_recipients()
        reminder = dict(panel["jobs"][-1], at=clock("10:13"), kind="reminder", runs=[run("10:14", provider="M")])
        del reminder["previous"], reminder["original"]
        panel["jobs"].insert(0, reminder)
        self.assertEqual(deliver(panel)["messages"][-1]["status"], "accepted")
        reminder["deadline"] = "2026-03-06T11:30:00Z"
        with self.assertRaisesRegex(ValueError, "Conflicting deadlines"):
            deliver(panel)
