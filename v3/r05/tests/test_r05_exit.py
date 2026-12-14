"""R05 exit (offline): two empty workspaces recover equivalent permitted data and behaviour."""
import tempfile
import unittest
from pathlib import Path

from v3.r05 import data as D
from v3.r05 import drill
from v3.r05 import fixtures as F
from v3.r05 import public as P
from v3.r05.common import digest
from v3.r05.failure import inventory

OBSERVED = {"N1|1": "2026-12-10T10:00:00Z", "N1|2": "2026-12-11T21:00:27Z", "N2|1": "2026-12-10T08:00:00Z",
            "N3|1": "2026-12-09T08:00:00Z"}
CUTOFFS = {"portal-a.invalid": "2026-12-11T21:00:27Z", "portal-b.invalid": "2026-12-10T08:00:00Z"}


def records():
    rows = F.sample_records()
    for r in rows:
        r["observed"] = OBSERVED["%s|%d" % (r["notice_id"], r["revision"])]
    return rows


def clock(values):
    it = iter(values)
    return lambda: next(it)


class TestExitR05(unittest.TestCase):
    """R05-exit Equivalent records and API triples from two isolated restores, with time and loss."""

    def restore(self, root, ticks, fail_after=None, rows=None):
        return drill.restore_workspace(root, F.lockfile(), F.cache(), F.EXAMPLE, P.config_reads(F.SOURCES),
                                       rows or records(), F.allowlist(), CUTOFFS, clock(ticks),
                                       fail_after=fail_after, build_provided=F.BUILD_PROVIDED)

    def run_original(self, tmp, second_fail=None):
        first = self.restore(Path(tmp) / "ws-a", [0.0, 9.5, 12.0, 12.625])
        before = inventory(Path(tmp) / "ws-a")
        second = self.restore(Path(tmp) / "ws-b", [100.0, 110.25, 113.0, 113.5], fail_after=second_fail)
        self.assertEqual(inventory(Path(tmp) / "ws-a"), before)
        return first, second, drill.compare_workspaces(first, second)

    def test_a_original(self):
        with tempfile.TemporaryDirectory() as tmp:
            first, second, result = self.run_original(tmp)
        self.assertTrue(result["equivalent"])
        self.assertEqual(result["api_requests"], 4)
        self.assertEqual([t["dependency_s"] for t in result["timings"]], [9.5, 10.25])
        self.assertEqual([t["service_s"] for t in result["timings"]], [3.125, 3.25])
        self.assertEqual(result["loss"], [{"missing": [], "sources_with_gap": []}] * 2)
        self.assertEqual((first["links_outside"], second["links_outside"]), ([], []))
        self.assertEqual(first["rows"], digest(D.row_hashes(F.sample_records())))

    def test_b_changed(self):
        with tempfile.TemporaryDirectory() as tmp:
            base_first, _, _ = self.run_original(tmp)
        with tempfile.TemporaryDirectory() as tmp:
            first, second, result = self.run_original(tmp, second_fail=2)
            self.assertTrue((Path(tmp) / "ws-b" / "quarantine" / "snapshot.staging").exists())
            self.assertFalse((Path(tmp) / "ws-b" / "current.sqlite").exists())
        self.assertEqual(second, {"complete": False, "error": "import_interrupted"})
        self.assertEqual(result, {"equivalent": False, "reason": "incomplete_restore", "excluded": ["second"]})
        self.assertEqual(digest(first), digest(base_first))
        # A complete second restore with one changed row (stale N1 r2) differs and shows a cutoff gap.
        stale = records()
        for r in stale:
            if (r["notice_id"], r["revision"]) == ("N1", 2):
                r.update(deadline="2026-06-10T15:00", observed="2026-12-11T09:00:00Z")
        with tempfile.TemporaryDirectory() as tmp:
            first = self.restore(Path(tmp) / "ws-a", [0.0, 9.5, 12.0, 12.625])
            changed = self.restore(Path(tmp) / "ws-b", [100.0, 110.25, 113.0, 113.5], rows=stale)
            (Path(tmp) / "ws-c").mkdir()
            (Path(tmp) / "ws-c" / ".leftover").write_text("synthetic")
            self.assertEqual(self.restore(Path(tmp) / "ws-c", [200.0, 201.0, 202.0, 203.0]),
                             {"complete": False, "error": "restore_root_not_empty"})
        self.assertEqual(digest(first), digest(base_first))
        result = drill.compare_workspaces(first, changed)
        self.assertEqual((result["equivalent"], result["reason"]), (False, "differs"))
        self.assertEqual(result["loss"][1], {"missing": [], "sources_with_gap": ["portal-a.invalid"]})
        self.assertEqual(result["loss"][0], {"missing": [], "sources_with_gap": []})
        # Identical data but a different API answer is still not equivalent.
        api = {k: [list(t) for t in v] for k, v in first["api"].items()}
        api["/api/v1/tenders/N3"][0][1] = "2026-07-02T17:00"
        self.assertEqual(drill.compare_workspaces(first, dict(first, api=api))["reason"], "differs")

    def test_a_replay(self):
        with tempfile.TemporaryDirectory() as tmp:
            first = self.run_original(tmp)
        self.test_b_changed()
        with tempfile.TemporaryDirectory() as tmp:
            again = self.run_original(tmp)
        self.assertEqual(digest(again), digest(first))
