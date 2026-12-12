from copy import deepcopy
import json
import unittest

from ops import triage
from ops.fixtures import fixture


class Triage(unittest.TestCase):
    def test_document_host_outage_survives_newer_listing_success(self):
        panel = fixture(9)
        result = triage(panel)
        channels = result["sources"][0]["channels"]
        self.assertEqual(channels["discovery"]["status"], "healthy")
        self.assertEqual(channels["document"]["status"], "degraded")
        incident, = result["incidents"]
        self.assertEqual(incident["owner"], "files-team")
        self.assertEqual(incident["sources"], ["hill"])
        self.assertEqual(incident["status"], "open")
        self.assertEqual(len(incident["observations"]), 2)
        panel["sources"][0]["channels"]["document"]["observations"].clear()
        unknown = triage(panel)["sources"][0]["channels"]["document"]
        self.assertEqual(unknown["action"]["task"], "supply_tracking_since")
        panel["sources"][0]["channels"]["document"]["tracking_since"] = "2026-05-02T11:00:00+05:30"
        gap, = triage(panel)["incidents"]
        self.assertEqual(gap["category"], "freshness")
        self.assertEqual(gap["owner"], "team")

    def test_stale_episode_survives_a_fresh_poll_until_explicit_recovery(self):
        panel = fixture(7)
        channel = panel["sources"][0]["channels"]["discovery"]
        case, = triage(panel)["incidents"]
        panel["issues"] = {case["id"]: dict(actions=dict(acknowledged="2026-05-02T11:52:00+05:30"))}
        panel["as_of"] = "2026-05-02T11:56:00+05:30"
        channel["observations"].append(dict(id="recovered", code="ok", at=panel["as_of"]))
        resumed, = triage(panel)["incidents"]
        self.assertEqual(case["id"], resumed["id"])
        self.assertEqual(case["timeline"][0], resumed["timeline"][0])
        self.assertEqual(resumed["status"], "open")
        panel["issues"][case["id"]]["actions"].update(check_schedule="2026-05-02T11:53:00+05:30",
                                                      replay_window="2026-05-02T11:54:00+05:30",
                                                      verify=panel["as_of"])
        restored, = triage(panel)["incidents"]
        self.assertEqual(restored["status"], "restored")

    def test_late_worker_report_preserves_acknowledged_monitor_and_one_route(self):
        panel = fixture(9)
        panel["as_of"] = "2026-05-02T09:24:00Z"
        channels = panel["sources"][0]["channels"]
        for channel in channels.values():
            channel["observations"][0]["at"] = "2026-05-02T09:13:00Z"
        document = channels["document"]
        polls = [dict(id="last", at="2026-05-02T09:13:00Z", code="ok")]
        document.update(ttl_minutes=10, observations=polls)
        gap, = triage(panel)["incidents"]
        panel["issues"] = {gap["id"]: dict(urgent=True, actions=dict(acknowledged=panel["as_of"]))}
        tracked, = triage(panel)["incidents"]
        polls.insert(0, dict(id="late", at="2026-05-02T09:18:00Z", code="timeout", issue="down",
                             worker="watch", record="boq", revision="A"))
        case, = triage(panel)["incidents"]
        self.assertEqual(case["id"], "down")
        self.assertEqual(case["owner"], "files-team")
        self.assertEqual(case["urgency"], "urgent")
        self.assertEqual(case["alerts"], [dict(source="hill", recipient="rota")])
        linked, = case["linked_monitors"]
        self.assertEqual(linked["id"], tracked["id"])
        self.assertEqual(linked["timeline"], tracked["timeline"])
        self.assertEqual(linked["timeline"][-1]["at"], panel["as_of"])
        self.assertNotIn("alerts", linked)
        self.assertNotIn("retries", linked)

        panel["as_of"] = "2026-05-02T09:27:00Z"
        polls.append(dict(id="success", at=panel["as_of"], code="ok"))
        panel["issues"]["down"] = dict(missing_files=[], actions=dict(
            repair_connection="2026-05-02T09:25:00Z", replay_window="2026-05-02T09:26:00Z",
            verify=panel["as_of"]))
        recovered, = triage(panel)["incidents"]
        self.assertEqual(recovered["status"], "restored")
        self.assertEqual(recovered["alerts"], [])
        self.assertEqual(recovered["linked_monitors"], [linked])

    def test_simultaneous_success_and_failure_cannot_confirm_recovery(self):
        panel = fixture(23)
        items = panel["sources"][0]["channels"]["document"]["observations"]
        items[-1]["at"] = items[-2]["at"]
        actions = panel["issues"]["outage"]["actions"]
        for key in actions:
            actions[key] = items[-1]["at"]
        result = triage(panel)
        self.assertEqual(result["sources"][0]["channels"]["document"]["status"], "degraded")
        case, = result["incidents"]
        self.assertEqual(case["status"], "conditional")
        self.assertIn("confirm_poll", case["pending"])

    def test_no_auto_close_or_cross_channel_confirmation(self):
        panel = fixture(23)
        row = panel["sources"][0]
        row["channels"]["document"]["observations"].pop()
        case, = triage(panel)["incidents"]
        self.assertEqual(case["status"], "conditional")
        self.assertEqual(case["pending"], ["confirm_poll"])
        self.assertEqual(triage(fixture(18))["incidents"][0]["status"], "open")

    def test_suppression_expiry_releases_one_alert_even_with_no_new_events(self):
        panel = fixture(12)
        self.assertEqual(triage(panel)["incidents"][0]["alerts"], [])
        panel["as_of"] = "2026-05-02T06:30:00Z"
        case, = triage(panel)["incidents"]
        self.assertEqual(case["alerts"], [dict(source="hill", recipient="rota")])

    def test_urgency_uses_indian_date(self):
        panel = fixture(13)
        for due, urgency in (("2026-05-02T18:29:59Z", "emergency"), ("2026-05-02T18:30:00Z", "normal")):
            panel["issues"]["outage"]["due_at"] = due
            self.assertEqual(triage(panel)["incidents"][0]["urgency"], urgency)

    def test_shared_incident_is_restricted_by_any_pending_source(self):
        panel = fixture(17)
        panel["issues"] = dict(outage=dict(retries=[dict(id="rq", responder="rota")]))
        self.assertEqual(triage(panel)["incidents"][0]["retries"], [dict(owner="edge-team", requests=["rq"])])
        panel["sources"][4].pop("retrieval")
        incident, = triage(panel)["incidents"]
        self.assertEqual(len(incident["sources"]), 5)
        self.assertTrue(incident["retrieval_blocked"])
        self.assertEqual(incident["retries"], [])

    def test_retrieval_never_overridden_by_responder(self):
        panel = fixture(16)
        panel["issues"]["outage"]["retries"][0]["override"] = True
        with self.assertRaises(ValueError):
            triage(panel)

    def test_expiry_removes_only_the_detail_reference(self):
        panel = fixture(20)
        report = triage(panel)
        self.assertNotIn("trace-3", json.dumps(report))
        evidence = report["incidents"][0]["evidence"]
        self.assertEqual(evidence["summary"], "host-down")
        panel["issues"]["outage"]["evidence"]["expires_at"] = panel["as_of"]
        self.assertIsNone(triage(panel)["incidents"][0]["evidence"]["reference"])
        panel["issues"]["outage"]["evidence"]["expires_at"] = "2026-05-02T11:56:00+05:30"
        self.assertIn("trace-3", json.dumps(triage(panel)))

    def test_previous_episode_outside_week_excluded(self):
        panel = json.loads(json.dumps(fixture(24)).replace("2026-04-28", "2026-04-24"))
        self.assertEqual(triage(panel)["incidents"][-1]["recurrence"], [])

    def test_absent_technical_owner_keeps_restoration_unresolved(self):
        panel = fixture(23)
        panel["sources"][0]["roles"].pop("maintainer")
        case, = triage(panel)["incidents"]
        self.assertIsNone(case["owner"])
        self.assertEqual(case["pending"], ["assign_owner"])
        self.assertEqual(case["status"], "conditional")

    def test_no_silent_loss_of_unlinked_or_conflicting_input(self):
        for n, path, value in (
            (17, ["hosts"], {}),
            (17, ["sources", 1, "channels", "document", "host"], "unknown"),
            (9, ["sources", 0, "channels", "document", "observations", 1, "code"], "mapping"),
            (14, ["sources", 0, "channels", "document", "observations", 2, "id"], "report-3"),
            (19, ["issues", "outage", "retries", 1, "id"], "r1"),
            (22, ["issues", "outage", "actions", "verify"], "2026-05-02T11:49:00+05:30"),
            (23, ["issues", "outage", "actions"], dict(verify="2026-05-02T11:55:00+05:30")),
            (7, ["issues"], dict(unknown={})),
            (8, ["sources"], []),
            (1, ["sources", 0, "channels"], {}),
        ):
            panel = fixture(n)
            node = panel
            for step in path[:-1]:
                node = node[step]
            node[path[-1]] = value
            with self.subTest(n=n, path=path), self.assertRaises(ValueError):
                triage(panel)

    def test_preserve_input_and_sort_unsorted_reports(self):
        panel = fixture(14)
        original = deepcopy(panel)
        report = triage(panel)
        self.assertEqual(panel, original)
        panel["sources"][0]["channels"]["document"]["observations"].reverse()
        self.assertEqual(report, triage(panel))
