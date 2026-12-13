import os
from pathlib import Path
from shutil import copy
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event
import unittest
from unittest.mock import patch

if __package__:
    from . import check_replays, suites
else:
    import check_replays
    import suites


class SuiteTests(unittest.TestCase):
    def test_parallel_completion_yields_input_order(self):
        second = Event()

        def work(n):
            if n == 1:
                self.assertTrue(second.wait(5))
            else:
                second.set()
            return n

        with patch.dict(os.environ, TENDER_TEST_JOBS="2"):
            self.assertEqual(list(suites.ordered(work, [1, 2])), [1, 2])

    def test_serial_and_invalid_worker_counts(self):
        seen = []
        with patch.dict(os.environ, TENDER_TEST_JOBS="1"):
            list(suites.ordered(seen.append, range(8)))
            self.assertEqual(seen, list(range(8)))
        with patch.dict(os.environ, TENDER_TEST_JOBS="3"):
            with self.assertRaisesRegex(ValueError, "TENDER_TEST_JOBS"):
                list(suites.ordered(seen.append, [9]))
        self.assertNotIn(9, seen)

    def test_discovery_isolated_and_failure_reported_even_if_last_passes(self):
        with TemporaryDirectory() as root:
            for name in ("first", "last"):
                folder = Path(root) / name
                folder.mkdir()
                (folder / "test_same.py").write_text(
                    "import sys, unittest\n"
                    "class Example(unittest.TestCase):\n"
                    "    def test_one(self):\n"
                    f"        sys.stdout.buffer.write(b'{name}\\xff')\n"
                    f"        print('message-{name}', file=sys.stderr)\n"
                    f"        self.assertEqual('{name}', 'last')\n")
            result = subprocess.run([sys.executable, "-B", suites.__file__, "first", "last"],
                                    cwd=root, capture_output=True)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, b"first\xfflast\xff")
        self.assertLess(result.stderr.index(b"message-first"), result.stderr.index(b"message-last"))
        self.assertIn(b"FAILED (failures=1)", result.stderr)
        self.assertIn(b"first failed", result.stderr)
        self.assertIn(b"OK", result.stderr)

    def test_partial_replay_stops_on_failed_selector_and_cleans_up(self):
        group = ("C001", "coverage evaluate", 10, 3, "digest")
        with patch.object(check_replays.subprocess, "run", side_effect=[
            subprocess.CompletedProcess([], 0, stderr=b"first\n"),
            subprocess.CompletedProcess([], 7, stderr=b"failure\n"),
        ]) as run:
            with self.assertRaises(subprocess.CalledProcessError) as raised:
                list(suites.ordered(check_replays.replay, [group]))
        self.assertEqual(raised.exception.returncode, 7)
        self.assertEqual(raised.exception.stderr, b"first\nfailure\n")
        calls = [call.args[0] for call in run.call_args_list]
        self.assertEqual([args[-3] for args in calls], ["P001.01", "P001.02"])
        self.assertEqual(calls[0][-1], calls[1][-1])
        self.assertFalse(Path(calls[0][-1]).exists())

    def test_cli_keeps_child_stderr_when_decisions_are_missing(self):
        with TemporaryDirectory() as root:
            scripts = Path(root) / "scripts"
            scripts.mkdir()
            copy(check_replays.__file__, scripts)
            copy(suites.__file__, scripts)
            (Path(root) / "tenderctl").write_text(
                "import sys\nsys.stderr.buffer.write(b'warning-\\xff\\n')\n")
            result = subprocess.run([sys.executable, "-B", scripts / "check_replays.py"],
                                    cwd=root, capture_output=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertTrue(result.stderr.startswith(b"warning-\xff\n"))
        self.assertIn(b"P001.01 requires one regular JSON decision", result.stderr)
        self.assertNotIn(b"Verified", result.stdout)

    def test_verification_failure_propagates(self):
        with patch.object(check_replays.subprocess, "run",
                          return_value=subprocess.CompletedProcess([], 0, stderr=b"")) as run:
            with self.assertRaisesRegex(ValueError, "P001.01"):
                list(suites.ordered(check_replays.replay, check_replays.GROUPS[:1]))
        self.assertEqual(run.call_args.args[0][-3], "all")
