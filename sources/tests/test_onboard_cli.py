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

    def run_cli(self, *args, status=0, redact=None):
        entry = Path(__file__).resolve().parents[2] / "tenderctl"
        result = subprocess.run([sys.executable, "-B", str(entry), "sources", "onboard", *args],
                                cwd=self.root, text=True, capture_output=True, timeout=15)
        if redact is not None:
            self.assertNotIn(redact, result.stdout + result.stderr)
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
        for key in ("C006.00", "C006.26", "P006.27", "P004.01", "../P006.01", ""):
            self.run_cli("--case", key, status=1)

    def test_complete_case_mapping_and_exit(self):
        from sources.onboard_cli import case_numbers
        groups = [case_numbers(f"C006.{n:02}") for n in range(1, 26)]
        self.assertEqual(groups[11], (12, 13))
        self.assertEqual(tuple(n for group in groups for n in group), case_numbers("all"))
        self.run_cli("--case", "all", "--out", "all")
        self.run_cli("--case", "C006.12", "--out", "pair")
        self.run_cli("--case", "C006.25", "--out", "last")
        self.assertEqual(len(list((self.root / "all").glob("P*/onboarding-dossier.json"))), 26)
        self.assertEqual(sorted(p.name for p in (self.root / "pair").iterdir()), ["P006.12", "P006.13"])
        for n in range(1, 27):
            case = f"P006.{n:02}"
            key = Path(case) / "onboarding-dossier.json"
            raw = (self.root / "all" / key).read_bytes()
            report = json.loads(raw)
            self.assertEqual(report["case"], case)
            self.assertEqual(report["pocket"], f"C006.{n - (n > 12):02}")
            self.assertEqual(report["result"], "pass")
            if n in (12, 13, 26):
                where = "last" if n == 26 else "pair"
                self.assertEqual((self.root / where / key).read_bytes(), raw)
        self.assertEqual(report["phase_check"]["result"], "pass")
        self.assertTrue(report["phase_check"]["mutation_detected"])

    def test_operator_errors_do_not_echo_input(self):
        request = self.root / "session.json"
        request.write_text('{"samples":[],"PRIVATE_SENTINEL":0}')
        entry = Path(__file__).resolve().parents[2] / "tenderctl"
        attempt = subprocess.run([sys.executable, "-B", str(entry), "sources", "onboard",
                                  "--input", str(request)], cwd=self.root, text=True,
                                 capture_output=True, timeout=15)
        self.assertEqual(attempt.returncode, 1)
        self.assertNotIn("PRIVATE_SENTINEL", attempt.stderr + attempt.stdout)
        self.assertNotIn("Traceback", attempt.stderr)
        self.assertFalse(any(self.root.rglob("onboarding-dossier.json")))

    def test_redaction_through_operator_cli(self):
        proof = json.loads(self.run_cli("--case", "P006.23").read_bytes())
        panel = proof["fixture"]
        marker = "sample-only-sensitive-value"
        panel["samples"][0]["capture"] = {"session_token": marker}
        request = self.root / "samples.json"
        request.write_text(json.dumps(panel))
        path = self.run_cli("--input", request, redact=marker)
        result = path.read_bytes()
        self.assertNotIn(marker.encode(), result)
        self.assertEqual(json.loads(result), proof["decision"])
        panel["samples"][0]["capture"]["other"] = marker
        request.write_text(json.dumps(panel))
        self.run_cli("--input", request, status=1, redact=marker)
        self.assertEqual(path.read_bytes(), result)

    def test_rehearsal_cannot_repeat_capture_in_evidence(self):
        proof = json.loads(self.run_cli("--case", "P006.26").read_bytes())
        panel = proof["phase_check"]["fixture"]
        marker = "synthetic-operator-capture-marker"
        panel["samples"][0]["capture"] = {"session_token": marker}
        request = self.root / "job.json"
        request.write_text(json.dumps(panel))
        path = self.run_cli("--input", request, redact=marker)
        original = path.read_bytes()
        self.assertNotIn(marker.encode(), original)
        first, second = json.loads(original)["profiles"]
        self.assertFalse(first["rehearsal"]["activation_allowed"])
        self.assertFalse(second["active"])
        self.assertIsNone(second["rehearsal"])
        panel["rehearsals"][0]["job"]["evidence"]["source"] = "Private session " + marker
        request.write_text(json.dumps(panel))
        self.run_cli("--input", request, status=1, redact=marker)
        self.assertEqual(path.read_bytes(), original)
