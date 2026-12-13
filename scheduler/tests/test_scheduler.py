from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout, redirect_stderr
from copy import deepcopy
import io
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from budget.model import digest, encode
from history import import_history
from scheduler import append, claim_next
from scheduler.backfill import archive_resume
from scheduler.cli import CASES, REPORT, main
from scheduler.fixtures import at, claim, event, fixture, job, many, panel, report, submit
from scheduler.proofs import corrupt, FAULTS, verify


class QueueTests(unittest.TestCase):
    def test_exit_pressure(self):
        raw = panel([submit(many("drawing", 1000, "ocr")), claim("scan1"), claim("scan2"),
                     submit([job("correction", "amendment", ready=3, before=4),
                             job("district", source="B", ready=4, before=6)], 1),
                     claim("tooEarly", 2), claim("issues", 3), claim("rural", 5)], cpu=2)
        before = deepcopy(raw)
        result = claim_next(raw)
        self.assertEqual(raw, before)
        self.assertEqual(result["active"]["cpu"], 2)
        self.assertEqual(result["workloads"]["ocr"]["queued"], 998)
        self.assertEqual([row["job"] for row in result["events"][-3:]], [None, "correction", "district"])
        self.assertEqual(result["events"][-1]["delay_seconds"], 1)

    def test_host_and_source_budgets(self):
        raw = panel([submit([job("page1"), job("page2"), job("other", source="B")]),
                     claim("one"), claim("two"), claim("three")])
        raw["sources"]["A"]["review"]["concurrent"] = 1
        result = claim_next(raw)
        self.assertEqual([e["job"] for e in result["events"][1:]], ["page1", "other", None])
        self.assertEqual(result["events"][-1]["blocked"], {"source_busy": 1})
        raw["hosts"]["board.example"]["per_minute"] = 1
        raw["steps"].extend([event("restart", 59), claim("early", 59), claim("due", 60)])
        result = claim_next(raw)
        self.assertEqual(result["events"][-2]["blocked"], {"host_rate": 3})
        self.assertEqual(result["events"][-1]["job"], "other")

    def test_capacity_reserved_even_with_file_workers(self):
        raw = panel([submit(many("file", 3, "download")), claim("file1"), claim("file2"),
                     submit([job("metadata", "amendment")]), claim("check")])
        raw["hosts"]["board.example"].update(concurrent=2, per_minute=2)
        result = claim_next(raw)
        self.assertEqual(result["events"][2]["blocked"], {"reserved_metadata": 2})
        self.assertEqual(result["events"][-1]["job"], "metadata")

    def test_deadlines_rotate_even_across_restart(self):
        burst = [job(f"urgent{i}", "amendment", before=40) for i in range(5)]
        result = claim_next(panel([submit([job("rural", source="B")] + burst), claim("fast"),
                                   event("restart", 1), claim("second", 1)]))
        self.assertEqual(result["events"][1]["job"], "urgent0")
        self.assertEqual(result["events"][3]["job"], "rural")

    def test_retry_eligibility_and_rolling_archive_window(self):
        raw = fixture(13)
        raw["steps"] = raw["steps"][:3]
        due = claim_next(raw)["jobs"]["scan"]["due"]
        raw["steps"].extend([claim(when=10), dict(claim(), at=due)])
        result = claim_next(raw)
        self.assertEqual(result["events"][-2]["status"], "idle")
        self.assertEqual(result["events"][-1]["attempt"], 2)
        raw = fixture(20)
        raw["steps"] = raw["steps"][:45] + [claim(when=59), claim(when=60)]
        result = claim_next(raw)
        self.assertEqual(result["events"][-2]["blocked"], {"archive_rate": 1})
        self.assertEqual(result["events"][-1]["job"], "old20")

    def test_nonpositive_drain_and_revocations(self):
        raw = fixture(18)
        self.assertIsNone(claim_next(raw)["flow"]["drain_minutes"])
        raw = panel([submit([job("check"), job("file", "ocr", source="B")]), event("sample", 0),
                     claim(), report("commit", "check", 1), dict(event("withdraw", 60), source="B")])
        flow = claim_next(raw)["flow"]
        self.assertEqual(flow["other_removals"], 1)
        self.assertIsNone(flow["drain_minutes"])

    def test_missing_scope_and_disallowed_action(self):
        raw = panel([submit([job("rural", source="B"), job("file", "ocr")]), claim()])
        del raw["sources"]["A"]["review"]
        raw["sources"]["B"]["review"]["actions"] = ["download"]
        result = claim_next(raw)
        self.assertEqual(result["events"][1]["status"], "idle")
        self.assertEqual([r["reason"] for r in result["refused"]], ["link_only"] * 2)
        self.assertEqual(result["sources"]["A"]["scope"], "link_only")

    def test_access_denial_stops_only_its_source(self):
        raw = panel([submit([job("primary"), job("same"), job("other", source="B")]), claim(),
                     report("fail", "primary", 2, reason="access_denied"),
                     event("restart", 3), claim("worker", 3)])
        result = claim_next(raw)
        self.assertEqual(result["sources"]["A"]["scope"], "link_only")
        self.assertEqual(result["jobs"]["same"]["state"], "revoked")
        self.assertEqual(result["events"][-1]["job"], "other")

    def test_scope_expiry_and_wrong_worker(self):
        raw = panel([submit([job("doc")]), claim(), claim(when=1),
                     dict(report("commit", "doc", 2), source="B"),
                     dict(report("commit", "doc", 2), worker="wrong"),
                     report("commit", "doc", 3)])
        raw["sources"]["A"]["review"]["renew_at"] = at(3)
        result = claim_next(raw)
        self.assertEqual(result["events"][1]["expires"], at(3))
        self.assertEqual(result["events"][2]["blocked"], {"worker_busy": 1})
        self.assertEqual([e["status"] for e in result["events"][-3:]], ["rejected"] * 3)
        self.assertEqual(result["commits"], [])

    def test_fenced_supersession_and_same_target_in_other_tenant(self):
        raw = panel([submit([job("old", "ocr", target="rates", revision=2),
                             job("elsewhere", "ocr", source="B", target="rates", revision=2)]),
                     claim(), submit([job("new", "ocr", target="rates", revision=3)], 1),
                     report("commit", "old", 2), submit([job("rev1", "ocr", target="rates", revision=1)], 2)])
        result = claim_next(raw)
        self.assertEqual(result["events"][3]["status"], "rejected")
        self.assertEqual(result["jobs"]["elsewhere"]["state"], "queued")
        self.assertEqual(result["refused"][0]["reason"], "obsolete")

    def test_worker_budget_and_exclusive_boundaries(self):
        raw = panel([submit([job("doc"), job("later", ready=10, before=11)]),
                     claim(), report("renew", "doc", 10), report("renew", "doc", 20),
                     report("commit", "doc", 30)])
        result = claim_next(raw)
        self.assertEqual(result["events"][3]["expires"], at(30))
        self.assertEqual(result["events"][4]["status"], "rejected")
        self.assertEqual(result["jobs"]["doc"]["reason"], "timeout")
        self.assertEqual(result["jobs"]["later"]["state"], "expired")

    def test_cursor_gap_then_complete_and_retry_limit_override(self):
        raw = panel([submit([job("gap", page=2)]), claim(), submit([job("first", page=1)]),
                     claim(), report("commit", "first", 1), claim(when=1),
                     report("fail", "gap", 2, started=1)])
        raw["attempts"] = {"discovery": 1}
        result = claim_next(raw)
        self.assertEqual(result["events"][1]["status"], "idle")
        self.assertEqual(result["jobs"]["gap"]["state"], "quarantine")
        self.assertEqual(result["sources"]["A"]["cursor"], 1)

    def test_shared_tenant_labels_are_scoped_and_throttle_each_owner(self):
        for kind in ("ocr", "preview"):
            with self.subTest(kind=kind):
                jobs = [job("a1", kind), job("a2", kind),
                        job("b1", kind, source="B", ready=2), job("b2", kind, source="B", ready=2)]
                raw = panel([submit(jobs), claim("one"), claim("wait", 1), event("restart", 2),
                             claim("two", 2), claim("wait", 2)],
                            cpu=4, ocr_per_tenant=1, preview_per_tenant=1)
                for alias, profile in raw["sources"].items():
                    profile["identity"].update(buyer="authority-" + alias, tenant="central")
                    host = alias.lower() + ".example"
                    profile["entry"] = f"https://{host}/register"
                    raw["hosts"][host] = dict(concurrent=2, per_minute=5)
                result = claim_next(raw)
                self.assertEqual(result["events"][2]["blocked"], {"tenant_budget": 1})
                self.assertEqual(result["events"][4]["job"], "b1")
                self.assertNotEqual(result["events"][1]["source_key"], result["events"][4]["source_key"])
                self.assertEqual(result["events"][5]["blocked"], {"tenant_budget": 2})
                self.assertEqual(result["active"]["cpu"], 2)
                self.assertEqual(result["jobs"]["a2"]["state"], "queued")
                self.assertEqual(result["jobs"]["b2"]["state"], "queued")

    def test_history_resume_binds_partition_and_rechecks_the_committed_page(self):
        raw = panel([event("tick", 0)], archive_per_minute=1)
        raw["sources"]["B"]["identity"]["tenant"] = raw["sources"]["A"]["identity"]["tenant"]
        plan = dict(cutoff="2026-11-01", end="2026-11-03", as_of="2026-11-03",
                    retention_days=20, partition_days=1, byte_limit=10000)
        source = raw["sources"]["A"]["identity"]
        history = dict(source=source, plan=plan, observations=[])
        for i, boundary in enumerate((3, 1), 1):
            start = f"2026-11-0{i}"
            attempts = [dict(page=p, evidence=f"read-{i}-{p}", bytes=20,
                             rows=[dict(id=f"lot-{i}-{p}", published=start, revision=1, kind="notice")],
                             crash=p > boundary) for p in range(1, boundary + 2)]
            history["observations"].append(dict(start=start, end=f"2026-11-0{i + 1}",
                                                reported=boundary + 1, page_count=boundary + 1,
                                                attempts=attempts))
        timing = dict(ready=at(0), before=at(600))
        first, second = [archive_resume(raw, "A", history, i, **timing) for i in (0, 1)]
        self.assertEqual(first["checkpoint"]["cursor"], 3)
        self.assertEqual(first["checkpoint"]["resume_at"], 3)
        self.assertEqual(second["checkpoint"]["resume_at"], 1)
        with self.assertRaisesRegex(ValueError, "scope mismatch"):
            archive_resume(raw, "B", history, 0, **timing)
        withdrawn = deepcopy(raw)
        withdrawn["steps"].append(dict(event("withdraw", 0), source="A"))
        with self.assertRaisesRegex(ValueError, "review required"):
            archive_resume(withdrawn, "A", history, 0, **timing)
        raw["steps"] += [submit([first["job"], second["job"]]), claim(),
                         report("fail", first["job"]["id"], 1), event("restart", 2), claim(when=2)]
        result = claim_next(raw)
        self.assertEqual(result["events"][-1]["blocked"], {"archive_rate": 1})
        self.assertEqual(result["sources"]["A"]["cursor"], 0)
        self.assertEqual(archive_resume(raw, "A", history, 0, **timing), first)
        attempts = history["observations"][0]["attempts"]
        attempts.append(dict(attempts[2], evidence="repeat-3", restart=True))
        attempts.append(dict(attempts[3], evidence="retry-4", crash=False))
        attempts.append(dict(attempts[3], evidence="repeat-4", crash=False))
        windows = import_history(history)["windows"]
        self.assertTrue(windows[0]["complete"])
        self.assertEqual([w["cursor"] for w in windows], [4, 1])
        with self.assertRaisesRegex(ValueError, "No resumable"):
            archive_resume(raw, "A", history, 0, **timing)

    def test_strict_validation(self):
        invalid = [panel([claim(when=1), claim(when=0)]), panel([claim()], cpu=True),
                   panel([submit([job("doc"), job("doc")])]), panel([submit([job("x", "unknown")])]),
                   panel([submit([job("early", before=0)])]), panel([submit([job("void", source="C")])]),
                   panel([claim()] * 2049), panel([event("restart", 0)] * 9)]
        raw = panel([claim()])
        raw["sources"]["A"]["entry"] += "?key=unwanted"
        invalid.append(raw)
        for item in invalid:
            with self.assertRaises(ValueError):
                claim_next(item)


class DurableTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_competing_reclaims_and_commits(self):
        db = self.root / "trial.db"
        raw = panel([submit([job("index")]), claim()])
        steps = raw.pop("steps")
        append(db, steps, initial=raw)
        with ThreadPoolExecutor(max_workers=4) as pool:
            events = list(pool.map(lambda i: append(db, [claim(f"worker{i}", 15)])["events"][-1], range(4)))
        winner, = [e for e in events if e["status"] == "leased"]
        self.assertEqual(winner["attempt"], 2)
        stale = report("commit", "index", 16)
        current = dict(stale, token=winner["token"], worker=winner["worker"])
        with ThreadPoolExecutor(max_workers=3) as pool:
            events = list(pool.map(lambda e: append(db, [e])["events"][-1], [current, current, stale]))
        self.assertCountEqual([e["status"] for e in events], ["completed", "rejected", "rejected"])
        self.assertEqual(len(append(db, [event("tick", 17)])["commits"]), 1)

    def test_process_reopen_and_invalid_transaction_rollback(self):
        db = self.root / "reopen.db"
        raw = panel([submit([job("doc")])])
        append(db, raw.pop("steps"), initial=raw)
        with self.assertRaises(ValueError):
            append(db, [claim(), claim(when=8), claim(when=1)])
        code = ("import sys; from scheduler import append; from scheduler.fixtures import claim; "
                "print(append(sys.argv[1],[claim()])['events'][-1]['status'])")
        result = subprocess.run([sys.executable, "-B", "-c", code, str(db)],
                                check=True, text=True, capture_output=True)
        self.assertEqual(result.stdout.strip(), "leased")
        self.assertEqual(append(db, [claim("replacement", 15)])["events"][-1]["attempt"], 2)
        with self.assertRaises(ValueError):
            append(db, [event("tick", 16)], initial=raw)
        con = sqlite3.connect(db)
        with con:
            con.execute("UPDATE journal SET checksum='bad'")
        con.close()
        with self.assertRaises(ValueError):
            append(db, [claim(when=16)])

    def test_cli_caller_rejects_duplicate_fields_and_refuses_overwrite(self):
        path = self.root / "example.json"
        path.write_text('{"x":1,"x":2}')
        args = ["scheduler", "claim-next", "--input", str(path), "--out", str(self.root)]
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            self.assertEqual(main(args), 1)
            path.write_text(encode(fixture(6)))
            with ThreadPoolExecutor(max_workers=2) as pool:
                self.assertCountEqual(list(pool.map(main, [args, args])), [0, 1])
            saved = (self.root / REPORT).read_bytes()
            self.assertEqual(json.loads(saved)["decision"]["oldest_seconds"], 780)
            path.write_text(encode(fixture(21)))
            self.assertEqual(main(args), 1)
            self.assertEqual((self.root / REPORT).read_bytes(), saved)

    def test_disk_replays_and_exact_controls(self):
        self.assertEqual(CASES["C081.09"], (9, 10))
        self.assertEqual(CASES["C081.25"], (26,))
        with redirect_stdout(io.StringIO()):
            self.assertEqual(main(["scheduler", "claim-next", "--case", "all", "--out", str(self.root)]), 0)
        for i in range(1, 27):
            with self.subTest(i=i):
                record = json.loads((self.root / f"P081.{i:02}" / REPORT).read_bytes())
                self.assertEqual(record["input_sha256"], digest(record["fixture"]))
                self.assertEqual(record["pocket"], f"C081.{i - (i > 9):02}")
                result = claim_next(record["fixture"])
                self.assertEqual(encode(result), encode(record["decision"]))
                with self.assertRaises(AssertionError) as fault:
                    verify(i, corrupt(i, result))
                self.assertEqual(str(fault.exception), FAULTS[i][1])
