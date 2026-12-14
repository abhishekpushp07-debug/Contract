"""R05 group 5 (recovery measurement): A, B and A-prime runs on injected clocks and synthetic runs."""
import unittest

from v3.r05 import data as D
from v3.r05 import fixtures as F
from v3.r05 import measure as M
from v3.r05.common import Rejected, digest


class TestR05_21(unittest.TestCase):
    """R05.21 Dependency installation and working-service recovery are timed separately."""

    def run_original(self, marks=None):
        return M.recovery_times(dict(marks or F.MARKS))

    def test_a_original(self):
        self.assertEqual(self.run_original(), {"dependency_s": 10.5, "service_s": 21.25,
                                               "startup_to_lookup_s": 0.75, "total_s": 31.75})

    def test_b_changed(self):
        base = self.run_original()
        delayed = dict(F.MARKS, first_lookup_ok=F.MARKS["first_lookup_ok"] + 5.0)
        result = self.run_original(delayed)
        self.assertEqual(result["service_s"], 26.25)
        self.assertEqual(result["startup_to_lookup_s"], 5.75)
        self.assertEqual(result["dependency_s"], base["dependency_s"])
        with self.assertRaises(Rejected) as backwards:
            M.recovery_times(dict(F.MARKS, service_start=105.0))
        self.assertEqual(backwards.exception.reason, "non_monotonic")

    def test_a_replay(self):
        first = self.run_original()
        self.test_b_changed()
        self.assertEqual(digest(self.run_original()), digest(first))


class TestR05_22(unittest.TestCase):
    """R05.22 The latest recovered observation per source reveals any gap to its cutoff."""

    def run_original(self, observations=None):
        return M.observation_gaps(observations or F.observations(), F.CUTOFFS)

    def test_a_original(self):
        result = self.run_original()
        # +05:30 02:30 is 21:00:00Z, earlier than 21:00:27Z despite the later calendar date.
        self.assertEqual(result["portal-a.invalid"]["latest"], "2026-12-11T21:00:27.000000Z")
        self.assertEqual([g["gap_s"] for g in result.values()], [0.0, 0.0])
        self.assertFalse(any(g["lost"] for g in result.values()))

    def test_b_changed(self):
        base = self.run_original()
        dropped = [o for o in F.observations() if o["observed"] != "2026-12-11T21:00:27+00:00"]
        result = self.run_original(dropped)
        self.assertEqual(result["portal-a.invalid"], {"latest": "2026-12-11T21:00:00.000000Z", "gap_s": 27.0,
                                                      "lost": True})
        self.assertEqual(result["portal-b.invalid"], base["portal-b.invalid"])

    def test_a_replay(self):
        first = self.run_original()
        self.test_b_changed()
        self.assertEqual(digest(self.run_original()), digest(first))


class TestR05_23(unittest.TestCase):
    """R05.23 Both restores return the same ordered ID, deadline and status triples."""

    def run_original(self, second=None):
        return M.compare_runs(F.api_run(), second or F.api_run())

    def test_a_original(self):
        self.assertEqual(self.run_original(), {"ok": True, "requests": 3, "mismatches": []})

    def test_b_changed(self):
        stale = F.api_run()
        for triples in stale.values():
            for t in triples:
                if t[0] == "syn-civil38/works":
                    t[1] = "2026-06-24T17:00"
        result = self.run_original(stale)
        self.assertFalse(result["ok"])
        self.assertEqual(sorted((m["request"], m["id"]) for m in result["mismatches"]),
                         [("/api/v1/tenders", "syn-civil38/works"),
                          ("/api/v1/tenders/syn-civil38", "syn-civil38/works")])
        self.assertNotIn("/api/v1/tenders/syn-nit04", [m["request"] for m in result["mismatches"]])
        self.assertEqual(result["mismatches"][0]["first"][1], "2026-07-01T17:00")

    def test_a_replay(self):
        first = self.run_original()
        self.test_b_changed()
        self.assertEqual(digest(self.run_original()), digest(first))


class TestR05_24(unittest.TestCase):
    """R05.24 Every manual intervention names its component and reason; secrets are redacted."""

    def run_original(self):
        log = M.ManualLog()
        log.record("S1", "dependencies", "lockfile restore into empty cache", "ok",
                   ["npm", "ci", "--cache", "cache-dir"])
        log.record("S2", "site", "port held by an earlier test server", "restarted",
                   ["next", "start", "--token", "synthetic-value", "API_KEY=synthetic-value"])
        return log

    def test_a_original(self):
        log = self.run_original()
        result = log.validate()
        self.assertEqual((result["ok"], result["entries"]), (True, 2))
        self.assertEqual(log.entries[1]["argv"], ["next", "start", "--token", "[redacted]", "API_KEY=[redacted]"])

    def test_b_changed(self):
        base = self.run_original().validate()
        log = self.run_original()
        log.record("S3", "site", "", "restarted", ["next", "start"])
        result = log.validate()
        self.assertEqual(result["problems"], [{"step": "S3", "reason": "missing_reason"}])
        log.record("S4", "", "operator request", "restarted", ["next", "start"])
        self.assertEqual(log.validate()["problems"][-1], {"step": "S4", "reason": "missing_component"})
        self.assertEqual(digest(log.entries[:2]), base["digest"])
        with self.assertRaises(Rejected) as dup:
            log.record("S1", "site", "again", "ok", [])
        self.assertEqual(dup.exception.reason, "duplicate_step")

    def test_a_replay(self):
        first = self.run_original().validate()
        self.test_b_changed()
        self.assertEqual(self.run_original().validate(), first)


class TestR05_25(unittest.TestCase):
    """R05.25 A second operator recovers the same records from the written runbook alone."""

    def run_original(self, operator=F.OPERATOR_ONE, runbook=F.RUNBOOK):
        return M.execute_runbook(runbook, operator, F.runbook_commands(), ["sample.json"])

    def test_a_original(self):
        result = self.run_original()
        self.assertEqual(result["records"], 4)
        self.assertEqual(result["records_digest"], digest(sorted(digest(r) for r in F.sample_records())))

    def test_b_changed(self):
        base = self.run_original()
        second = self.run_original(operator=F.OPERATOR_TWO)
        self.assertEqual(second["records_digest"], base["records_digest"])
        self.assertEqual(second["steps"], ["verify-manifest", "import-sample", "rebuild-index"])
        # A draft that leaned on the first operator's alias is refused for both operators.
        for operator, implicit in ((F.OPERATOR_TWO, False), (F.OPERATOR_ONE, True)):
            with self.assertRaises(Rejected) as refused:
                self.run_original(operator=operator, runbook=F.ALIAS_RUNBOOK)
            self.assertEqual(refused.exception.reason, "undocumented_command")
            self.assertEqual(refused.exception.detail, {"step": 2, "command": "rs", "implicit_alias": implicit})

    def test_a_replay(self):
        first = self.run_original()
        self.test_b_changed()
        self.assertEqual(digest(self.run_original()), digest(first))


class TestGroupR05_5(unittest.TestCase):
    """R05-5 A successful boot with missing history fails the integrity check."""

    def scenario(self, drop_history=False):
        recovered = F.sample_records()
        observations = F.observations()
        if drop_history:
            recovered = [r for r in recovered if not (r["notice_id"] == "N1" and r["revision"] == 1)]
            observations = [o for o in observations if o["observed"] != "2026-12-11T21:00:27+00:00"]
        times = M.recovery_times(F.MARKS)
        boot_ok = times["service_s"] > 0 and M.compare_runs(F.api_run(), F.api_run())["ok"]
        gaps = M.observation_gaps(observations, F.CUTOFFS)
        return M.integrity_after_boot(boot_ok, gaps, F.allowlist(), [D.record_key(r) for r in recovered])

    def test_group_scenario(self):
        good = self.scenario()
        self.assertEqual(good, {"ok": True, "boot_ok": True, "lost_sources": [], "missing_history": []})
        bad = self.scenario(drop_history=True)
        self.assertTrue(bad["boot_ok"])
        self.assertFalse(bad["ok"])
        self.assertEqual(bad["missing_history"], ["portal-a.invalid|N1|1"])
        self.assertEqual(bad["lost_sources"], ["portal-a.invalid"])
        # Each history signal fails integrity on its own.
        gaps = M.observation_gaps(F.observations(), F.CUTOFFS)
        older_lost = [k for k in F.allowlist() if k != "portal-a.invalid|N1|1"]
        self.assertEqual(M.integrity_after_boot(True, gaps, F.allowlist(), older_lost),
                         {"ok": False, "boot_ok": True, "lost_sources": [],
                          "missing_history": ["portal-a.invalid|N1|1"]})
        newest_lost = [o for o in F.observations() if o["observed"] != "2026-12-11T21:00:27+00:00"]
        self.assertEqual(M.integrity_after_boot(True, M.observation_gaps(newest_lost, F.CUTOFFS),
                                                F.allowlist(), F.allowlist()),
                         {"ok": False, "boot_ok": True, "lost_sources": ["portal-a.invalid"],
                          "missing_history": []})
        self.assertEqual(digest(self.scenario()), digest(good))
