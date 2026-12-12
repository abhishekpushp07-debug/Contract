"""Private CLI outputs and exact case routing."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from pages.cli import CASES, REPORT, main
from pages.evidence import encode, MAX_INPUT
from pages.fixtures import fixture


class Command(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.path = self.base / "in.json"
        self.out = self.base / "result"
        self.args = ["pages", "reconcile", "--input", str(self.path), "--out", str(self.out)]

    def call(self, args):
        with redirect_stderr(io.StringIO()), redirect_stdout(io.StringIO()):
            return main(args)

    def test_invalid_or_oversize_input(self):
        for body in [b'{"x":1,"x":1}', b'{"x":NaN}', b'{}', b'x' * (MAX_INPUT + 1)]:
            self.path.write_bytes(body)
            self.assertEqual(self.call(self.args), 1)
            self.assertFalse(self.out.exists())

    def test_symlinks(self):
        source = self.base / "real.json"
        source.write_bytes(encode(fixture(1)))
        self.path.symlink_to(source)
        self.assertEqual(self.call(self.args), 1)
        self.out.symlink_to(self.base)
        self.args[3] = str(source)
        self.assertEqual(self.call(self.args), 1)
        self.assertFalse((self.base / REPORT).exists())

    def test_only_one_writer_can_publish(self):
        self.path.write_bytes(encode(fixture(18)))
        command = [sys.executable, "-B", str(Path(__file__).resolve().parents[2] / "tenderctl"), *self.args]
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: subprocess.run(command, capture_output=True), range(2)))
        self.assertEqual(sorted(result.returncode for result in results), [0, 1])
        result = self.out / REPORT
        original = result.read_bytes()
        self.assertEqual(json.loads(original)["shortfall"], 3)
        self.assertEqual(result.stat().st_mode & 0o077, 0)
        self.path.write_bytes(encode(fixture(1)))
        self.assertEqual(self.call(self.args), 1)
        self.assertEqual(result.read_bytes(), original)

    def test_paired_pocket_and_order(self):
        cases = [i for n in range(1, 26) for i in CASES[f"C028.{n:02}"]]
        self.assertEqual(cases, list(range(1, 27)))
        args = ["pages", "reconcile", "--case", "C028.05", "--out", str(self.out)]
        self.assertEqual(self.call(args), 0)
        self.assertEqual(sorted(path.name for path in self.out.iterdir()), ["P028.05", "P028.06"])
        self.assertEqual(self.call(args), 1)
