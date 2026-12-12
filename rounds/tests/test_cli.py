from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from rounds import trace
from rounds.cli import CASES, REPORT, main
from rounds.fixtures import fixture
from rounds.proofs import _control, prove


class InterfaceTests(unittest.TestCase):
    def test_case_coverage_and_exact_controls(self):
        self.assertEqual(CASES["all"], tuple(range(1, 27)))
        for n, fault in enumerate(("Missing cancellation", "Missing active sibling",
                                   "Missing independent withdrawal"), 1):
            result = prove(n)
            self.assertEqual(result["decision"], trace(fixture(n)))
            self.assertEqual(CASES[result["case"]], (n,))
            self.assertEqual(CASES[result["pocket"]], (n,))
            self.assertEqual(result["replay"], result["result"])
            self.assertEqual(result["result"], "pass")
            self.assertIn(fault, result["mutation_detected"])
            frozen = json.dumps(result["fixture"], ensure_ascii=False, sort_keys=True)
            self.assertEqual(result["input_sha256"], sha256(frozen.encode()).hexdigest())
            with patch("rounds.proofs.verify", side_effect=AssertionError("unrelated")):
                with self.assertRaisesRegex(AssertionError, "unrelated"):
                    _control(n, result["fixture"], result["decision"])
            with patch("rounds.proofs.verify", return_value=None):
                with self.assertRaisesRegex(AssertionError, "escaped"):
                    _control(n, result["fixture"], result["decision"])

    def test_pristine_oracle_must_pass(self):
        with patch("rounds.proofs.verify", side_effect=AssertionError("pristine")):
            with self.assertRaisesRegex(AssertionError, "pristine"):
                prove(2)

    def test_private_input_and_no_overwrite(self):
        with TemporaryDirectory() as root, redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            filename = Path(root) / "panel"
            panel = fixture(2)
            filename.write_text(json.dumps(panel))
            args = ["rounds", "trace", "--input", str(filename), "--out", root]
            self.assertEqual(main(args), 0)
            report = Path(root) / REPORT
            self.assertEqual(report.stat().st_mode & 0o777, 0o600)
            self.assertEqual(json.loads(report.read_text()), trace(panel))
            saved = report.read_bytes()
            filename.write_text(json.dumps(fixture(1)))
            self.assertEqual(main(args), 1)
            self.assertEqual(report.read_bytes(), saved)

    def test_reject_unsafe_paths_and_duplicate_keys(self):
        with TemporaryDirectory() as root, redirect_stderr(StringIO()) as errors:
            src = Path(root) / "panel"
            link = Path(root) / "link"
            link.symlink_to(src)
            unsafe = Path(root) / "path"
            unsafe.symlink_to(root)
            args = ["rounds", "trace", "--out", root, "--input"]
            src.write_text('{"private":"do-not-echo","private":true}')
            self.assertEqual(main(args + [str(src)]), 1)
            src.write_text(json.dumps(fixture(1)))
            self.assertEqual(main(args + [str(link)]), 1)
            args[3] = str(unsafe)
            self.assertEqual(main(args + [str(src)]), 1)
            self.assertNotIn("do-not-echo", errors.getvalue())
            self.assertFalse((Path(root) / REPORT).exists())
