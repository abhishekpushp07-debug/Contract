from copy import deepcopy
import unittest

from retry import history, simulate
from retry.fixtures import at, expand, finish, fixture, job, ok, start


class Scheduling(unittest.TestCase):
    def test_exponential_retry_and_automatic_limit(self):
        panel = fixture(13)
        panel["policy"].update(base_seconds=5, minimum_seconds=1)
        rows = simulate(panel)["events"]
        self.assertEqual([r["due"] for r in rows if "due" in r], [at(5), at(40)])
        self.assertEqual(rows[-2]["review"]["reason"], "attempt_cap")
        self.assertFalse(rows[-1]["admitted"])

    def test_elapsed_budget_excludes_exact_boundary_and_late_dispatch(self):
        panel = fixture(1)
        panel["policy"].update(elapsed_seconds=30)
        self.assertEqual(simulate(panel)["events"][1]["review"]["reason"], "elapsed")
        panel["policy"]["elapsed_seconds"] = 31
        panel["steps"].append(start(31))
        self.assertEqual(simulate(panel)["events"][-1]["review"]["reason"], "elapsed")
        panel["steps"][-1] = start(30)
        self.assertTrue(simulate(panel)["events"][-1]["admitted"])

    def test_jitter_is_seeded_per_job_after_source_floor(self):
        panel = fixture(15)
        original = deepcopy(panel)
        first = simulate(panel)
        self.assertEqual(simulate(panel), first)
        self.assertEqual(panel, original)
        due = [e["due"] for e in first["events"] if e["op"] == "finish"]
        self.assertEqual(len(due), 10)
        self.assertGreater(len(set(due)), 1)
        self.assertTrue(all(at(30) <= date <= at(60) for date in due))
        self.assertNotEqual(first, simulate(dict(panel, seed="night")))

    def test_retry_owner_deduplicates_notifications(self):
        panel = fixture(22)
        handlers = panel["steps"][1]["handlers"]
        handlers.extend(["parent", "other"])
        self.assertEqual(len(simulate(panel)["events"][1]["followups"]), 1)
        handlers[:] = ["child"]
        with self.assertRaises(ValueError):
            simulate(panel)

    def test_host_pause_never_shortened_by_inflight_reports(self):
        panel = fixture(1)
        panel["jobs"].update(K=job("west"), L=job())
        panel["steps"] = [start(0), start(0, "K"), finish(1, dict(status=429, retry_after="240")),
                          finish(2, dict(status=503, retry_after="5"), key="K"), start(240, "L"),
                          start(241, "L")]
        events = simulate(panel)["events"]
        self.assertFalse(events[-2]["admitted"])
        self.assertTrue(events[-1]["admitted"])

    def test_restart_preserves_shared_limits_and_inflight_probe(self):
        panel = fixture(18)
        panel["steps"].insert(5, dict(op="restart", at=at(60)))
        events = simulate(panel)["events"]
        self.assertTrue(events[4]["admitted"])
        self.assertEqual([e["reason"] for e in events[6:]], ["probe_running"] * 9)
        panel = fixture(1)
        panel["policy"]["per_minute"] = 1
        panel["jobs"]["K"] = job("west")
        panel["steps"] += [dict(op="restart", at=at(10)), start(59, "K"), start(60, "K")]
        events = simulate(panel)["events"]
        self.assertEqual(events[-2]["reason"], "rate")
        self.assertTrue(events[-1]["admitted"])

    def test_invalid_probe_reopens_and_tenant_probe_does_not_block_other_tenants(self):
        panel = fixture(17)
        panel["jobs"]["N"] = job("west")
        panel["steps"].extend([start(60, "M"), start(60, "N"),
                               finish(61, dict(status=200, size=3, body="bad"), key="M"),
                               start(62, "J")])
        events = simulate(panel)["events"]
        self.assertEqual(events[6]["probes"], [events[6]["source_key"]])
        self.assertTrue(events[7]["admitted"])
        self.assertEqual(events[8]["circuits"][events[6]["source_key"]], "opened")
        self.assertEqual(events[9]["reason"], "circuit")

    def test_an_old_completion_cannot_close_or_override_a_new_pause(self):
        panel = fixture(1)
        panel["policy"]["threshold"] = 1
        panel["jobs"].update(K=job(), L=job(), M=job())
        panel["steps"] = [start(0), start(0, "K"), start(0, "L"), finish(0, dict(status=503)),
                          finish(1, ok(), key="K"), start(2, "M"), start(60),
                          finish(61, dict(status=429, retry_after="600"), key="L"),
                          finish(62, ok(), 2), start(63, "M")]
        result = simulate(expand(panel))
        self.assertEqual(result["events"][5]["reason"], "circuit")
        self.assertEqual(result["events"][-1]["reason"], "circuit")
        self.assertEqual(result["circuits"]["host"]["until"], at(661))

    def test_outage_recovery_and_rolling_host_limits(self):
        result = simulate(expand(fixture(24)))
        actual = [r["at"] for r in result["admitted"]]
        self.assertEqual(actual, list(map(at, [0, 600, 720, 720, 780, 780])))
        self.assertEqual(result["metrics"]["requests"], 6)
        self.assertTrue(all(e["current"] == "revision-1" for e in result["events"][:9]))
        self.assertTrue(all(j["state"] == "complete" for j in result["jobs"].values()))

    def test_prior_consumption_expires_at_exactly_one_minute(self):
        panel = dict(fixture(1), previous_starts=[at(-30)])
        panel["policy"]["per_minute"] = 1
        panel["steps"] = [start(29), start(30)]
        self.assertEqual([e["admitted"] for e in simulate(panel)["events"]], [False, True])
        panel["previous_starts"].append(at(-20))
        with self.assertRaises(ValueError):
            simulate(panel)

    def test_operator_cannot_skip_a_hold_or_detach_a_predecessor(self):
        panel = expand(fixture(26))
        panel["steps"].insert(-2, start(119))
        result = simulate(panel)
        self.assertFalse(result["events"][-3]["admitted"])
        self.assertTrue(result["events"][-2]["admitted"])
        seen = history(result["jobs"]["J"])
        self.assertEqual([a["previous"] for a in seen], [None, 1, 2, 3])
        self.assertEqual(seen[-1]["author"], "operator-2")
        seen[-1]["previous"] = 1
        with self.assertRaises(ValueError):
            history(dict(history=seen))
        panel["steps"][-4]["previous"] = 2
        with self.assertRaises(ValueError):
            simulate(panel)

    def test_history_rejects_stripped_approval_or_predecessor(self):
        panel = expand(fixture(26))
        original = simulate(panel)["jobs"]["J"]
        for field in ("approval", "author", "previous"):
            damaged = deepcopy(original)
            del damaged["history"][-1][field]
            with self.subTest(field=field), self.assertRaises(ValueError):
                history(damaged)
        original["history"][1]["previous"] = True
        with self.assertRaises(ValueError):
            history(original)

    def test_duplicate_completion_and_clock_regression(self):
        panel = fixture(1)
        panel["steps"].append(deepcopy(panel["steps"][1]))
        with self.assertRaises(ValueError):
            simulate(panel)
        panel["steps"][-1] = start(-1)
        with self.assertRaises(ValueError):
            simulate(panel)
