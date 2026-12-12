from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from cadence.cli import CASES, main
from cadence.exit_check import scenario
from cadence.trace import RECEIPT, TRACE, encode
from scripts.check_replays import GROUPS, verify


class Command(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.out = self.root / "run"
        self.source = self.root / "request.json"

    def run_cli(self, *args):
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            return main(["schedule", "simulate", *map(str, args), "--out", str(self.out)])

    def test_public_route_and_paired_selector(self):
        command = [sys.executable, "-B", "tenderctl", "schedule", "simulate", "--case", "C012.15",
                   "--out", str(self.out)]
        subprocess.run(command, capture_output=True, check=True)
        self.assertEqual(sorted(p.name for p in self.out.iterdir()), ["P012.15", "P012.16"])
        self.assertEqual([n for i in range(1, 26) for n in CASES[f"C012.{i:02}"]], list(range(1, 27)))
        self.assertEqual(CASES["all"], tuple(range(1, 27)))
        self.assertNotIn("C012.26", CASES)

    def test_complete_replay_and_trace_verifier(self):
        self.assertEqual(self.run_cli("--case", "all"), 0)
        phase, _, paired, count, digest = next(g for g in GROUPS if g[0] == "C012")
        args = self.out, phase, paired, count, digest
        verify(*args)
        for n in range(1, 27):
            folder = self.out / f"P012.{n:02}"
            record = json.loads((folder / RECEIPT).read_bytes())
            raw = (folder / TRACE).read_bytes()
            events = [json.loads(row) for row in raw.splitlines()]
            self.assertEqual(events[0], dict(event="request", **record["fixture"]))
            self.assertEqual(events[1], dict(event="observation", **record["decision"]))
            self.assertEqual(events[2]["expected"], record["decision"]["result"])
            self.assertEqual(events[2]["mutation_detected"], record["mutation_detected"])
            self.assertEqual(events[2]["case"], f"P012.{n:02}")
            self.assertEqual(len(events), 4 if n == 26 else 3)
            if n == 26:
                self.assertEqual(events[3], dict(event="phase_check", **record["phase_check"]))
                self.assertEqual(events[3]["result"], "pass")

        trace = self.out / "P012.02" / TRACE
        good = trace.read_bytes()
        trace.write_bytes(good + b" ")
        with self.assertRaisesRegex(ValueError, "cadence trace"):
            verify(*args)
        self.assertEqual(self.run_cli("--case", "P012.02"), 1)
        self.assertEqual(trace.read_bytes(), good + b" ")
        trace.unlink()
        with self.assertRaisesRegex(ValueError, "cadence trace"):
            verify(*args)
        self.source.write_bytes(good)
        trace.symlink_to(self.source)
        with self.assertRaisesRegex(ValueError, "cadence trace"):
            verify(*args)

    def test_private_scenario_and_immutable_pair(self):
        request = scenario()
        self.source.write_bytes(encode(request))
        for _ in range(2):
            self.assertEqual(self.run_cli("--input", self.source), 0)
        record = json.loads((self.out / RECEIPT).read_bytes())
        self.assertEqual(record["kind"], "simulation")
        self.assertNotIn("case", record)
        self.assertEqual(record["trace_sha256"], sha256((self.out / TRACE).read_bytes()).hexdigest())
        self.assertEqual(len(record["decision"]["result"]["checks"]), 4)
        request["inputs"]["interval_minutes"] = 20
        self.source.write_bytes(encode(request))
        self.assertEqual(self.run_cli("--input", self.source), 1)
        self.assertEqual(json.loads((self.out / RECEIPT).read_bytes()), record)

    def test_bad_inputs_fail_closed(self):
        raw = encode(scenario()).decode()
        for request in ("[]", "null", raw.replace('"inputs":', '"inputs": {}, "inputs":'),
                        raw.replace("jetty", "bad id"), raw.replace('"hourly_cap": 4', '"hourly_cap": NaN')):
            self.source.write_text(request)
            self.assertEqual(self.run_cli("--input", self.source), 1)
            self.assertFalse(self.out.exists())
        self.source.write_text(raw)
        self.out.symlink_to(self.root)
        self.assertEqual(self.run_cli("--input", self.source), 1)
        self.assertFalse((self.root / TRACE).exists())
