"""Check public controls and the operator command independently of receipts."""

from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from ops import triage
from ops.cli import REPORT
from ops.fixtures import fixture
from ops.proofs import corrupt, phase_check, prove, verify
from scripts.compare_runs import compare


class Controls(unittest.TestCase):
    def test_every_original_has_an_effective_negative_control(self):
        for n in range(1, 27):
            with self.subTest(n=n):
                report = prove(n)
                panel = report["fixture"]
                original = report["decision"]
                damaged = corrupt(n, original, panel)
                self.assertEqual(panel, fixture(n))
                self.assertEqual(original, triage(panel))
                self.assertEqual(original, report["expected"])
                with self.assertRaises(AssertionError):
                    verify(n, damaged)
                with patch("ops.proofs.corrupt", return_value=original), self.assertRaisesRegex(
                        AssertionError, "Undetected"):
                    prove(n)

    def test_merge_occurs_before_computation(self):
        panel = fixture(6)
        with patch("ops.proofs.triage", wraps=triage) as run:
            mutated = corrupt(6, triage(panel), panel)
        expected = fixture(6)
        expected["sources"][0]["channels"]["document"]["observations"].pop(1)
        run.assert_called_once_with(expected)
        self.assertEqual([case["category"] for case in mutated["incidents"]], ["parse"])

    def test_clock_replacements_detachments_and_cardinality(self):
        for n, field in [(14, "observations"), (19, "retries")]:
            data = prove(n)
            altered = corrupt(n, data["decision"], data["fixture"])
            records = altered["incidents"][0][field]
            self.assertEqual(records[0], records[-1])
            self.assertEqual(len(records), len(data["decision"]["incidents"][0][field]) + 1)
        for n, path in [
            (3, ("incidents", 0, "observations", 0, "source")),
            (10, ("sources", 0, "channels", "discovery", "last_success_at")),
            (11, ("sources", 0, "channels", "discovery", "status")),
            (20, ("incidents", 0, "evidence", "citation")),
            (23, ("incidents", 0, "timeline", 1, "at")),
        ]:
            panel = fixture(n)
            value = triage(panel)
            changed = deepcopy(value)
            node = changed
            for component in path[:-1]:
                node = node[component]
            if n in (3, 20):
                del node[path[-1]]
            else:
                node[path[-1]] = "" if n == 11 else panel["as_of"]
            self.assertEqual(corrupt(n, value, panel), changed)

    def test_wrong_reference_or_replay_cannot_pass(self):
        panel = fixture(9)
        panel["hosts"]["boq-store"] = "wrong"
        with patch("ops.proofs.fixture", return_value=panel), self.assertRaises(AssertionError):
            prove(9)
        original = triage(fixture(9))
        with patch("ops.proofs.triage", side_effect=[original, triage(panel)]), self.assertRaisesRegex(
                AssertionError, "replay"):
            prove(9)
        with patch("ops.proofs.verify"), self.assertRaisesRegex(AssertionError, "Undetected"):
            phase_check(original)
        original["incidents"].clear()
        with self.assertRaises(AssertionError):
            phase_check(original)


class Command(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def run_cli(self, *args, code=0):
        entry = Path(__file__).resolve().parents[2] / "tenderctl"
        result = subprocess.run([sys.executable, "-B", str(entry), "ops", "triage", *args],
                                cwd=self.root, text=True, capture_output=True, timeout=15)
        self.assertEqual(result.returncode, code, result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        return result

    def test_order_and_pair(self):
        result = self.run_cli("--case", "all")
        self.assertEqual([line.split()[1] for line in result.stdout.splitlines()],
                         [f"P009.{n:02}" for n in range(1, 27)])
        for n in range(1, 26):
            self.run_cli("--case", f"C009.{n:02}", "--out", "pockets")
        summary = compare(self.root / "evidence/ops-triage", self.root / "pockets", "C009", 11)
        self.assertEqual(summary["matched_cases"], 26)
        for case in ("P009.27", "C009.26", "C009.00", "P008.01"):
            self.run_cli("--case", case, code=2)

    def test_phase_exit_and_private_inputs(self):
        request = self.root / "private-marker.json"
        panel = fixture(9)
        panel["hosts"]["boq-store"] = "new-team"
        request.write_text(json.dumps(panel))
        self.run_cli("--input", request, "--out", self.root)
        path = self.root / REPORT
        content = path.read_bytes()
        data = json.loads(content)
        incident, = data["incidents"]
        self.assertEqual(incident["owner"], "new-team")
        self.assertEqual(incident["status"], "open")
        self.assertEqual(data["sources"][0]["channels"]["discovery"]["status"], "healthy")
        self.assertEqual(data["sources"][0]["channels"]["document"]["status"], "degraded")
        self.assertNotIn("fixture", data)
        self.run_cli("--input", path, "--out", self.root, code=1)
        for bad in ('null', '{"sources":[]}', json.dumps(panel).replace('"id":', '"id":"private-marker","id":', 1),
                    json.dumps(panel).replace("new-team", "https://private-marker.invalid"), None):
            if bad is None:
                request.unlink()
            else:
                request.write_text(bad)
            result = self.run_cli("--input", request, "--out", self.root, code=1)
            self.assertNotIn("private-marker", result.stdout + result.stderr)
            self.assertEqual(path.read_bytes(), content)
