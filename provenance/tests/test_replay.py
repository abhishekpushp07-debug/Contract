from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from provenance import explain
from provenance.cli import CASES, REPORT, main
from provenance.fixtures import fixture
from provenance.proofs import corrupt, prove, verify


class ReplayTests(TestCase):
    def test_individual_cases_and_controls_offline(self):
        with patch("socket.getaddrinfo", side_effect=AssertionError), \
                patch("socket.socket.connect", side_effect=AssertionError):
            for n in range(1, 27):
                with self.subTest(n=n):
                    proof = prove(n)
                    self.assertEqual(proof["case"], f"P019.{n:02}")
                    self.assertEqual(proof["pocket"], f"C019.{n-(n > 17):02}")
                    self.assertEqual(proof["result"], "pass")
                    self.assertEqual(proof["replay"], "pass")
                    encoded = json.dumps(fixture(n), sort_keys=True, ensure_ascii=False).encode()
                    self.assertEqual(proof["input_sha256"], sha256(encoded).hexdigest())
                    original = deepcopy(proof)
                    changed, description = corrupt(n, proof["fixture"], proof["decision"])
                    self.assertEqual(description, proof["mutation_detected"])
                    with self.assertRaises(AssertionError):
                        verify(n, changed)
                    self.assertEqual(proof, original)

    def test_selectors_and_paired_outputs(self):
        self.assertEqual(CASES["all"], tuple(range(1, 27)))
        self.assertEqual(len(CASES), 52)
        for n in range(1, 26):
            expected = (17, 18) if n == 17 else (n+(n > 17),)
            self.assertEqual(CASES[f"C019.{n:02}"], expected)
        with TemporaryDirectory() as folder, redirect_stderr(StringIO()), redirect_stdout(StringIO()):
            for bad in ("P019.1", "P019.27", "C019.26", "C019.00", "All"):
                with self.assertRaises(SystemExit):
                    main(["evidence", "explain", "--case", bad, "--out", folder])
            self.assertEqual(main(["evidence", "explain", "--case", "C019.17", "--out", folder]), 0)
            self.assertEqual(sorted(p.parent.name for p in Path(folder).rglob(REPORT)),
                             ["P019.17", "P019.18"])

    def test_cli_input_private_and_no_overwrite(self):
        panel = fixture(26)
        stream = StringIO()
        with TemporaryDirectory() as folder, redirect_stdout(stream), redirect_stderr(stream):
            source = Path(folder) / "trial.json"
            output = Path(folder) / REPORT
            args = ["evidence", "explain", "--input", str(source), "--out", folder]
            for malformed in ("null", '{"duplicate":1,"duplicate":2}', "[]", '{"private":"abc"}'):
                source.write_text(malformed)
                self.assertEqual(main(args), 1)
                self.assertFalse(output.exists())
            source.write_text(json.dumps(panel))
            self.assertEqual(main(args), 0)
            self.assertEqual(json.loads(output.read_text()), explain(panel))
            source.write_text(json.dumps(fixture(1)))
            self.assertEqual(main(args), 1)
            self.assertEqual(json.loads(output.read_text()), explain(panel))
            for sensitive in ("abc", "2026-03-31", "water", "gov.example", folder):
                self.assertNotIn(sensitive, stream.getvalue())
