"""B04 exit (offline): per route three windows across 24 h, one restart, source delay, misses and rollback."""
from v3.b04 import exit_check as X
from v3.b04 import fixtures as F
from v3.b04.tests.base import B04Case

DEXIT = "6b546f6f452465a776563a41661fa8298111fc9264eaa3883f1b9e4d3f76eb68"


def run_exit(folder):
    return X.exit_check(folder)


class TestExitB04(B04Case):
    """B04-exit Each route shows three complete windows over 24 h and a restart; misses and delay are reported."""

    def test_exit_offline(self):
        out = run_exit(self.folder())
        br, gem = out["routes"][F.BR], out["routes"][F.GEM]
        self.assertEqual((br["complete"], br["span_hours"], br["missed"], br["qualifies"]), (3, 24.0, [], True))
        self.assertEqual(br["restarts"], [{"during": "2026-06-14T18:00:00Z", "kind": "mid-window",
                                           "recovery": "claimed"}])
        self.assertEqual((gem["complete"], gem["span_hours"], gem["missed"], gem["qualifies"]),
                         (3, 36.0, ["2026-06-14T18:00:00Z"], True))
        self.assertEqual(gem["restarts"], [{"before": "2026-06-15T06:00:00Z", "kind": "between-windows"}])
        self.assertEqual(br["source_delay_minutes"], [8.667, 8.667, 8.667])
        self.assertEqual((br["public_events"], gem["public_events"]), (3, 3))
        self.assertEqual((br["search_visible"], out["search_timing"]), (None, "awaits R27 and R29"))
        self.assertEqual(out["rollback"]["held"], [{"job": f"J-{F.BR}-paused", "state": "held",
                                                    "reason": "source-disabled"}])
        self.assertEqual(out["rollback"]["checkpoint"], [{"source": F.BR, "page": 3, "cursor": "page-3"}])
        self.assertEqual(out["rollback"]["last_success"], "2026-06-15T06:02:00Z")
        self.assertTrue(out["offline_pass"])
        self.assert_replay("b04-exit", run_exit, DEXIT)

    def test_exit_detects_short_route(self):
        out = X.exit_check(self.folder(), gem_skip=("2026-06-14T18:00:00Z", "2026-06-15T06:00:00Z"))
        gem = out["routes"][F.GEM]
        self.assertEqual((gem["complete"], gem["qualifies"]), (2, False))
        self.assertEqual(gem["missed"], ["2026-06-14T18:00:00Z", "2026-06-15T06:00:00Z"])
        self.assertFalse(out["offline_pass"])
