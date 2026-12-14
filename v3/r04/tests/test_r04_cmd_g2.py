"""R04 group check R04-2: a missing component is reported safely and leaves other commands unchanged."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from v3.r04 import cmd_compat, cmd_controls, cmd_probe


class TestGroupR04_2(unittest.TestCase):
    """R04-2: one routed tool is missing; its error is path-free and a sibling command still matches."""

    def test_group_scenario(self):
        legacy = cmd_compat.load_legacy()
        with tempfile.TemporaryDirectory(prefix="r04dep-") as temp:
            out = Path(temp) / "ocr"
            code, stderr = cmd_controls.missing_dependency("ocr recognise", ["--case", "P053.01", "--out", str(out)],
                                                           "ocr.cli")
            self.assertEqual(code, 3)
            self.assertIn("missing-dependency", stderr)
            self.assertEqual(cmd_probe.leaks(stderr, temp), [])
            self.assertFalse(out.exists())
            # A missing module inside a command (not only at the route) is reported the same way.
            code, stderr = cmd_controls.missing_dependency("pdftext extract-page",
                                                           ["--case", "P052.01", "--out", str(out)], "pdftext.proofs")
            self.assertEqual((code, cmd_probe.leaks(stderr, temp)), (3, []))
            self.assertFalse(out.exists())
        # What a caller sees from the real script: one stable line, exit 3, no traceback or local path.
        with tempfile.TemporaryDirectory(prefix="r04dep-") as temp:
            code = ("import runpy, sys\nsys.modules['ocr.cli'] = None\n"
                    f"sys.argv = ['tenderctl', 'ocr', 'recognise', '--case', 'P053.01', '--out', {temp + '/o'!r}]\n"
                    "runpy.run_path('tenderctl', run_name='__main__')\n")
            run = subprocess.run([sys.executable, "-B", "-c", code], cwd=cmd_probe.ROOT, capture_output=True, text=True)
            self.assertEqual((run.returncode, run.stdout), (3, ""))
            self.assertEqual(run.stderr, "tenderctl: a required component is unavailable [missing-dependency: ocr]\n")
            self.assertFalse(Path(temp, "o").exists())
        # Unaffected sibling commands: same exit code and report fields as the base snapshot, twice.
        for _replay in range(2):
            self.assertEqual(cmd_compat.compare("C052", "pdftext extract-page", 2, legacy, ["case_01"]), [])
            self.assertEqual(cmd_compat.compare("C054", "tables build-table", 5, legacy, ["case_01"]), [])


if __name__ == "__main__":
    unittest.main()
