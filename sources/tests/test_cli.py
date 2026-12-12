"""Verify read isolation, exact case mapping and replay through the operator command."""

import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from sources.cli import case_numbers


class ChannelCLI(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def run_cli(self, *args, status=0):
        entry = Path(__file__).resolve().parents[2] / "tenderctl"
        completed = subprocess.run([sys.executable, "-B", str(entry), "sources", "discover", *args],
                                   cwd=self.root, text=True, capture_output=True, timeout=20)
        self.assertEqual(completed.returncode, status, completed.stderr)

    def test_paired_pocket_and_boundaries(self):
        groups = [case_numbers(f"C004.{n:02}") for n in range(1, 26)]
        self.assertEqual(groups[16], (17, 18))
        self.assertEqual(tuple(n for g in groups for n in g), case_numbers("all"))
        self.assertEqual(case_numbers("P004.26"), (26,))
        for key in ["C004.26", "P004.00", "P004.27", "P003.12", "../C004.17"]:
            with self.assertRaises(ValueError):
                case_numbers(key)
        self.run_cli("--case", "C004.17", "--out", self.root)
        files = sorted(self.root.glob("P*/channel-graph.json"))
        self.assertEqual([f.parent.name for f in files], ["P004.17", "P004.18"])
        for path in files:
            report = json.loads(path.read_bytes())
            self.assertEqual(report["case"], path.parent.name)
            self.assertEqual(report["pocket"], "C004.17")

    def test_specific_edition_and_failed_replacement(self):
        request = self.root / "request.json"
        result = self.root / "channel-graph.json"
        panel = dict(buyers=["works"], editions=[dict(id="v1", edges=[]), dict(id="v2", previous="v1", edges=[])])
        request.write_text(json.dumps(panel))
        self.run_cli("--input", request, "--out", self.root, "--revision", "v1")
        original = result.read_bytes()
        self.assertEqual(json.loads(original)["revision"], "v1")
        self.run_cli("--input", result, "--out", self.root, status=1)
        self.run_cli("--input", request, "--out", self.root, "--revision", "v3", status=1)
        self.run_cli("--case", "P004.01", "--revision", "v1", status=2)
        for bad in ("null", "{}", '{"buyers":[],"buyers":[],"editions":[{"id":"new"}]}'):
            request.write_text(bad)
            self.run_cli("--input", request, "--out", self.root, status=1)
            self.assertEqual(result.read_bytes(), original)
        self.assertFalse(json.loads(original)["fetch_allowed"])

    def test_archived_trace_matches_the_exit_case(self):
        self.run_cli("--trace", "--out", self.root)
        self.run_cli("--case", "C004.25", "--out", self.root)
        trace = json.loads((self.root / "trace.json").read_bytes())
        final = json.loads((self.root / "P004.26/channel-graph.json").read_bytes())
        self.assertEqual(final["phase_check"], trace)
        self.assertEqual(trace["result"], "pass")
        self.assertTrue(trace["mutation_detected"])
