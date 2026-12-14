"""R40 exit (offline stand-in): replays, unknowns and rollback pass offline; real audit days stay field-pending."""
import tempfile
import unittest

from v3.r40.core import PrivateRecord, digest, no_send
from v3.r40.exit_check import run

T = "bsbccl-nit04-2026"


def trace(records):
    with tempfile.TemporaryDirectory() as work, no_send() as calls:
        out = run(work)
        out["outbound"] = dict(calls)
    rec = PrivateRecord(records)
    wrote = (rec.write("r40-exit-diff", out),
             rec.write("r40-exit-review", {"check": "R40-exit", "result": out["digest"], "reviewer": "pending"}))
    return out, wrote


class TestExitR40(unittest.TestCase):
    """R40-exit Seven real days after the 14-day audit are required; offline replays, unknowns and rollback hold."""

    def test_exit(self):
        with tempfile.TemporaryDirectory() as records:
            out, wrote = trace(records)
            self.assertEqual(out["audit_gate"], "audit_incomplete")
            self.assertEqual(out["operating_period"], {"qualified": False, "not_counted": [
                "2026-12-07", "2026-12-08", "2026-12-09", "2026-12-10", "2026-12-11", "2026-12-12", "2026-12-13"]})
            self.assertEqual(out["replays"], [2, 0, 0])
            self.assertEqual(out["updates"], [["Q-BIH", "rev-2"], ["Q-SAH", "rev-2"], ["Q-BIH", "rev-3"],
                                              ["Q-SAH", "rev-3"]])
            self.assertEqual(out["unknowns"], {"lag": {"count": 1, "unknown": 1, "median_minutes": 10.0,
                                                       "max_minutes": 10.0}, "search_delay_seconds": 360})
            rb = out["rollback"]
            self.assertEqual((rb["held"], rb["created_while_paused"], rb["newer_edition"]),
                             (2, 0, "unverified_snapshot"))
            self.assertEqual((rb["restore"], rb["pointer"], rb["website"], rb["api"]),
                             ("restored", "E-verified", {f"{T}/02": [f"{T}/02@r2", "2026-06-15T15:00"]},
                              {f"{T}/02": [f"{T}/02@r2", "2026-06-15T15:00"]}))
            self.assertEqual(rb["rebuild"], ["matches_reference", ["SYN-CANAL-2026/B"]])
            self.assertEqual((rb["queue"]["cursor"], [r[0] for r in rb["queue"]["results"]]),
                             (4, ["obs-1", "obs-2", "obs-3", "obs-4"]))
            self.assertEqual((rb["flushed"], rb["after_resume_created"], rb["duplicates"]), ([True, True], 0, []))
            self.assertEqual(out["carried_open"], ["F-roads", "F-up", "F-water"])
            report = out["report"]
            self.assertEqual((report["verified"], report["sent"], report["deployment_authorised"]), ([], False, False))
            self.assertEqual([p["reason"] for p in report["pending_live"]],
                             ["missing_live_citation", "pending_live_example"])
            self.assertEqual((out["status"], out["outbound"]), ("field_pending", {}))
            self.assertEqual(wrote, (True, True))
            again, rewrote = trace(records)  # untouched replay: same digest, no duplicate record
            self.assertEqual(again["digest"], out["digest"])
            self.assertEqual(digest(again), digest(out))
            self.assertEqual(rewrote, (False, False))


if __name__ == "__main__":
    unittest.main()
