from copy import deepcopy
import unittest

from retry import simulate
from retry.fixtures import at, expand, finish, fixture, job, start
from retry.response import retry_after
from validators.metadata import utc


class Outcomes(unittest.TestCase):
    def test_separate_timeout_states_and_incomplete_transfers(self):
        for n, name in enumerate(("connect_timeout", "read_timeout", "interrupted"), 1):
            with self.subTest(case=n):
                panel = expand(fixture(n))
                result = simulate(panel)
                row = result["events"][1]
                self.assertEqual(row["outcome"], name)
                self.assertTrue(row["transient"])
                self.assertFalse(row["complete"])
                self.assertFalse(row["published"])
                self.assertEqual(row["current"], "revision-1")
                self.assertEqual(row["bytes_received"], 0 if n == 1 else 15)

    def test_incomplete_success_and_unexpected_content_never_replace_last_good(self):
        for text, size, outcome in [("<html>ok</html>", 60, "interrupted"),
                                    ("incompatible", 12, "malformed"), ("", 0, "malformed")]:
            panel = fixture(1)
            panel["steps"][1]["reply"] = dict(status=200, body=text, size=size)
            row = simulate(panel)["events"][-1]
            self.assertEqual(row["outcome"], outcome)
            self.assertFalse(row["published"])
            self.assertEqual(row["current"], "revision-1")

    def test_independent_permission_and_removal_signals(self):
        for reply, state in [(dict(status=404), "review"), (dict(status=404, removed=True), "unavailable"),
                             (dict(status=401), "blocked"), (dict(status=403, expired=True), "blocked"),
                             (dict(status=403), "blocked"), (dict(status=410), "unavailable")]:
            panel = fixture(1)
            panel["steps"][1]["reply"] = reply
            panel["steps"].append(start(180))
            result = simulate(panel)
            self.assertEqual(result["jobs"]["J"]["state"], state)
            self.assertNotIn("reinspect", result["events"][1])
            self.assertFalse(result["events"][2]["admitted"])
        for entry in ("https://other.example/", "https://port.example/path?token=synthetic",
                      "http://port.example/", "https://port.example/../notice"):
            panel = fixture(10)
            panel["jobs"]["J"]["stable_entry"] = entry
            with self.assertRaises(ValueError):
                simulate(panel)

    def test_retry_after_uses_response_time_and_canonical_gmt_dates(self):
        self.assertEqual(retry_after("120", utc(at(5))), utc(at(125)))
        self.assertEqual(retry_after("Mon, 01 Jun 2026 10:05:00 GMT", utc(at(5))), utc(at(300)))
        for value in (-1, True, "-1", "1.5", " 10", "10s", "120,300", "",
                      "Tue, 01 Jun 2026 10:05:00 GMT", "Mon, 01 Jun 2026 10:05:00 +0100"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                retry_after(value, utc(at(5)))

    def test_past_header_does_not_void_source_cooling(self):
        panel = fixture(7)
        reply = panel["steps"][1]["reply"]
        reply["retry_after"] = "Mon, 01 Jun 2026 09:55:00 GMT"
        self.assertEqual(simulate(panel)["events"][1]["due"], at(30))
        reply["retry_after"] = "0"
        self.assertEqual(simulate(panel)["events"][1]["due"], at(30))

    def test_overlapping_maintenance_handles_an_inflight_failure(self):
        panel = fixture(8)
        panel["jobs"]["K"] = job()
        panel["maintenance"].append(dict(start=at(100), end=at(350), evidence="extension"))
        panel["steps"].extend([start(349, "K"), start(350, "K")])
        events = simulate(panel)["events"]
        self.assertEqual(events[1]["maintenance"][0]["evidence"], "hours-6")
        self.assertEqual([e.get("reason") for e in events[-3:]], ["maintenance", "maintenance", None])
        self.assertTrue(events[-1]["admitted"])

    def test_invalid_reply_combinations(self):
        for reply in [dict(status=True), dict(error="no_route"), dict(status=429, error="read_timeout"),
                      dict(error="connect_timeout", body="impossible"), dict(status=200, body="missing size"),
                      dict(status=404, removed=True, expired=True), dict(status=503, scope="unknown"),
                      dict(status=200, body="x", size=1, retry_after="5")]:
            panel = fixture(1)
            panel["steps"][1] = finish(1, reply)
            with self.assertRaises(ValueError):
                simulate(deepcopy(panel))
