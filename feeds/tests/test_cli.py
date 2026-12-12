from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from feeds.cli import CASES, REPORT, main
from feeds.examples import example


class PrivateReports(unittest.TestCase):
    def setUp(self):
        area = TemporaryDirectory()
        self.addCleanup(area.cleanup)
        self.folder = Path(area.name)
        self.input = self.folder / "input.json"
        self.input.write_text(json.dumps(example(17)), encoding="utf-8")
        self.output = self.folder / "operator"
        self.report = self.output / REPORT
        self.args = ["feeds", "import", "--input", str(self.input), "--out", str(self.output)]
        self.enterContext(redirect_stderr(StringIO()))
        self.enterContext(redirect_stdout(StringIO()))

    def test_new_file_once(self):
        with ThreadPoolExecutor(2) as executor:
            self.assertEqual(sorted(executor.map(main, [self.args, self.args])), [0, 1])
        before = self.report.read_bytes()
        self.assertEqual(json.loads(before)["deliveries"][1]["status"], "duplicate")
        self.assertEqual(self.report.stat().st_mode & 0o777, 0o600)
        self.assertEqual(main(self.args), 1)
        self.assertEqual(self.report.read_bytes(), before)
        self.assertEqual(list(self.output.iterdir()), [self.report])

    def test_reject_output_symlink(self):
        self.output.symlink_to(self.folder)
        self.assertEqual(main(self.args), 1)
        self.assertFalse(self.report.exists())

    def test_bad_file(self):
        for payload in [b'{"agreement":1,"agreement":2}', b"null", b"[" * 10000,
                        b" " * (2 * 1024 * 1024 + 1), b"\xff"]:
            self.input.write_bytes(payload)
            self.assertEqual(main(self.args), 1)
            self.assertFalse(self.report.exists())

    def test_double_selector(self):
        self.assertEqual(CASES["C027.05"], (5, 6))
        self.assertEqual(main(["feeds", "import", "--case", "C027.05", "--out", str(self.output)]), 0)
        self.assertEqual(sorted(p.name for p in self.output.iterdir()), ["P027.05", "P027.06"])
