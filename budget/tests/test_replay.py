from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from budget.cli import CASES, main
from budget.fixtures import fixture
from budget.proofs import prove, verify_trace
from scripts.check_replays import GROUPS, verify


class ReplayTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name)

    def run_cli(self, *args, success=True):
        log = io.StringIO()
        with redirect_stderr(log), redirect_stdout(log):
            result = main(["budget", "admit", *map(str, args)])
        self.assertEqual(result, 0 if success else 1, log.getvalue())
        return log.getvalue()

    def test_replay_mapping_hash_and_sidecar_corruption(self):
        self.assertEqual(CASES["C013.10"], (10, 11))
        self.assertEqual(CASES["C013.25"], (26,))
        self.run_cli("--case", "all", "--out", self.out)
        phase, _, pair, count, baseline = next(g for g in GROUPS if g[0] == "C013")
        verify(self.out, phase, pair, count, baseline)
        for i in range(1, 27):
            folder = self.out / f"P013.{i:02}"
            report = json.loads((folder / "budget-decision.json").read_bytes())
            verify_trace(folder, report)
        ledger = folder / "dispatch-ledger.jsonl"
        ledger.write_bytes(ledger.read_bytes() + b"{}\n")
        with self.assertRaises(ValueError):
            verify_trace(folder, report)
        with self.assertRaises(ValueError):
            verify(self.out, phase, pair, count, baseline)

    def test_concurrent_replay_is_stable(self):
        for n in (10, 11, 24):
            self.assertEqual(prove(n), prove(n))

    def submit(self, label, request, success=True):
        source = self.out / "input"
        source.write_text(request if isinstance(request, str) else json.dumps(request))
        folder = self.out / label
        log = self.run_cli("--input", source, "--db", self.out / "shared.sqlite",
                           "--out", folder, success=success)
        if success:
            decision = json.loads((folder / "budget-decision.json").read_bytes())
            data = (folder / "dispatch-ledger.jsonl").read_bytes()
            self.assertEqual(sha256(data).hexdigest(), decision["ledger_sha256"])
            if isinstance(decision["result"], dict) and "token" in decision["result"]:
                token = decision["result"]["token"]
                self.assertNotIn(token, log)
                self.assertNotIn(token.encode(), data)
                self.assertNotIn(token.encode(), (self.out / "shared.sqlite").read_bytes())
            return decision["result"]

    def test_cli_two_worker_pools_and_private_receipts(self):
        panel = fixture(18)
        self.submit("init", dict(op="init", plan=panel["plan"]))
        requests = [{k: v for k, v in s.items() if k != "at"} for s in panel["steps"]]
        active = self.submit("one", requests[0])
        self.assertEqual(active["state"], "active")
        self.submit("one", requests[1], success=False)
        self.assertEqual(self.submit("two", requests[1])["reason"], "concurrent")
        self.submit("done", dict(op="finish", worker=active["worker"], token=active["token"], actual_bytes=1))
        self.assertEqual(self.submit("retry", requests[1])["state"], "active")
        self.assertEqual(self.submit("summary", dict(op="summary"))["suppressed"], 1)
        self.assertEqual(len(self.submit("audit", dict(op="ledger"))), 5)

    def test_reject_unexpected_input(self):
        self.submit("duplicate", '{"op":"init","op":"summary"}', success=False)
        self.submit("blank", '{"op":"init","plan":null}', success=False)
        self.submit("oversized", " " * 524289, success=False)
        self.submit("invalid", dict(op="summary", clock=0), success=False)

    def test_failed_receipt_write_spends_nothing_and_preserves_hold(self):
        from unittest.mock import patch

        panel = fixture(18)
        self.submit("init", dict(op="init", plan=panel["plan"]))
        requests = [{k: v for k, v in step.items() if k != "at"} for step in panel["steps"]]
        with patch("budget.cli.write_report", side_effect=OSError("disk full")):
            self.submit("failed", requests[0], success=False)
        self.assertEqual(len(self.submit("events", dict(op="ledger"))), 1)
        held = self.submit("hold", dict(requests[1], op="reserve", seconds=30))
        start = dict(op="start", worker=held["worker"], token=held["token"])
        with patch("budget.cli.write_report", side_effect=OSError("disk full")):
            self.submit("start-failed", start, success=False)
        self.assertEqual(self.submit("check", dict(start, op="recover"))["state"], "held")
        active = self.submit("start", start)
        self.assertEqual(active["state"], "active")
        self.submit("stale", dict(start, op="recover"), success=False)
        self.assertFalse((self.out / "start" / ".pending").exists())

    def test_exit_after_commit_preserves_credential_without_reissuing(self):
        import subprocess
        import sys

        panel = fixture(18)
        self.submit("init", dict(op="init", plan=panel["plan"]))
        requests = [{k: v for k, v in step.items() if k != "at"} for step in panel["steps"]]
        source = self.out / "transfer"
        source.write_text(json.dumps(requests[0]))
        folder = self.out / "interrupted"
        # Kill a real worker after commit and before publication.
        code = ("import os,sys,budget.cli as cli\n"
                "cli._publish = lambda *args: os._exit(75)\n"
                "sys.exit(cli.main(sys.argv[1:]))")
        proc = subprocess.run([sys.executable, "-B", "-c", code, "budget", "admit",
                               "--input", source, "--db", self.out / "shared.sqlite", "--out", folder],
                              capture_output=True, cwd=Path(__file__).resolve().parents[2])
        self.assertEqual(proc.returncode, 75)
        self.assertFalse((folder / "budget-decision.json").exists())
        staged = folder / ".pending" / "budget-decision.json"
        self.assertEqual(staged.stat().st_mode & 0o777, 0o600)
        self.assertEqual(staged.parent.stat().st_mode & 0o777, 0o700)
        result = json.loads(staged.read_bytes())["result"]
        self.assertNotIn(result["token"].encode(), proc.stdout + proc.stderr)
        self.assertNotIn(result["token"].encode(), (staged.parent / "dispatch-ledger.jsonl").read_bytes())
        check = dict(op="recover", worker=result["worker"], token=result["token"])
        self.submit("wrong", dict(check, worker="other"), success=False)
        self.assertEqual(self.submit("blocked", requests[1])["reason"], "concurrent")
        recovered = self.submit("recovered", check)
        self.assertFalse(recovered["dispatch"])
        self.assertNotIn("token", recovered)
        self.assertEqual(recovered["state"], "active")
        self.assertEqual(self.submit("again", check), recovered)
        self.submit("closed", dict(check, op="finish", actual_bytes=0, outcome="failed"))
        self.submit("stale", check, success=False)
        self.submit("reused", requests[0], success=False)
        self.assertEqual(self.submit("next", requests[1])["remaining"], 198)
