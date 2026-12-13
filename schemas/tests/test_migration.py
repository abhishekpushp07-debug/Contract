"""Exercise real on-disk ledgers and independent callers across releases."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from identity.cli import _write
from identity.model import encode
from revisions import Ledger
from revisions.fixtures import notice, amend
from schemas import apply_revision, read_snapshot
from schemas.cli import main, CASES, REPORT
from schemas.examples import fixture
from schemas.proofs import prove, replay


def command(steps, *targets, size=2):
    return dict(retention="approved_private", action="migrate", scopes=list(targets),
                steps=steps, batch_size=size)


class Migration(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "private.db"
        self.base = notice("Rate-123", mode="current")
        self.target = self.base["scope"]
        self.base["watches"] = [dict(scope=self.target, watcher=w, channel="push")
                                for w in ("z", "a", "a-1", "a_1", "a")]
        with Ledger(self.path) as ledger:
            self.founding = ledger.publish(self.base)

    def run_steps(self, *steps, size=2):
        return apply_revision(command(list(steps), self.target, size=size), database=self.path)

    def compare(self):
        old = read_snapshot(self.path, [self.target], reader="old")
        self.assertEqual(old, read_snapshot(self.path, [self.target], reader="new"))
        with Ledger(self.path) as ledger:
            self.assertEqual(ledger.timeline(self.target), old["events"])
            expected = ledger.audit(self.target)["deliveries"]
        self.assertEqual(expected, [{k: v for k, v in item.items() if k != "scope"}
                                    for item in old["alerts"]])
        return old

    def test_lost_progress_interruption_and_reversal(self):
        before = self.compare()
        result = self.run_steps("expand", {"batches": 1}, "cutover")
        self.assertTrue(result["blocked"])
        self.assertEqual("legacy", result["steps"][-1]["served"])
        with sqlite3.connect(self.path) as raw:
            raw.execute("DELETE FROM checkpoints")
        raw.close()
        result = self.run_steps("restore", "finish", "cutover", "reopen")
        self.assertEqual("restored", result["steps"][0]["status"])
        self.assertEqual([dict(batch=2, rows=2)], result["steps"][1]["committed"])
        self.assertEqual("route", result["steps"][-1]["served"])
        self.assertEqual(before, self.compare())
        retry = self.run_steps("expand", "finish", "cutover")
        self.assertEqual([], retry["steps"][1]["committed"])
        reversed_run = self.run_steps("reverse", "reverse")
        self.assertEqual(1, reversed_run["steps"][-1]["version"])
        self.assertEqual(before, self.compare())

    def test_existing_writer_during_expansion_and_after_switch(self):
        self.run_steps("expand", {"batches": 1})
        edit = amend(self.base)
        with Ledger(self.path) as ledger:
            event = ledger.publish(edit)
            self.assertEqual(event, ledger.publish(edit))
            ledger.cancel(self.target, event["event_id"], "a", "push", at="2026-03-16T12:00:00Z")
        self.assertEqual(2, self.run_steps("inspect")["initial"]["gap"])
        self.run_steps("finish", "cutover")
        later = amend(edit, "p2 | 4 | deadline | 2026-05-17T14:00 | 2026-05-19T14:00", eid="again")
        with Ledger(self.path) as ledger:
            new = ledger.publish(later)
            addr = self.target, new["event_id"], "a-1", "push"
            at = "2026-03-16T13:00:00Z"
            lease = ledger.claim(*addr, worker="local", at=at)
            ledger.record(*addr, worker="local", at=at, fence=lease["fence"], outcome="ambiguous")
        current = self.compare()
        self.assertEqual([1, 2, 3], [r["revision"] for r in current["events"]])
        self.assertEqual(12, len(current["alerts"]))
        self.assertEqual(10, sum(a["state"] == "pending" for a in current["alerts"]))
        self.run_steps("reverse")
        self.assertEqual(current, self.compare())

    def test_missing_or_extra_scopes_block_ddl(self):
        sibling = notice("Rate-123", mode="current", lot="8")
        with Ledger(self.path) as ledger:
            ledger.publish(sibling)
        with self.assertRaisesRegex(ValueError, "inventory"):
            self.run_steps("expand")
        with self.assertRaisesRegex(ValueError, "Repeated scope"):
            apply_revision(command(["expand"], self.target, self.target), database=self.path)
        result = apply_revision(command(["expand", "finish", "cutover"], self.target, sibling["scope"]),
                                database=self.path)
        self.assertEqual(1, result["initial"]["version"])
        self.assertEqual(2, result["initial"]["counts"]["revisions"])
        self.assertEqual(1, result["initial"]["counts"]["tenders"])

    def test_reject_unrecognized_tables_and_corrupt_projection(self):
        with sqlite3.connect(self.path) as raw:
            raw.execute("CREATE TABLE extra(id integer)")
        raw.close()
        with self.assertRaisesRegex(ValueError, "checksum"):
            self.run_steps("expand")
        with sqlite3.connect(self.path) as raw:
            raw.execute("DROP TABLE extra")
        raw.close()
        self.run_steps("expand", "finish")
        with sqlite3.connect(self.path) as raw:
            raw.execute("UPDATE outbox SET route='wrong' WHERE watcher='a'")
        raw.close()
        with self.assertRaisesRegex(ValueError, "address|Orphan"):
            self.run_steps("cutover")

    def test_no_outbox_is_a_valid_silent_backfill(self):
        result = apply_revision(dict(retention="approved_private", action="migrate", batch_size=1,
                                     steps=["expand", "finish", "cutover"], requests=[notice()]))
        self.assertEqual("route", result["steps"][2]["served"])
        self.assertEqual(0, result["initial"]["counts"]["alerts"])

    def test_injected_faults_confined_to_rehearsal(self):
        for step in ("rollback_batch", "lose_checkpoint", "drift", "DROP TABLE history"):
            with self.assertRaisesRegex(ValueError, "Unsupported step"):
                self.run_steps("expand", step)
        self.assertEqual(1, self.run_steps("inspect")["initial"]["version"])

    def test_refuse_unknown_or_unprotected_ledger(self):
        alias = self.path.with_suffix(".link")
        alias.symlink_to(self.path)
        with self.assertRaises(ValueError):
            read_snapshot(alias, [self.target])
        self.path.chmod(0o644)
        with self.assertRaises(ValueError):
            self.run_steps("expand")

    def test_cli_uses_existing_database_and_new_reports(self):
        data = self.path.with_suffix(".json")
        data.write_text(encode(command(["expand", "finish", "cutover"], self.target)))
        folder = self.path.parent / "decision"
        argv = ["schemas", "apply-revision", "--input", str(data), "--database", str(self.path),
                "--out", str(folder)]
        with redirect_stderr(io.StringIO()), redirect_stdout(io.StringIO()):
            self.assertEqual(0, main(argv))
            path = folder / REPORT
            self.assertEqual(0o600, path.stat().st_mode & 0o777)
            saved = path.read_bytes()
            self.assertEqual("route", json.loads(saved)["steps"][-1]["served"])
            self.assertEqual(1, main(argv))
            self.assertEqual(saved, path.read_bytes())
            data.write_text('{"action":"migrate","action":"probe"}')
            self.assertEqual(1, main(argv[:-1] + [str(folder / "other")]))


class Contracts(unittest.TestCase):
    def test_distinct_negative_controls_and_saved_replay(self):
        self.assertEqual((16, 17), CASES["C082.16"])
        self.assertEqual((26,), CASES["C082.25"])
        with TemporaryDirectory() as folder:
            for case in (2, 4, 5, 10, 13, 16, 18, 20, 22, 24, 25, 26):
                proof = prove(case)
                path = Path(folder) / proof["case"] / REPORT
                _write(path, proof)
                saved = json.loads(path.read_bytes(), object_pairs_hook=lambda pairs: dict(reversed(pairs)))
                self.assertEqual(saved["decision"], replay(saved["fixture"]))
                self.assertFalse(saved["decision"]["publication_allowed"])

    def test_reject_contradictory_inputs_and_permissions(self):
        panel = fixture(20)
        for modified in [dict(panel, batch_size=True), dict(panel, steps=[]), dict(panel, steps=["run"]),
                         dict(panel, retention="unknown"), dict(panel, permission=True)]:
            with self.assertRaises(ValueError):
                apply_revision(modified)
        panel["requests"][0]["scope"]["tenant"] = "west"
        with self.assertRaises(ValueError):
            apply_revision(panel)
        ranges = fixture(13)
        ranges["ranges"][1]["start"] = "2026-03-05"
        with self.assertRaisesRegex(ValueError, "overlapping"):
            apply_revision(ranges)
        timed = fixture(26)
        timed["batch_size"] += 1
        with self.assertRaisesRegex(ValueError, "timing"):
            apply_revision(timed)

    def test_keyed_associations_require_exact_scope_and_revision(self):
        data = fixture(24)
        ref = data["files"][0]
        data["files"].extend([dict(ref, revision=1), dict(ref, revision=2,
                                                           scope=dict(ref["scope"], tenant="south"))])
        result = apply_revision(data)
        self.assertEqual([2, 3], sorted(r["revision"] for r in result["orphans"]))

    def test_publication_is_exclusive(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / REPORT

            def send(i):
                try:
                    _write(path, dict(version=i))
                except FileExistsError:
                    return None
                return i

            with ThreadPoolExecutor(max_workers=4) as pool:
                winners = [v for v in pool.map(send, range(4)) if v is not None]
            self.assertEqual([json.loads(path.read_bytes())["version"]], winners)
