from datetime import UTC, datetime
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from frontier import Frontier
from frontier.cli import REPORT
from frontier.tests.test_model import JOB
from frontier.tests.test_leases import RESULT
from scripts.compare_runs import compare


class Command(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.db = self.root / "private-marker.sqlite"
        self.source = self.root / "private-marker.json"

    def call(self, *args, code=0):
        entry = Path(__file__).resolve().parents[2] / "tenderctl"
        result = subprocess.run([sys.executable, "-B", str(entry), "frontier", "claim", *args],
                                cwd=self.root, text=True, capture_output=True, timeout=30)
        self.assertEqual(result.returncode, code, result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assertNotIn("private-marker", result.stdout + result.stderr)
        return result

    def operate(self, folder, code=0, **request):
        self.source.write_text(json.dumps(request))
        result = self.call("--db", self.db, "--input", self.source, "--out", folder, code=code)
        if code == 0:
            receipt = self.root / folder / REPORT
            self.assertEqual(receipt.stat().st_mode & 0o777, 0o600)
            data = json.loads(receipt.read_text())
            self.assertEqual(data["op"], request["op"])
            for item in data["result"] if request["op"] == "claim" else []:
                self.assertNotIn(item["token"], result.stdout + result.stderr)
            return data["result"]

    def test_originals_and_pockets_match_without_extra_selectors(self):
        for n in range(1, 27):
            self.call("--case", f"P011.{n:02}")
        for n in range(1, 26):
            self.call("--case", f"C011.{n:02}", "--out", "paired")
        self.call("--case", "all", "--out", "all")
        original = self.root / "evidence/frontier-claim"
        paired = self.root / "paired"
        self.assertEqual(len(list(paired.glob("P*/" + REPORT))), 26)
        result = compare(original, paired, "C011", 11)
        self.assertEqual(result["matched_cases"], 26)
        self.assertEqual(compare(original, self.root / "all", "C011", 11), result)
        old = sha256()
        for n in range(1, 22):
            case = f"P011.{n:02}"
            old.update(case.encode() + bytes.fromhex(result["files"][case]["sha256"]))
        self.assertEqual(old.hexdigest(), "36b5b644d6de98629d00231de8afff70f6f8e194d598ea8059cbf9935adf8b9c")
        for selector in ("C011.26", "P011.27", "P010.01"):
            self.call("--case", selector, code=2)
        self.call("--case", "P011.01", "--db", "bad", code=2)
        self.call("--input", "bad", code=2)

    def test_starvation_alerts_on_a_persisted_queue(self):
        queue = Frontier(self.db, clock=lambda: datetime(2000, 1, 1, tzinfo=UTC))
        queue.enqueue(dict(JOB, target="private-marker", window="2000-01-01T00:00:00Z",
                           expires="2100-01-01T00:00:00Z"))
        alert, = self.operate("alert", op="starvation_alerts", bound_seconds=60)
        self.assertEqual(set(alert), {"queue_class", "oldest_wait_us"})
        self.assertEqual(alert["queue_class"], "detail")
        self.assertGreater(alert["oldest_wait_us"], 60_000_000)
        for fields in ({}, dict(bound_seconds=True), dict(bound_seconds=1, worker="private-marker")):
            self.operate("bad", code=1, op="starvation_alerts", **fields)
            self.assertFalse((self.root / "bad" / REPORT).exists())

    def test_approved_retry_pause_counts_and_material_across_processes(self):
        job = dict(JOB, window="2000-01-01T00:00:00Z", expires="2100-01-01T00:00:00Z")
        item = self.operate("enqueue", op="enqueue", job=job)["job"]
        key, source = item["key"], item["source_key"]
        args = dict(op="claim", worker="reader", pool="detail")
        lease, = self.operate("first", **args)
        self.operate("fail", op="fail", key=key, worker="reader", token=lease["token"], reason="offline")
        pause = self.operate("pause", op="pause", source_key=source)
        self.assertEqual(self.operate("pauses", op="pauses"), [pause])
        replay = self.operate("replay", op="replay", key=key, attempt=1, approval="P2")
        self.assertEqual(self.operate("history", op="replays", key=key), [replay["intent"]])
        self.assertEqual(self.operate("depth", op="depth", source_key=source)["detail"], 1)
        self.assertEqual(self.operate("blocked", **args), [])
        self.operate("resume", op="resume", source_key=source)
        retry, = self.operate("grant", **args)
        self.assertEqual(retry["replay"], replay["intent"])
        auth = dict(key=key, worker="reader", token=retry["token"])
        for content in ("@", "private-marker", 1, None, ""):
            self.operate("bad", code=1, op="stage", content_b64=content, **auth)
            self.assertFalse((self.root / "bad" / REPORT).exists())
        staged = self.operate("stage", op="stage", content_b64="YWJj", **auth)
        self.assertEqual(self.operate("staged", op="staged", key=key), staged)
        self.assertEqual(staged["size"], 3)
        self.assertEqual(self.operate("early", op="drain")["leased"], 1)
        self.operate("publish", op="publish", digest=staged["digest"], **auth)
        row, = self.operate("published", op="revisions")
        self.assertEqual(row["digest"], staged["digest"])
        self.assertTrue(self.operate("drain", op="drain", source_key=source)["drained"])
        self.operate("null", code=1, op="drain", source_key=None)

    def test_state_round_trip_across_processes(self):
        job = dict(JOB, window="2000-01-01T00:00:00Z", expires="2100-01-01T00:00:00Z")
        key = self.operate("first", op="enqueue", job=job)["job"]["key"]
        self.assertFalse(self.operate("again", op="enqueue", job=job)["inserted"])
        args = dict(op="claim", worker="reader", pool="detail")
        lease, = self.operate("lease", **args)
        auth = dict(worker="reader", key=key, token=lease["token"])
        self.operate("renew", op="renew", seconds=120, **auth)
        self.operate("failure", op="fail", reason="timeout", **auth)
        self.operate("lease", code=1, **args)
        new, = self.operate("new", **args)
        self.operate("stale", code=1, op="finish", evidence=RESULT, **auth)
        self.assertFalse((self.root / "stale" / REPORT).exists())
        auth["token"] = new["token"]
        self.assertEqual(self.operate("finish", op="finish", evidence=RESULT, **auth), RESULT)
        attempts = self.operate("attempts", op="history", key=key)
        self.assertEqual([a["outcome"] for a in attempts], ["failed", "completed"])
        self.assertEqual(len(attempts[0]["renewals"]), 1)
        row, = self.operate("rows", op="snapshot")
        self.assertEqual(row["result"], RESULT)
        self.assertEqual(self.operate("after", **args), [])

    def test_private_failure_and_duplicate_fields(self):
        for text in ('{"op":"snapshot","op":"snapshot"}', '{"op":"_transaction"}',
                     '{"op":"snapshot","private-marker":1}', '{"op":[]}', 'null', '{'):
            self.source.write_text(text)
            self.call("--db", self.db, "--input", self.source, "--out", "bad", code=1)
            self.assertFalse((self.root / "bad" / REPORT).exists())
        self.operate("bad", code=1, op="enqueue", job=dict(JOB, target="private-marker?key=bad"))
        self.assertFalse((self.root / "bad" / REPORT).exists())
        self.source.write_text('{"op":"snapshot"}')
        self.call("--db", self.source, "--input", self.source, code=1)
        self.assertEqual(self.source.read_text(), '{"op":"snapshot"}')

    def test_terminal_outcome_across_processes(self):
        job = dict(JOB, window="2000-01-01T00:00:00Z", expires="2100-01-01T00:00:00Z")
        key = self.operate("submit", op="enqueue", job=job)["job"]["key"]
        claim = dict(op="claim", worker="reader", pool="detail")
        lease, = self.operate("grant", **claim)
        request = dict(op="terminate", key=key, worker="reader", token=lease["token"])
        for fields in ({}, dict(reason="timeout"), dict(reason="unavailable", evidence=RESULT)):
            self.operate("bad", code=1, **request, **fields)
            self.assertFalse((self.root / "bad" / REPORT).exists())
        answer = self.operate("close", **request, reason="unavailable")
        self.assertEqual(answer, dict(attempt=1, state="terminal", reason="unavailable"))
        row, = self.operate("rows", op="snapshot")
        self.assertEqual((row["state"], row["reason"], row["result"]), ("terminal", "unavailable", None))
        attempt, = self.operate("history", op="history", key=key)
        self.assertEqual((attempt["outcome"], attempt["reason"]), ("terminal", "unavailable"))
        self.assertEqual(self.operate("retry", **claim), [])
