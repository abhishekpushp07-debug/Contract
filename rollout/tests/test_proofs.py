from contextlib import redirect_stdout
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from rollout import rank
from rollout.cli import CASES, main
from rollout.proofs import prove, verify
from rollout.report import CSV, JSON, render
from rollout.sample import freeze


class Proofs(unittest.TestCase):
    def test_all_original_and_paired_selectors(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)

            def run(selector):
                with redirect_stdout(StringIO()):
                    self.assertEqual(main(["rollout", "rank", "--case", selector, "--out", directory]), 0)

            run("C008.01")
            self.assertEqual(sorted(p.name for p in root.iterdir()), ["P008.01", "P008.02"])
            run("all")
            self.assertEqual(len(list(root.iterdir())), 26)
            for number in range(1, 27):
                case = f"P008.{number:02}"
                pocket = f"C008.{max(1, number - 1):02}"
                with self.subTest(case=case):
                    self.assertEqual(CASES[case], (number,))
                    self.assertIn(number, CASES[pocket])
                    receipt = json.loads((root / case / JSON).read_bytes())
                    table = (root / case / CSV).read_bytes()
                    self.assertEqual((receipt["case"], receipt["pocket"]), (case, pocket))
                    self.assertEqual(receipt["csv_sha256"], sha256(table).hexdigest())
                    self.assertEqual(receipt["input_sha256"], sha256(freeze(receipt["fixture"]).encode()).hexdigest())
                    self.assertEqual(receipt["decision"], rank(receipt["fixture"]))
                    self.assertEqual(render(receipt["decision"]), table)
                    self.assertEqual((receipt["result"], receipt["replay"]), ("pass", "pass"))
                    self.assertTrue(receipt["mutation_detected"])
                    verify(number, table)
                    self.assertEqual(receipt, prove(number))
            self.assertIn("mirrored", receipt["phase_check"])

    def test_proofs_fail_without_live_negative_controls(self):
        with patch("rollout.proofs.verify"):
            for number in set(range(1, 27)) - {10, 26}:
                with self.subTest(number=number), self.assertRaisesRegex(AssertionError, "mutation"):
                    prove(number)
        for number in (10, 26):
            normal = prove(number)["decision"]
            with patch("rollout.proofs.rank", return_value=normal), self.assertRaisesRegex(AssertionError, "history"):
                prove(number)

    def test_missing_csv_row_or_wrong_fact_is_detected(self):
        data = render(prove(5)["decision"])
        with self.assertRaisesRegex(AssertionError, "document_access"):
            verify(5, data.replace(b"9/12", b"9/9"))
        with self.assertRaisesRegex(AssertionError, "row count"):
            verify(5, data.splitlines()[0])
