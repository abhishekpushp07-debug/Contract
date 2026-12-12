from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from nic import inspect
from nic.cli import CASES, REPORT, _publish, main
from nic.fixtures import fixture
from nic.proofs import prove, verify


class CommandTests(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.input = self.root / "capture.json"
        self.output = self.root / "report"

    def command(self, *args):
        with redirect_stderr(StringIO()) as err, redirect_stdout(StringIO()) as out:
            code = main(["nic", "inspect", *args, "--out", str(self.output)])
        return code, out.getvalue() + err.getvalue()

    def test_private_input_and_no_overwrite(self):
        panel = fixture(24)
        self.input.write_text(json.dumps(panel))
        code, message = self.command("--input", str(self.input))
        self.assertEqual(code, 0)
        self.assertNotIn("linden", message)
        path = self.output / REPORT
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        before = path.read_bytes()
        self.assertEqual(json.loads(before), inspect(panel))
        self.assertNotIn(b"body_b64", before)
        self.input.write_text(json.dumps(fixture(1)))
        self.assertEqual(self.command("--input", str(self.input))[0], 1)
        self.assertEqual(path.read_bytes(), before)

    def test_malformed_input_and_symlinks_do_not_publish(self):
        for data in (b"{}", b'{"secret-record":4}', b"\xff", b" "*(2*1024*1024+1),
                     b'{"tenants":[],"tenants":[]}', b'{"tenants":NaN}', b"["*1100):
            self.input.write_bytes(data)
            code, message = self.command("--input", str(self.input))
            self.assertEqual(code, 1)
            self.assertNotIn("secret-record", message)
            self.assertFalse(self.output.exists())
        self.input.write_text(json.dumps(fixture(24)))
        link = self.root / "link"
        link.symlink_to(self.input)
        self.assertEqual(self.command("--input", str(link))[0], 1)
        self.output.symlink_to(self.root)
        self.assertEqual(self.command("--input", str(self.input))[0], 1)
        self.assertFalse((self.root / REPORT).exists())

    def test_simultaneous_reports_have_one_winner(self):
        def write(index):
            try:
                _publish(self.output / REPORT, {"index": index})
                return index
            except FileExistsError:
                return None

        with ThreadPoolExecutor(max_workers=4) as pool:
            successful = [n for n in pool.map(write, range(10)) if n is not None]
        self.assertEqual(len(successful), 1)
        self.assertEqual([p.name for p in self.output.iterdir()], [REPORT])
        self.assertEqual(json.loads((self.output / REPORT).read_bytes()), {"index": successful[0]})

    def test_double_pocket_and_exact_original_selectors(self):
        self.assertEqual(self.command("--case", "C022.09")[0], 0)
        self.assertEqual({p.name for p in self.output.iterdir()}, {"P022.09", "P022.10"})
        for case in ("P022.09", "P022.10"):
            decision = json.loads((self.output / case / REPORT).read_bytes())
            self.assertEqual((decision["case"], decision["pocket"]), (case, "C022.09"))
        self.assertEqual(self.command("--case", "P022.09")[0], 1)
        for n in range(1, 27):
            self.assertEqual(CASES[f"P022.{n:02}"], (n,))
            self.assertIn(n, CASES[f"C022.{n if n <= 9 else n-1:02}"])
        self.assertEqual(CASES["all"], tuple(range(1, 27)))


class ProofTests(TestCase):
    def test_each_replay_and_assertion_has_a_falsifiable_fact(self):
        for n in range(1, 27):
            with self.subTest(case=n):
                proof = prove(n)
                encoded = json.dumps(proof["fixture"], ensure_ascii=False, sort_keys=True, allow_nan=False)
                self.assertEqual(proof["input_sha256"], sha256(encoded.encode()).hexdigest())
                self.assertEqual(proof["decision"], inspect(json.loads(encoded)))
                self.assertEqual(proof["expected"], verify(n, proof["decision"]))
                self.assertEqual((proof["replay"], proof["result"]), ("pass", "pass"))
                self.assertIn(next(iter(proof["expected"])), proof["mutation_detected"])

    def test_missing_control_and_changed_replay_are_failures(self):
        panel = fixture(5)
        original = inspect(panel)
        modified = deepcopy(original)
        modified["profiles"][0]["support"]["award"] = "parsed"
        with patch("nic.proofs.inspect", side_effect=[original, modified]):
            with self.assertRaisesRegex(AssertionError, "repeated inspection"):
                prove(5)
        with patch("nic.proofs.corrupt", return_value=(deepcopy(original), "unchanged")):
            with self.assertRaisesRegex(AssertionError, "Missed"):
                prove(5)
