"""R30 exit (offline): exact-reference and district controls with zero critical errors; latency disclosed."""
import json
import os
import unittest
from unittest import mock

from v3.r30 import archive as A
from v3.r30 import exit_check as E
from v3.r30 import fixtures as F


class TestExitR30(unittest.TestCase):
    """R30-exit Exact-reference and district controls pass with zero critical errors; misses are disclosed."""

    def test_exit(self):
        first = E.exit_run(F.latency_trials(slow_render=True))
        self.assertEqual(first["edition"], A.sample()[1])
        self.assertEqual(first["basis"], "public-sample-stand-in-not-v3-verified")
        self.assertEqual((first["exact_reference"]["checked"], first["exact_reference"]["critical_errors"]), (18, []))
        self.assertEqual((first["district"]["lots"], first["district"]["decisions"]), (14, 112))
        self.assertEqual(first["district"]["critical_errors"], [])
        self.assertEqual(first["district"]["delhi_house"], {"expected": "IN-DL-NEW-DELHI", "in_darbhanga": "excluded"})
        self.assertEqual(first["latency"], {"n": 10, "median": 465.0, "p95": 2900.0, "max": 2900.0})
        self.assertEqual(first["missed_targets"], ["L7"])  # the slow render is disclosed, not averaged away
        self.assertEqual(first["preview_reasons"], ["field_sample_pending", "latency_target_missed"])
        fast = E.exit_run(F.latency_trials())
        self.assertEqual((fast["missed_targets"], fast["preview"]), ([], "limited"))
        # The oracle is the printed label, not the control's resolver: a building register that wrongly
        # places Darbhanga House in Bihar makes the Delhi lot local in Darbhanga, which is a critical error.
        wrong = [dict(F.BUILDINGS[0], district_id="IN-BR-DARBHANGA", state_id="IN-BR")]
        with mock.patch.object(F, "BUILDINGS", wrong):
            broken = E.exit_run(F.latency_trials(slow_render=True))
        self.assertIn({"district": "IN-BR-DARBHANGA", "lot": "SYN-DELHI-HOUSE/01", "decision": "local"},
                      broken["district"]["critical_errors"])
        self.assertEqual(broken["district"]["delhi_house"]["in_darbhanga"], "local")
        self.assertIn("critical_errors", broken["preview_reasons"])
        again = E.exit_run(F.latency_trials(slow_render=True))
        self.assertEqual(again["digest"], first["digest"])
        self.assertEqual(again["district"]["critical_errors"], [])

    @unittest.skipUnless(os.environ.get("RUN_BROWSER") == "1", "browser observation is opt-in (RUN_BROWSER=1)")
    def test_site(self):
        from v3.r30.site import evaluate, observe
        seen = observe()
        judged = evaluate(seen)
        api = seen["api"]
        # Relevance and district controls on the served API (archive edition, port 3130).
        self.assertEqual([r[0] for r in api["NIT-04/2026-27"]], ["bsbccl-nit04-2026"])
        self.assertEqual({r[1] for r in api["BSBCCL"]}, {"Bihar State Building Construction Corporation Ltd."})
        self.assertEqual(api["4489"][0][0], "ttdc-vehicle-4489")
        self.assertEqual(api["districts"]["darbhanga"], [["bsbccl-nit04-2026",
                                                         "Bihar State Building Construction Corporation Ltd.", "01"]])
        self.assertEqual(api["districts"]["saharsa"][0][2], "02")
        self.assertEqual((api["deadline"]["api"], api["deadline"]["card"]), ("2026-06-22T15:00", "22 Jun 2026 · 15:00 IST"))
        # Design.
        self.assertTrue(judged["contrast"]["plain"]["passed"] and judged["contrast"]["same_token"])
        self.assertEqual({k: v["problems"] for k, v in judged["layout"].items()},
                         {"320/default": [], "320/long": [], "390/default": [], "390/long": []})
        self.assertTrue(judged["keyboard"]["ok"] and judged["tab_cues"]["ok"])
        self.assertEqual(judged["fades_under_reduced_motion"], ["about-dialog::backdrop:opacity"])
        self.assertEqual(judged["root_font_scaling"]["scaled"], 0)
        self.assertTrue(judged["wrap"]["ok"])
        self.assertEqual(judged["wrap_long"]["problems"], ["clipped:long_title"])  # 3-line clamp at 320 px
        # Timing and recovery.
        self.assertEqual(len(judged["first_card"]["cold"]), 3)
        self.assertTrue(all(d["render"] > 290 for d in judged["split"]["delayed"]))
        self.assertEqual(judged["three_g"]["misses"], [])
        self.assertEqual(judged["slow"]["pause"]["verdict"], "timed_out_with_recovery")
        self.assertEqual(judged["slow"]["retry"]["verdict"], "completed")
        print(json.dumps({"seen": seen, "judged": judged}, ensure_ascii=False, default=str))


if __name__ == "__main__":
    unittest.main()
