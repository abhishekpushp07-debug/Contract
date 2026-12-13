"""Private CLI output, persisted fixture replay and invalid panels."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from access import replay
from access.cli import CASES, REPORT, _write, main
from access.fixtures import fixture
from access.proofs import CHECKS, mutate, validate


def canonical(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True, allow_nan=False).encode()


class ReceiptChecks(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.dest = self.root / "result"

    def cli(self, *args):
        out = StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            status = main(["access", "authorize", *map(str, args), "--out", str(self.dest)])
        self.assertNotIn("5550100", out.getvalue())
        return status

    def test_saved_fixtures_reversed_keys_and_mutations(self):
        self.assertEqual(self.cli("--case", "all"), 0)
        self.assertEqual(len(list(self.dest.iterdir())), 26)
        for n in range(1, 27):
            with self.subTest(case=n):
                case = f"P087.{n:02}"
                file = self.dest / case / REPORT
                record = json.loads(file.read_bytes())
                self.assertEqual(record["pocket"], f"C087.{n - (n > 16):02}")
                self.assertIn(n, CASES[record["pocket"]])
                self.assertEqual(CASES[case], (n,))
                self.assertEqual(record["input_sha256"], sha256(canonical(record["fixture"])).hexdigest())
                for hook in (dict, lambda pairs: dict(reversed(pairs))):
                    panel = json.loads(file.read_bytes(), object_pairs_hook=hook)["fixture"]
                    self.assertEqual(canonical(replay(panel)), canonical(record["decision"]))
                bad = record["decision"]
                mutate(n, bad)
                with self.assertRaises(ValueError) as error:
                    validate(n, bad)
                self.assertEqual(str(error.exception), CHECKS[n][1])
        self.assertEqual(CASES["C087.16"], (16, 17))

    def test_panel_never_echoes_diagnostic_and_cannot_clobber(self):
        src = self.root / "input"
        src.write_bytes(canonical(fixture(9)))
        self.assertEqual(self.cli("--input", src), 0)
        output = self.dest / REPORT
        self.assertEqual(output.stat().st_mode & 0o777, 0o600)
        saved = output.read_bytes()
        self.assertNotIn(b"5550100", saved)
        self.assertIn(b"[masked]", saved)
        src.write_bytes(canonical(fixture(10)))
        self.assertEqual(self.cli("--input", src), 1)
        self.assertEqual(output.read_bytes(), saved)

    def test_malformed_duplicate_symlink_and_large(self):
        src = self.root / "input"
        for value in (b'{"requests":[], "requests":[]}', b'\xff', b" " * 1_048_577,
                      b'{"requests":[]}', b'{"requests":[NaN]}', b"[" * 10000):
            src.write_bytes(value)
            self.assertEqual(self.cli("--input", src), 1)
        src.write_bytes(canonical(fixture(9)))
        link = self.root / "link"
        link.symlink_to(src)
        self.assertEqual(self.cli("--input", link), 1)
        self.dest.symlink_to(self.root)
        self.assertEqual(self.cli("--input", src), 1)
        self.assertFalse((self.root / REPORT).exists())
        with self.assertRaises(ValueError):
            replay(dict(requests=fixture(9)["requests"] * 65))

    def test_racing_install(self):
        def publish(value):
            try:
                _write(self.dest, dict(winner=value))
                return [value]
            except FileExistsError:
                return []

        with ThreadPoolExecutor(2) as pool:
            winners = sum(pool.map(publish, [1, 2]), [])
        self.assertEqual(len(winners), 1)
        self.assertEqual(json.loads((self.dest / REPORT).read_bytes()), dict(winner=winners[0]))
        self.assertEqual(list(self.dest.iterdir()), [self.dest / REPORT])
