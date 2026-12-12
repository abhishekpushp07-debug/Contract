from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from network.cli import main, REPORT
from network.fixtures import fixture
from network.proofs import prove, verify
from network.rules import quarantine


class OperatorChecks(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.stream = StringIO()

    def run_cli(self, *args):
        with redirect_stdout(self.stream), redirect_stderr(self.stream):
            return main(["network", "decide", "--out", str(self.root), *args])

    def test_all_controls_and_replay(self):
        for n in range(1, 27):
            with self.subTest(n=n):
                report = prove(n)
                self.assertTrue(report["mutation_detected"])
                self.assertEqual(report["result"], report["replay"])
                self.assertNotIn("MARKER", json.dumps(report))
                decision = report["decision"]
                decision["wire"].append({"host": "unlisted.example"})
                with self.assertRaises(AssertionError):
                    verify(n, decision)

    def test_pair_maps_to_exactly_two_original_cases(self):
        self.assertEqual(self.run_cli("--case", "C014.24"), 0)
        self.assertEqual(sorted(p.name for p in self.root.iterdir()), ["P014.24", "P014.25"])
        for case in ("P014.24", "P014.25"):
            self.assertEqual(json.loads((self.root / case / REPORT).read_text())["pocket"], "C014.24")

    def test_input_never_echoes_query_or_responses(self):
        trial = fixture(24)["trial"]
        trial["steps"][0]["location"] += "?signature=SYNTHETIC-PRIVATE"
        trial["steps"][1]["chunks"][0]["data"] = "SYNTHETIC-BODY"
        path = self.root / "input.json"
        path.write_text(json.dumps(trial))
        self.assertEqual(self.run_cli("--input", str(path)), 0)
        report = (self.root / REPORT).read_text()
        self.assertTrue(json.loads(report)["complete"])
        self.assertEqual(self.run_cli("--input", str(path)), 1)
        self.assertNotIn("SYNTHETIC", report + self.stream.getvalue())

    def test_reject_malformed_input_and_unknown_options(self):
        path = self.root / "input.json"
        for raw in ('{"url":"SYNTHETIC", "url":""}', '{"credentials":"SYNTHETIC"}', '["SYNTHETIC"]'):
            path.write_text(raw)
            self.assertEqual(self.run_cli("--input", str(path)), 1)
            self.assertFalse((self.root / REPORT).exists())
            self.assertNotIn("SYNTHETIC", self.stream.getvalue())

    def test_changed_and_unknown_dependencies_are_held(self):
        panel = fixture(26)
        previous, current = panel["previous"], panel["trial"]["policy"]
        queue = panel["queued"] + [dict(id="unassigned", grants=[])]
        self.assertEqual(quarantine(previous, current, queue)["quarantine"], ["boq", "unassigned"])
        current["grants"][0]["path"] = "/new/"
        self.assertEqual(quarantine(previous, current, queue)["quarantine"],
                         ["boq", "notice", "unassigned"])
        with self.assertRaises(ValueError):
            quarantine(previous, previous, queue)
