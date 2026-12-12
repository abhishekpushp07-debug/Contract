from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from district.cli import LIMIT, REPORT, main
from district.fixtures import fixture


class PrivateOutput(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = self.root / "panel.json"
        self.source.write_text(json.dumps(fixture(3)), encoding="utf-8")

    def command(self, *args):
        log = StringIO()
        with redirect_stderr(log), redirect_stdout(log):
            status = main(["district", "inspect", *map(str, args)])
        self.assertNotIn("valley", log.getvalue())
        self.assertNotIn(str(self.root), log.getvalue())
        return status

    def test_private_output_does_not_overwrite(self):
        out = self.root / "result"
        report = out / REPORT
        self.assertEqual(self.command("--input", self.source, "--out", out), 0)
        data = report.read_bytes()
        self.assertEqual(len(json.loads(data)["archive"]["items"]), 2)
        self.assertNotIn(b"body_b64", data)
        self.assertEqual(report.stat().st_mode & 0o777, 0o600)
        self.assertEqual(out.stat().st_mode & 0o777, 0o700)
        self.assertEqual(self.command("--input", self.source, "--out", out), 1)
        self.assertEqual(report.read_bytes(), data)
        self.assertEqual(list(out.iterdir()), [report])

    def test_no_symlinks_or_pipes(self):
        redirect = self.root / "alias"
        redirect.symlink_to(self.root)
        self.assertEqual(self.command("--input", self.source, "--out", redirect / "sub"), 1)
        self.assertEqual(self.command("--input", redirect / self.source.name, "--out", self.root), 1)
        link = self.root / "link"
        link.symlink_to(self.source)
        self.assertEqual(self.command("--input", link, "--out", self.root), 1)
        fifo = self.root / "pipe"
        os.mkfifo(fifo)
        self.assertEqual(self.command("--input", fifo, "--out", self.root), 1)
        self.assertFalse((self.root / REPORT).exists())

    def test_invalid_json_and_bad_binding(self):
        bad = fixture(3)
        bad["pages"][0]["request"]["selector"] = "other"
        for data in (b'{"pages":[],"pages":[]}', b'{"pages":NaN}', b' ' * (LIMIT + 1),
                     b'\xff', json.dumps(bad).encode()):
            self.source.write_bytes(data)
            self.assertEqual(self.command("--input", self.source, "--out", self.root), 1)
            self.assertFalse((self.root / REPORT).exists())

    def test_every_case_and_pocket_alias(self):
        together = self.root / "all"
        self.assertEqual(self.command("--case", "all", "--out", together), 0)
        self.assertEqual(sorted(p.name for p in together.iterdir()), [f"P026.{n:02}" for n in range(1, 27)])
        for n in range(1, 26):
            pocket = f"C026.{n:02}"
            self.assertEqual(self.command("--case", pocket, "--out", self.root), 0)
        for n in range(1, 27):
            case = f"P026.{n:02}"
            self.assertEqual((self.root / case / REPORT).read_bytes(), (together / case / REPORT).read_bytes())
        for case in ("P026.27", "C026.26"):
            with self.assertRaises(SystemExit):
                self.command("--case", case)

    def test_caller_table_input(self):
        out = self.root / "files"
        self.source.write_text(json.dumps(fixture(20)), encoding="utf-8")
        self.assertEqual(self.command("--input", self.source, "--out", out), 0)
        result = (out / REPORT).read_bytes()
        self.assertNotIn(b"body_b64", result)
        self.assertIn(b"04/26", result)
        self.assertEqual(json.loads(result)["boards"][0]["status"], "parsed")
