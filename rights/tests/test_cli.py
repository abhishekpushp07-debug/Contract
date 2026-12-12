"""Operator entry point and failure isolation for permission reviews."""

import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from rights.cli import case_numbers, REPORT


class RightsCLI(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def invoke(self, *args, expected=0):
        entry = Path(__file__).resolve().parents[2] / "tenderctl"
        result = subprocess.run([sys.executable, "-B", str(entry), "rights", "evaluate", *args],
                                cwd=self.root, text=True, capture_output=True, timeout=30)
        self.assertEqual(result.returncode, expected, result.stderr)
        return result

    def test_date_pair_and_case_aliases(self):
        groups = [case_numbers(f"C005.{n:02}") for n in range(1, 26)]
        self.assertEqual(groups[18], (19, 20))
        self.assertEqual(tuple(n for g in groups for n in g), case_numbers("all"))
        for key in ("C005.26", "P005.00", "P005.27", "P004.09", "../C005.19"):
            with self.assertRaises(ValueError):
                case_numbers(key)
        self.invoke("--case", "C005.19", "--out", self.root)
        reports = sorted(self.root.glob("P*/" + REPORT))
        self.assertEqual([p.parent.name for p in reports], ["P005.19", "P005.20"])
        for path in reports:
            receipt = json.loads(path.read_bytes())
            self.assertEqual(receipt["case"], path.parent.name)
            self.assertEqual(receipt["pocket"], "C005.19")

    def test_unverified_site_creates_no_permissions(self):
        request = self.root / "panel.json"
        output = self.root / REPORT
        doc = {"id": "terms", "url": "https://board.test/notices/terms.pdf",
               "owner": "Example Works", "class": "notice", "public": True}
        requests = [{"id": action, "at": "2026-10-01T00:00:00Z", "resource": "terms", "action": action}
                    for action in ("link", "retrieve", "mirror", "extract")]
        request.write_text(json.dumps(dict(snapshots=[], resources=[doc], requests=requests)))
        self.invoke("--input", request, "--out", self.root)
        original = output.read_bytes()
        decisions = json.loads(original)["decisions"]
        self.assertEqual(len(decisions), 4)
        for decision in decisions:
            self.assertNotEqual(decision["status"], "allow")
            self.assertIsNone(decision["manifest"]["local_url"])
            self.assertFalse(decision["schedule"])
        for bad in ("null", "{}", '{"snapshots":[],"snapshots":[],"resources":[],"requests":[]}',
                    '{"snapshots":[],"resources":[],"requests":[NaN]}'):
            request.write_text(bad)
            result = self.invoke("--input", request, "--out", self.root, expected=1)
            self.assertIn("No new approval", result.stderr)
            self.assertEqual(output.read_bytes(), original)
        self.invoke("--input", output, "--out", self.root, expected=1)
        self.assertEqual(output.read_bytes(), original)
