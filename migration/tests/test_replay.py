"""CLI, immutable publication, independent controls and deterministic receipts."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
import csv
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from migration import reconcile
from migration.cli import CASES, LIMIT, main
from migration.fixtures import fixture
from migration.proofs import corrupt, prove, verify
from migration.report import CSV, RECEIPT, digest


class ReplayTests(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.input = self.root / "input.json"
        self.out = self.root / "report"

    def run_cli(self, *args):
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            return main(["migration", "reconcile", *args, "--out", str(self.out)])

    def test_originals_and_controls(self):
        digests = set()
        for number in range(1, 27):
            with self.subTest(number=number):
                report = prove(number)
                self.assertEqual(report["case"], f"P020.{number:02}")
                self.assertEqual(report["pocket"], f"C020.{number - (number > 4):02}")
                self.assertEqual(report["replay"], "pass")
                self.assertEqual(report["result"], "pass")
                digests.add(report["input_sha256"])
                panel = report["fixture"]
                pristine = deepcopy(report)
                mutant, description = corrupt(number, panel, report["decision"])
                self.assertEqual(report, pristine)
                self.assertEqual(report["mutation_detected"], description)
                with self.assertRaises(AssertionError):
                    verify(number, mutant)
        self.assertEqual(len(digests), 26)
        with patch("migration.proofs.corrupt", side_effect=lambda n, panel, decision: (decision, "unchanged")):
            with self.assertRaises(AssertionError):
                prove(15)

    def test_paired_and_all(self):
        self.assertEqual([i for n in range(1, 26) for i in CASES[f"C020.{n:02}"]], list(range(1, 27)))
        self.assertEqual(self.run_cli("--case", "C020.04"), 0)
        self.assertEqual({p.name for p in self.out.iterdir()}, {"P020.04", "P020.05"})
        self.assertEqual(self.run_cli("--case", "all"), 0)
        for n in range(1, 27):
            directory = self.out / f"P020.{n:02}"
            self.assertEqual({p.name for p in directory.iterdir()}, {CSV, RECEIPT})
            table = directory / CSV
            receipt = json.loads((directory / RECEIPT).read_bytes())
            self.assertEqual(receipt["csv_sha256"], sha256(table.read_bytes()).hexdigest())
            self.assertEqual(receipt["input_sha256"], digest(receipt["fixture"]))
            self.assertEqual(table.stat().st_mode & 0o777, 0o600)
        with self.assertRaises(SystemExit):
            self.run_cli("--case", "C020.26")

    def test_caller_input_and_csv(self):
        panel = fixture(15)
        panel["new"]["notices"][1]["reference"] = "=3+9"
        self.input.write_text(json.dumps(panel))
        args = ("--input", str(self.input))
        self.assertEqual(self.run_cli(*args), 0)
        self.assertEqual(self.run_cli(*args), 0)
        receipt = json.loads((self.out / RECEIPT).read_bytes())
        self.assertNotIn("fixture", receipt)
        self.assertEqual(receipt["decision"], reconcile(panel))
        with (self.out / CSV).open(encoding="utf-8", newline="") as handle:
            table = list(csv.DictReader(handle))
        item = next(row for row in table if row["status"] == "new_only")
        self.assertEqual(item["reference"], "'=3+9")
        self.assertEqual(json.loads(item["detail_json"])["reference"], "=3+9")
        self.assertEqual(next(r for r in table if r["section"] == "continuity")["verified"], "1")
        (self.out / CSV).write_text("altered")
        self.assertEqual(self.run_cli(*args), 1)
        self.assertEqual((self.out / CSV).read_text(), "altered")

    def test_private_input_rejections(self):
        for data in ('{"x":1,"x":2}', '{"old": []}', '[]',
                     json.dumps(fixture(15)).replace('"buyer":', '"buyer":"a","buyer":', 1)):
            self.input.write_text(data)
            self.assertEqual(self.run_cli("--input", str(self.input)), 1)
            self.assertFalse(self.out.exists())
        with self.input.open("wb") as handle:
            handle.truncate(LIMIT + 1)
        self.assertEqual(self.run_cli("--input", str(self.input)), 1)
        self.input.write_text(json.dumps(fixture(15)))
        self.out.symlink_to(self.root)
        self.assertEqual(self.run_cli("--input", str(self.input)), 1)
        self.assertFalse((self.root / CSV).exists())
