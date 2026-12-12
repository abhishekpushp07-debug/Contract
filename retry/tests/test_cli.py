from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from retry import simulate
from retry.cli import CASES, main
from retry.fixtures import expand, fixture
from retry.proofs import corrupt, verify
from retry.trace import RECEIPT, TRACE, encode


class Command(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.out = self.root / "out"
        self.panel = self.root / "panel.json"

    def run_cli(self, *args):
        self.output = StringIO()
        with redirect_stdout(self.output), redirect_stderr(self.output):
            return main(["retry", "simulate", *map(str, args), "--out", str(self.out)])

    def test_paired_route_and_no_split(self):
        subprocess.run([sys.executable, "-B", "tenderctl", "retry", "simulate",
                        "--case", "C016.05", "--out", str(self.out)], check=True, capture_output=True)
        self.assertEqual(sorted(p.name for p in self.out.iterdir()), ["P016.05", "P016.06"])
        self.assertEqual([n for i in range(1, 26) for n in CASES[f"C016.{i:02}"]], list(range(1, 27)))
        self.assertNotIn("C016.26", CASES)

    def test_all_replays_and_faults(self):
        self.assertEqual(self.run_cli("--case", "all"), 0)
        self.assertEqual(len(list(self.out.iterdir())), 26)
        for n in range(1, 27):
            with self.subTest(case=n):
                folder = self.out / f"P016.{n:02}"
                self.assertEqual({p.name for p in folder.iterdir()}, {RECEIPT, TRACE})
                report = json.loads((folder / RECEIPT).read_bytes())
                trace = (folder / TRACE).read_bytes()
                lines = [json.loads(row) for row in trace.splitlines()]
                self.assertEqual(sha256(trace).hexdigest(), report["trace_sha256"])
                self.assertEqual(sha256(encode(report["fixture"])).hexdigest(), report["input_sha256"])
                self.assertEqual(lines[-1]["expected"], report["expected"])
                self.assertEqual(lines[-1]["result"], "pass")
                self.assertEqual(lines[-1]["replay"], "pass")
                self.assertTrue(lines[-1]["mutation_detected"])
                self.assertEqual(lines[1:-2], [dict(event="step", **e) for e in report["decision"]["events"]])
                panel = expand(report["fixture"])
                result = simulate(panel)
                self.assertEqual(result, report["decision"])
                verify(n, result)
                intact = deepcopy(result)
                with self.assertRaises(AssertionError):
                    verify(n, corrupt(n, panel, result))
                self.assertEqual(result, intact)
                self.assertNotIn(b"synthetic-marker", trace + encode(report))

    def test_private_input_keeps_body_out_of_reports_and_logs(self):
        panel = expand(fixture(23))
        panel["steps"][1]["reply"]["body"] = "Session: private-marker\nother=private-marker"
        self.panel.write_bytes(encode(panel))
        for _ in range(2):
            self.assertEqual(self.run_cli("--input", self.panel), 0)
            self.assertNotIn("private-marker", self.output.getvalue())
        for file in self.out.iterdir():
            self.assertEqual(file.stat().st_mode & 0o777, 0o600)
            self.assertNotIn(b"private-marker", file.read_bytes())
        report = json.loads((self.out / RECEIPT).read_bytes())
        self.assertEqual(report["decision"], simulate(panel))
        self.assertTrue(report["decision"]["events"][1]["sample"]["session_field"])
        self.assertNotIn("fixture", report)
        self.assertNotIn("case", report)
        self.assertEqual(report["input_sha256"], sha256(encode(panel)).hexdigest())

    def test_invalid_scenarios_and_unsafe_targets(self):
        text = encode(fixture(1)).decode()
        for raw in ("null", "[]", text.replace('"steps":', '"steps": [], "steps":'),
                    text.replace('"minimum_seconds": 30', '"minimum_seconds": false'),
                    text.replace('"minimum_seconds": 30', '"minimum_seconds": NaN'),
                    text.replace("connect_timeout", "private-marker")):
            self.panel.write_text(raw)
            self.assertEqual(self.run_cli("--input", self.panel), 1)
            self.assertFalse(self.out.exists())
            self.assertNotIn("private-marker", self.output.getvalue())
        self.out.symlink_to(self.root)
        self.assertEqual(self.run_cli("--case", "P016.01"), 1)
        self.assertFalse((self.root / "P016.01").exists())

    def test_existing_pair_must_remain_identical(self):
        self.assertEqual(self.run_cli("--case", "P016.01"), 0)
        folder = self.out / "P016.01"
        trace = folder / TRACE
        original = trace.read_bytes()
        trace.write_bytes(original + b" ")
        self.assertEqual(self.run_cli("--case", "P016.01"), 1)
        self.assertEqual(trace.read_bytes(), original + b" ")
        trace.unlink()
        self.assertEqual(self.run_cli("--case", "P016.01"), 1)
        self.panel.write_bytes(original)
        trace.symlink_to(self.panel)
        self.assertEqual(self.run_cli("--case", "P016.01"), 1)
