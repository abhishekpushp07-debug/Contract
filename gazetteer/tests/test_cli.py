"""Private output behavior for caller files, concurrent writers and paired selectors."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from gazetteer import apply_reference_release
from gazetteer.cli import CASES, REPORT, main
from gazetteer.examples import fixture


class LocalCLI(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
        self.output = self.root / "result"
        self.file = self.root / "edition.json"
        self.file.write_text(json.dumps(fixture(23)), encoding="utf-8")
        self.command = ["gazetteer", "apply-reference-release", "--out", str(self.output)]
        self.caller = self.command + ["--input", str(self.file)]

    def invoke(self, args):
        stderr = StringIO()
        with redirect_stderr(stderr), redirect_stdout(StringIO()):
            status = main(args)
        self.assertNotIn(str(self.root), stderr.getvalue())
        return status

    def test_api_file_equivalence_and_no_replacement(self):
        self.assertEqual(self.invoke(self.caller), 0)
        path = self.output / REPORT
        before = path.read_bytes()
        self.assertEqual(json.loads(before), apply_reference_release(fixture(23)))
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.output.stat().st_mode & 0o777, 0o700)
        self.file.write_text(json.dumps(fixture(15)), encoding="utf-8")
        self.assertEqual(self.invoke(self.caller), 1)
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual(list(self.output.iterdir()), [path])

    def test_concurrent_creation(self):
        with redirect_stderr(StringIO()), redirect_stdout(StringIO()), ThreadPoolExecutor(4) as pool:
            outcomes = list(pool.map(main, [self.caller] * 4))
        self.assertEqual(sorted(outcomes), [0, 1, 1, 1])
        self.assertEqual(list(self.output.iterdir()), [self.output / REPORT])
        self.assertEqual(json.loads((self.output / REPORT).read_bytes()), apply_reference_release(fixture(23)))

    def test_malformed_and_excessive_inputs_leave_no_file(self):
        duplicate = b'{"source":"bad",' + self.file.read_bytes()[1:]
        for payload in (duplicate, b"\xff", b"[" * 2000, b" " * (2 ** 20 + 1), b'{"x":NaN}'):
            self.file.write_bytes(payload)
            self.assertEqual(self.invoke(self.caller), 1)
            self.assertFalse(self.output.exists())

    def test_links_and_fifo(self):
        self.assertEqual(self.invoke(self.caller[:-1] + [str(self.root)]), 1)
        indirect = self.root / "indirect"
        indirect.symlink_to(self.file)
        self.assertEqual(self.invoke(self.caller[:-1] + [str(indirect)]), 1)
        pipe = self.root / "pipe"
        os.mkfifo(pipe)
        self.assertEqual(self.invoke(self.caller[:-1] + [str(pipe)]), 1)
        self.output.symlink_to(self.root)
        self.assertEqual(self.invoke(self.caller), 1)
        self.assertFalse((self.root / REPORT).exists())
        self.output.unlink()
        self.output.mkdir()
        (self.output / REPORT).symlink_to(self.file)
        self.assertEqual(self.invoke(self.caller), 1)
        self.assertEqual(json.loads(self.file.read_bytes()), fixture(23))

    def test_all_selectors_and_double_case(self):
        ids = [f"C071.{i:02}" for i in range(1, 26)]
        self.assertEqual([n for case in ids for n in CASES[case]], list(range(1, 27)))
        self.assertEqual(self.invoke(self.command + ["--case", "C071.08"]), 0)
        self.assertEqual(sorted(p.name for p in self.output.iterdir()), ["P071.08", "P071.09"])
        self.assertEqual(self.invoke(self.command + ["--case", "P071.08"]), 1)
        new = self.root / "all"
        self.assertEqual(self.invoke(self.command[:-1] + [str(new), "--case", "all"]), 0)
        self.assertEqual(len(list(new.iterdir())), 26)
        for case in self.output.iterdir():
            self.assertEqual((case / REPORT).read_bytes(), (new / case.name / REPORT).read_bytes())
