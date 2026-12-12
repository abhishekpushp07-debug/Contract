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

from validators import revalidate
from validators.cli import CASES, REPORT, main
from validators.fixtures import fixture, materialize
from validators.proofs import prove, verify, corrupt


class ReplayTests(TestCase):
    def test_each_original_case_replays_and_detects_its_control(self):
        with patch("socket.getaddrinfo", side_effect=AssertionError), \
                patch("socket.socket.connect", side_effect=AssertionError):
            for n in range(1, 27):
                with self.subTest(n=n):
                    proof = prove(n)
                    self.assertEqual(proof["pocket"], f"C015.{max(1, n-1):02}")
                    self.assertEqual(proof["case"], f"P015.{n:02}")
                    self.assertEqual(proof["result"], "pass")
                    self.assertEqual(proof["replay"], "pass")
                    self.assertEqual(proof["fixture"], fixture(n))
                    encoded = json.dumps(fixture(n), sort_keys=True, ensure_ascii=False).encode()
                    self.assertEqual(sha256(encoded).hexdigest(), proof["input_sha256"])
                    before = deepcopy(proof)
                    mutant, name = corrupt(n, proof["fixture"], proof["decision"])
                    self.assertEqual(name, proof["mutation_detected"])
                    with self.assertRaises(AssertionError):
                        verify(n, mutant)
                    self.assertEqual(proof, before)

    def test_concurrent_private_controls_have_no_global_effect(self):
        def trial(i):
            if i % 4 in (0, 1):
                self.assertEqual(prove((5, 15)[i % 4])["result"], "pass")
            else:
                n = (4, 15)[i % 2]
                out = revalidate(materialize(fixture(n)))
                self.assertEqual(len(out["representations"]), 2 if n == 4 else 0)
        with ThreadPoolExecutor(6) as workers:
            list(workers.map(trial, range(40)))

    def test_cli_request_and_restricted_results(self):
        sample = materialize(fixture(15))
        sample["steps"][0]["request"] = {"Accept-Language": "en-x-private-372"}
        with TemporaryDirectory() as folder:
            root = Path(folder)
            file = root / "in.json"
            file.write_text(json.dumps(sample))
            stream = StringIO()
            with redirect_stdout(stream), redirect_stderr(stream):
                code = main(["http", "revalidate", "--input", str(file), "--out", folder])
            self.assertEqual(code, 0)
            result = (root / REPORT).read_text()
            for secret in ("transient-only", "en-x-private-372", sample["steps"][0]["body_b64"]):
                self.assertNotIn(secret, result + stream.getvalue())
            self.assertEqual(json.loads(result)["representations"], [])
            self.assertEqual(json.loads(result)["checks"],
                             [{"checked_at": "2026-04-01T00:00:00Z", "status": 200, "result": "excluded"}])
            with redirect_stderr(stream):
                self.assertEqual(main(["http", "revalidate", "--input", str(file), "--out", folder]), 1)
            self.assertEqual((root / REPORT).read_text(), result)

    def test_cli_duplicate_keys_and_malformed_bytes_or_input(self):
        with TemporaryDirectory() as folder:
            file = Path(folder) / "in.json"
            panel = materialize(fixture(1))
            panel["steps"][0]["body_b64"] = "bad base64"
            for text in ('{"duplicate":1,"duplicate":2}', json.dumps(panel), "[", "null"):
                file.write_text(text)
                with redirect_stderr(StringIO()):
                    self.assertEqual(main(["http", "revalidate", "--input", str(file), "--out", folder]), 1)
                self.assertFalse((Path(folder) / REPORT).exists())

    def test_exact_selectors_and_limits(self):
        self.assertEqual(len(CASES), 52)
        self.assertEqual(CASES["all"], tuple(range(1, 27)))
        self.assertEqual(CASES["C015.01"], (1, 2))
        for n in range(2, 26):
            self.assertEqual(CASES[f"C015.{n:02}"], (n+1,))
        with TemporaryDirectory() as folder:
            for name in ("All", "P015.27", "C015.26", "P015.00", "P015.1", "C015.00"):
                with self.assertRaises(SystemExit), redirect_stderr(StringIO()):
                    main(["http", "revalidate", "--case", name, "--out", folder])
            self.assertEqual(list(Path(folder).iterdir()), [])
            with redirect_stdout(StringIO()):
                self.assertEqual(main(["http", "revalidate", "--case", "C015.01", "--out", folder]), 0)
            self.assertEqual(sorted(p.parent.name for p in Path(folder).rglob(REPORT)),
                             ["P015.01", "P015.02"])

    def test_cli_diagnostics_match_supplied_input(self):
        panel = materialize(fixture(26))
        with TemporaryDirectory() as folder:
            source = Path(folder) / "input.json"
            source.write_text(json.dumps(panel))
            with redirect_stdout(StringIO()):
                self.assertEqual(main(["http", "revalidate", "--input", str(source),
                                       "--out", folder]), 0)
            result = json.loads((Path(folder) / REPORT).read_text())
            self.assertEqual(result, revalidate(panel))
            self.assertEqual(list(result["stale_by_source"]), ["ferry"])
            self.assertNotIn("body_b64", json.dumps(result))

    def test_diagnostics_require_evidence_even_with_correct_totals(self):
        for n in range(22, 27):
            decision = revalidate(materialize(fixture(n)))
            with self.subTest(n=n), self.assertRaises(AssertionError):
                if n == 22:
                    decision["checks"].append(deepcopy(decision["checks"][-1]))
                if n == 23:
                    decision["representations"][0]["versions"][1].pop("first_seen")
                if n == 24:
                    decision["checks"][1].pop("estimated_avoided_body_bytes")
                if n == 25:
                    decision["checks"][1]["accepted"]["etag"] = '"different"'
                if n == 26:
                    stale = decision["stale_by_source"]
                    stale["harbour"] = stale.pop("ferry")
                verify(n, decision)
