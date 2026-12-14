"""R04 group check R04-2: a missing component is reported safely and leaves other commands unchanged."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from v3.r04 import cmd_compat, cmd_controls, cmd_probe

SIBLING = "tables build-table"
MESSAGE = "tenderctl: a required component is unavailable [missing-dependency: ocr]\n"


class TestGroupR04_2(unittest.TestCase):
    """R04-2: one routed tool is missing; its error is path-free and a sibling command still matches."""

    def setUp(self):
        self.base = cmd_compat.load_legacy()["commands"][SIBLING]["outcomes"]["case_01"]
        self.assertEqual(self.base["exit"], 0)

    def test_group_scenario(self):
        with tempfile.TemporaryDirectory(prefix="r04dep-") as temp:
            out, sibling = Path(temp) / "ocr", Path(temp) / "tables"
            # Same missing-module state: the failing route, then the unrelated sibling through the dispatcher.
            (code, stderr), (scode, sstderr) = cmd_controls.missing_dependency(
                "ocr.cli", ("ocr recognise", ["--case", "P053.01", "--out", str(out)]),
                (SIBLING, ["--case", "P054.01", "--out", str(sibling)]))
            self.assertEqual(code, 3)
            self.assertIn("missing-dependency", stderr)
            self.assertEqual(cmd_probe.leaks(stderr, temp), [])
            self.assertFalse(out.exists())
            self.assertEqual((scode, sstderr), (0, ""))
            self.assertEqual(cmd_compat.report_digests(sibling), self.base["reports"])
            # A missing module inside a command (not only at the route) is reported the same way.
            [(code, stderr)] = cmd_controls.missing_dependency(
                "pdftext.proofs", ("pdftext extract-page", ["--case", "P052.01", "--out", str(out)]))
            self.assertEqual((code, cmd_probe.leaks(stderr, temp)), (3, []))
            self.assertFalse(out.exists())
        # What a caller sees from the real script: one stable line, exit 3, no traceback or local path;
        # the sibling run as the script in the same missing-module state still gives its base report.
        with tempfile.TemporaryDirectory(prefix="r04dep-") as temp:
            failed = self.script(["ocr", "recognise", "--case", "P053.01", "--out", temp + "/o"])
            self.assertEqual((failed.returncode, failed.stdout, failed.stderr), (3, "", MESSAGE))
            self.assertFalse(Path(temp, "o").exists())
            sibling = self.script([*SIBLING.split(), "--case", "P054.01", "--out", temp + "/t"])
            self.assertEqual((sibling.returncode, sibling.stderr), (0, ""))
            self.assertEqual(cmd_compat.report_digests(Path(temp, "t")), self.base["reports"])
        # Unaffected sibling commands without the patch: same exit code and report fields as the base, twice.
        legacy = cmd_compat.load_legacy()
        for _replay in range(2):
            self.assertEqual(cmd_compat.compare("C052", "pdftext extract-page", 2, legacy, ["case_01"]), [])
            self.assertEqual(cmd_compat.compare("C054", SIBLING, 5, legacy, ["case_01"]), [])

    @staticmethod
    def script(argv):
        code = ("import runpy, sys\nsys.modules['ocr.cli'] = None\n"
                f"sys.argv = ['tenderctl', *{json.dumps(argv)}]\n"
                "runpy.run_path('tenderctl', run_name='__main__')\n")
        return subprocess.run([sys.executable, "-B", "-c", code], cwd=cmd_probe.ROOT, capture_output=True, text=True)


if __name__ == "__main__":
    unittest.main()
