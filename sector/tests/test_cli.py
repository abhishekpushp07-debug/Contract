from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase

from sector import inspect
from sector.cli import CASES, LIMIT, REPORT
from sector.fixtures import fixture
from sector.proofs import Mismatch, prove, verify


ROOT = Path(__file__).resolve().parents[2]


class CliTests(TestCase):
    def setUp(self):
        root = TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.folder = Path(root.name)
        self.source = self.folder / "entry.json"
        self.out = self.folder / "out"
        self.source.write_text(json.dumps(fixture(7)), encoding="utf-8")

    def command(self, *arguments):
        return subprocess.run([sys.executable, "-B", "tenderctl", "sector", "inspect", *arguments,
                               "--out", self.out], cwd=ROOT, capture_output=True, text=True,
                              timeout=15)

    def test_concurrent_private_reports_cannot_overwrite_each_other(self):
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(self.command, "--input", self.source) for _ in range(2)]
        self.assertEqual(sorted(f.result().returncode for f in futures), [0, 1])
        path = self.out / REPORT
        self.assertEqual([path], list(self.out.iterdir()))
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(json.loads(path.read_bytes()), inspect(fixture(7)))

    def test_invalid_input_reports_no_data(self):
        for invalid in (b'{"pages":[],"pages":["private"]}', b"NaN", b"\xff", b"x" * (LIMIT+1),
                        b'{"pages":[{"private":1}]}', b"[" * 2000):
            self.source.write_bytes(invalid)
            result = self.command("--input", self.source)
            self.assertEqual(result.returncode, 1)
            self.assertNotIn("private", result.stderr + result.stdout)
            self.assertNotIn("Traceback", result.stderr)
            self.assertFalse(self.out.exists())

    def test_symlink_inputs_and_outputs_are_rejected(self):
        link = self.folder / "link"
        link.symlink_to(self.source)
        self.assertEqual(self.command("--input", link).returncode, 1)
        self.out.mkdir()
        guard = self.out / REPORT
        guard.symlink_to(self.source)
        original = self.source.read_bytes()
        self.assertEqual(self.command("--input", self.source).returncode, 1)
        self.assertTrue(guard.is_symlink())
        self.assertEqual(original, self.source.read_bytes())

    def test_paired_pocket_paths_mapping_and_exclusive_publication(self):
        self.assertEqual(CASES["all"], tuple(range(1, 27)))
        self.assertEqual(self.command("--case", "C025.02").returncode, 0)
        self.assertEqual(sorted(p.name for p in self.out.iterdir()), ["P025.02", "P025.03"])
        file = self.out / "P025.03" / REPORT
        original = file.read_bytes()
        self.assertEqual(self.command("--case", "P025.03").returncode, 1)
        self.assertEqual(original, file.read_bytes())
        self.assertEqual(self.command("--case", "C025.26").returncode, 2)
        self.assertEqual(self.command("--case", "P025.01", "--input", self.source).returncode, 2)

    def test_all_facts_and_specific_controls(self):
        for n in range(1, 27):
            with self.subTest(case=n):
                result = prove(n)
                self.assertEqual(result["case"], f"P025.{n:02}")
                self.assertEqual(result["pocket"], f"C025.{n if n <= 2 else n-1:02}")
                self.assertIn(n, CASES[result["pocket"]])
                self.assertEqual((result["result"], result["replay"]), ("pass", "pass"))
                self.assertIn(result["rejected_field"], result["expected"])
                encoded = json.dumps(result["fixture"], ensure_ascii=False, sort_keys=True)
                self.assertEqual(result["input_sha256"], sha256(encoded.encode()).hexdigest())
                result["decision"]["fetch_allowed"] = True
                with self.assertRaisesRegex(Mismatch, "fetch_allowed"):
                    verify(n, result["decision"])
