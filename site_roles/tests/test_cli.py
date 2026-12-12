"""Run proof, JSON and file-safety checks through the command entry point."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from site_roles.cli import CASES, REPORT, main
from site_roles.fixtures import fixture, panel, unit
from site_roles.proofs import prove
from site_roles import resolve


class ProofTests(TestCase):
    def test_all_original_checks(self):
        self.assertEqual(CASES["all"], tuple(range(1, 27)))
        for i in range(1, 27):
            with self.subTest(example=i):
                result = prove(i)
                self.assertEqual(result["case"], f"P039.{i:02}")
                self.assertEqual(result["pocket"], f"C039.{i-int(i > 13):02}")
                self.assertIn(i, CASES[result["pocket"]])
                self.assertEqual(CASES[result["case"]], (i,))
                self.assertEqual(result["replay"], "pass")
                self.assertTrue(result["mutation_detected"])
                data = json.dumps(result["fixture"], sort_keys=True, ensure_ascii=False, allow_nan=False)
                self.assertEqual(sha256(data.encode()).hexdigest(), result["input_sha256"])

    def test_input_and_candidate_limits(self):
        data = fixture(3)
        data["directory"]["source"] = "x" * (4 * 1024 * 1024)
        with self.assertRaises(ValueError):
            resolve(data)
        data = fixture(9)
        data["features"] *= 33
        with self.assertRaises(ValueError):
            resolve(data)
        data = panel(*(unit(str(i), sites=["Delhi", "Motihari", "Bihar"]) for i in range(180)))
        with self.assertRaisesRegex(ValueError, "Too many location assertions"):
            resolve(data)

    def test_untrusted_control_values(self):
        data = fixture(15)
        for bad in (dict(approved=1), dict(start="20260101"), dict(code=""), dict(script="yes")):
            offered = dict(data, lgd=[dict(data["lgd"][0], **bad)])
            with self.assertRaises(ValueError):
                resolve(offered)
        data = fixture(7)
        data["features"][0]["verified"] = "yes"
        with self.assertRaises(ValueError):
            resolve(data)


class CliTests(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(redirect_stdout(StringIO()))
        self.enterContext(redirect_stderr(StringIO()))
        self.path = self.root / "in.json"
        self.dest = self.root / "private"
        self.path.write_text(json.dumps(fixture(13)), encoding="utf-8")
        self.args = ["worksites", "resolve", "--out", str(self.dest)]

    def invoke(self):
        return main(self.args + ["--input", str(self.path)])

    def test_non_overwrite_including_competing_calls(self):
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: self.invoke(), range(2)))
        self.assertEqual(sorted(results), [0, 1])
        report = self.dest / REPORT
        self.assertEqual(report.stat().st_mode & 0o777, 0o600)
        current = report.read_bytes()
        self.assertEqual(json.loads(current)["assertions"][0]["raw"], "दरभंगा")
        self.path.write_text(json.dumps(fixture(25)), encoding="utf-8")
        self.assertEqual(self.invoke(), 1)
        self.assertEqual(current, report.read_bytes())

    def test_bad_json_and_symlinks(self):
        link = self.root / "link.json"
        link.symlink_to(self.path)
        self.assertEqual(main(self.args + ["--input", str(link)]), 1)
        self.dest.symlink_to(self.root, target_is_directory=True)
        self.assertEqual(self.invoke(), 1)
        self.dest.unlink()
        for body in (b'{"x":1,"x":2}', b'{}', b'\xff', b" " * (4 * 1024 * 1024 + 1)):
            self.path.write_bytes(body)
            self.assertEqual(self.invoke(), 1)
        self.assertFalse(self.dest.exists())

    def test_pair(self):
        self.assertEqual(main(self.args + ["--case", "C039.13"]), 0)
        self.assertEqual(sorted(p.name for p in self.dest.iterdir()), ["P039.13", "P039.14"])
        self.assertEqual(main(self.args + ["--case", "P039.13"]), 1)
