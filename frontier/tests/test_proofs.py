from copy import deepcopy
import json
import unittest
from unittest.mock import patch

from frontier.fixtures import fixture
from frontier.proofs import FACTS, corrupt, prove, verify


class Proofs(unittest.TestCase):
    def test_live_checks_and_exact_control_damage(self):
        for n in range(1, 27):
            with self.subTest(n=n):
                report = prove(n)
                self.assertEqual(report["fixture"], fixture(n))
                self.assertEqual(report["decision"], report["expected"])
                self.assertNotIn('"token"', json.dumps(report))
                self.assertEqual(report["kind"], "synthetic")
                expected = deepcopy(report["decision"])
                if n == 1:
                    expected["classes"].pop(0)
                elif n in (2, 3, 6, 9, 10, 13, 16):
                    field = {2: "detail_claims", 3: "binary", 6: "entry", 9: "early_claims",
                             10: "state", 13: "owner_matches", 16: "reserved"}[n]
                    del expected[field]
                elif n in (4, 11, 12, 14):
                    field = {4: "keys", 11: "pending", 12: "queue", 14: "renewals"}[n]
                    expected[field] *= 2
                elif n in (5, 7, 17):
                    expected[{5: "tenants", 7: "windows", 17: "outcomes"}[n]].pop()
                elif n == 8:
                    del expected["evidence"]["reference"]
                elif n == 15:
                    expected["chain"][1]["previous"] = None
                elif n in (18, 19):
                    del expected["order"][0]["base" if n == 18 else "score"]
                elif n == 20:
                    del expected["alerts"][0]["queue_class"]
                elif n == 21:
                    del expected["reason"]
                elif n == 22:
                    expected["retry"]["intent"] = None
                elif n == 23:
                    expected["pauses"] = []
                    expected["granted"].insert(0, dict(tenant="north", target="Jetty-8"))
                    expected["paused_grants"] = 1
                    expected["states"][1] = "leased"
                elif n == 24:
                    del expected["pending"]["attachment"]
                elif n == 25:
                    expected["revisions"] *= 2
                elif n == 26:
                    del expected["after"]["terminal"]
                damaged = corrupt(n, report["fixture"], report["decision"])
                self.assertEqual(expected, damaged)
                with self.assertRaises(AssertionError):
                    verify(n, damaged)
                self.assertEqual(report["decision"], report["expected"])
                self.assertEqual(report["fixture"], fixture(n))

    def test_changed_input_cannot_redefine_the_expected_facts(self):
        for n, path, replacement in [
            (1, ("jobs", 0, "target"), "extra"),
            (4, ("jobs", 1, "target"), "other"),
            (5, ("jobs", 1, "tenant"), "north"),
            (6, ("job", "entry"), "https://elsewhere.example"),
            (7, ("jobs", 1, "window"), "2026-10-03T09:00:00Z"),
            (8, ("evidence", "reference"), "Rev-1"),
            (9, ("check",), "2026-10-01T10:00:00Z"),
            (10, ("job", "expires"), "2026-10-02T12:00:00Z"),
            (11, ("concurrent",), 1),
            (14, ("heartbeat",), "2026-10-01T09:00:29Z"),
            (15, ("replacement",), "other"),
            (16, ("requested",), 1),
            (17, ("failures", 2), "aborted"),
            (18, ("jobs", 1, "urgency"), "routine"),
            (19, ("check",), "2026-10-01T19:00:00Z"),
            (20, ("bound_seconds",), 61),
            (21, ("observed",), "2026-10-01T09:00:11Z"),
            (22, ("approval",), "different"),
            (23, ("paused_at",), "2026-10-01T09:00:11Z"),
            (24, ("jobs", 2, "kind"), "binary"),
            (25, ("material",), "changed"),
            (26, ("check",), "2026-10-01T09:00:59Z"),
        ]:
            panel = fixture(n)
            node = panel
            for key in path[:-1]:
                node = node[key]
            node[path[-1]] = replacement
            with (self.subTest(n=n), patch("frontier.proofs.fixture", return_value=panel),
                  self.assertRaises(AssertionError)):
                prove(n)

    def test_no_pass_on_wrong_type_failed_replay_or_ineffective_control(self):
        good = FACTS[9]
        wrong = dict(good, early_claims=False)
        with patch("frontier.proofs.exercise", return_value=wrong), self.assertRaises(AssertionError):
            prove(9)
        with (patch("frontier.proofs.exercise", side_effect=[good, wrong]),
              self.assertRaisesRegex(AssertionError, "replay")):
            prove(9)
        with (patch("frontier.proofs.corrupt", return_value=good),
              self.assertRaisesRegex(AssertionError, "Undetected")):
            prove(9)
