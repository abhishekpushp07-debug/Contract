"""Exercise candidate dossiers independently of the discovery command."""

import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


class OnboardCLI(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def run_cli(self, *args, status=0):
        entry = Path(__file__).resolve().parents[2] / "tenderctl"
        result = subprocess.run([sys.executable, "-B", str(entry), "sources", "onboard", *args],
                                cwd=self.root, text=True, capture_output=True, timeout=15)
        self.assertEqual(result.returncode, status, result.stderr)
        return self.root / result.stdout.strip()

    def test_operator_file_and_invalid_replacements(self):
        subject = dict(buyer="board", source_id="public", tenant="ward", selector="A",
                       url="https://bids.example/ward")
        citation = dict(kind="official", source="agency directory", observed_at="2026-05-07T11:00:00Z")
        panel = dict(candidates=[dict(subject, display_name="Ward A")],
                     links=[dict(subject, evidence=citation)])
        request = self.root / "input.json"
        request.write_text(json.dumps(panel))
        path = self.run_cli("--input", request)
        original = path.read_bytes()
        record = json.loads(original)
        self.assertFalse(record["profiles"][0]["active"])
        self.assertFalse(record["onboarded"])
        self.assertFalse(record["fetch_allowed"])
        self.run_cli("--input", path, status=1)
        for bad in ('null', '{"links":[],"links":[],"candidates":[]}', '{"links":{}}'):
            request.write_text(bad)
            self.run_cli("--input", request, status=1)
            self.assertEqual(path.read_bytes(), original)

    def test_submitted_routes_and_unverified_link(self):
        proof = json.loads(self.run_cli("--case", "P006.10").read_bytes())
        panel = proof["fixture"]
        request = self.root / "entry.json"
        request.write_text(json.dumps(panel))
        path = self.run_cli("--input", request)
        valid = path.read_bytes()
        result = json.loads(valid)
        self.assertEqual(result, proof["decision"])
        self.assertFalse(result["profiles"][0]["navigation"]["downloader_active"])
        panel["navigation"][0]["tenant"] = "different"
        request.write_text(json.dumps(panel))
        self.run_cli("--input", request, status=1)
        self.assertEqual(path.read_bytes(), valid)

    def test_exact_case_aliases_and_isolation(self):
        for n in range(1, 11):
            case = f"P006.{n:02}"
            path = self.run_cli("--case", case)
            self.assertEqual(path.parent.name, case)
            report = json.loads(path.read_bytes())
            self.assertEqual(report["case"], case)
            self.assertEqual(report["result"], "pass")
            duplicate = self.run_cli("--case", report["pocket"], "--out", "again")
            self.assertEqual(path.read_bytes(), duplicate.read_bytes())
        for key in ("C006.00", "P006.26", "P004.01", "../P006.01", ""):
            self.run_cli("--case", key, status=1)
