import unittest

from ops.health import assess
from ops.validation import clock


def poll(n, code):
    row = dict(id=f"p{n}", at=f"2026-05-02T11:{n:02}:00+05:30", code=code)
    if code not in ("ok", "empty"):
        row.update(issue="i", record="r", worker="w", revision="A")
    return row


class Health(unittest.TestCase):
    def check_health(self, observations, **settings):
        data = dict(ttl_minutes=10, observations=observations)
        data.update(settings)
        return assess(data, clock("2026-05-02T06:30:00Z"))[0]

    def test_threshold_is_inclusive_and_complaints_are_not_polls(self):
        self.assertEqual(self.check_health([])["status"], "unknown")
        self.assertEqual(self.check_health([poll(50, "empty")])["status"], "idle")
        self.assertEqual(self.check_health([poll(49, "ok"), poll(59, "complaint")])["status"], "stale")
        self.assertEqual(self.check_health([poll(59, "timeout"), poll(50, "ok")])["status"], "degraded")

    def test_sort_by_event_clock_and_keep_intermittency_after_success(self):
        rows = [poll(50, "timeout"), poll(51, "ok"), poll(52, "timeout"), poll(53, "ok")]
        health = self.check_health(rows[::-1])
        self.assertTrue(health["intermittent"])
        self.assertEqual(health["last_success_at"], rows[-1]["at"])
        self.assertFalse(self.check_health(rows[2:])["intermittent"])

    def test_half_open_suppression_window(self):
        start = "2026-05-02T12:00:00+05:30"
        end = "2026-05-02T12:05:00+05:30"
        self.assertEqual(self.check_health([], maintenance=dict(start=start, end=end))["suppressed_until"], end)
        self.assertIsNone(self.check_health([], maintenance=dict(start="2026-05-02T11:30:00+05:30",
                                                                end=start))["suppressed_until"])

    def test_invalid_inputs_fail_closed(self):
        for data in (dict(ttl_minutes=True), dict(ttl_minutes=0), dict(observations={}),
                     dict(observations=[dict(poll(20, "ok"), at="2026-05-02T06:30:01Z")]),
                     dict(observations=[poll(0, "bad")]), dict(observations=[dict(poll(0, "ok"), issue="i")])):
            with self.subTest(data=data), self.assertRaises(ValueError):
                assess(dict({"ttl_minutes": 10, "observations": []}, **data), clock("2026-05-02T06:30:00Z"))
