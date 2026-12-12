from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from history import import_history
from history.cli import CASES, REPORT, main
from history.fixtures import END, START, busy, fixture, notice, panel, sample, schedule
from history.proofs import corrupt, prove, verify


class PlanningTests(TestCase):
    def test_overlap_stops_at_the_retention_horizon_and_unsupported_days(self):
        trial = panel(cutoff="2026-01-01", end="2026-07-11", as_of="2026-07-11",
                      retention_days=10, partition_days=3, overlap_days=2,
                      unavailable=[dict(start="2026-07-04", end="2026-07-06"),
                                   dict(start="2026-07-05", end="2026-07-07")])
        result = import_history(trial)
        self.assertFalse(result["approved"])
        supported = [w for w in result["windows"] if w["problems"] == ["unobserved"]]
        self.assertEqual([w["query_start"] for w in supported], [START, "2026-07-07", "2026-07-08"])
        trial["observations"].append(sample([[]], start="2026-07-04", end="2026-07-06"))
        with self.assertRaises(ValueError):
            import_history(trial)

    def test_expired_and_unobserved_ranges_cannot_be_approved(self):
        trial = panel(as_of="2026-12-01", retention_days=1)
        self.assertFalse(import_history(trial)["approved"])
        self.assertFalse(import_history(panel())["approved"])
        with self.assertRaises(ValueError):
            import_history(dict(trial, observations=[sample([[notice("past")]])]))

    def test_stable_partitions_refuse_other_ranges_reordering_and_noncanonical_ids(self):
        for key in ("11b", "9", "10", "13", "012"):
            trial = fixture(4)
            trial["observations"][0]["attempts"][1]["rows"][0]["id"] = key
            with self.subTest(key=key), self.assertRaises(ValueError):
                import_history(trial)
        trial = fixture(4)
        trial["observations"][0]["attempts"][1]["crash"] = True
        trial["observations"][0]["attempts"].pop()
        self.assertEqual(import_history(trial)["windows"][0]["last_id"], 10)

    def test_inclusive_end_normalized_to_utc_and_ambiguous_month_withheld(self):
        trial = fixture(6)
        for part in trial["observations"]:
            for attempt in part["attempts"]:
                for row in attempt["rows"]:
                    if row["id"] == "edge":
                        row["published"] = "2026-07-03T05:30:00+05:30"
        self.assertEqual(len(import_history(trial)["tenders"]), 3)
        trial["plan"]["inclusive_midnight"] = False
        with self.assertRaises(ValueError):
            import_history(trial)
        partial = import_history(panel(sample([[notice("coarse", "2026-07")]])))
        self.assertFalse(partial["approved"])
        self.assertEqual(partial["tenders"], [])
        self.assertIn("ambiguous_date", partial["gaps"][0]["reasons"])

    def test_cap_split_must_validate_each_child_and_union(self):
        trial = fixture(21)
        trial["observations"][1]["attempts"].pop()
        result = import_history(trial)
        self.assertFalse(result["approved"])
        self.assertFalse(result["windows"][0]["complete"])
        self.assertTrue(result["windows"][2]["complete"])
        trial = fixture(21)
        trial["observations"][0]["reported"] += 1
        result = import_history(trial)
        self.assertEqual(result["windows"][0]["problems"], ["count_mismatch"])
        single = panel(dict(start=START, end="2026-07-02", reported=50), portal_cap=50, partition_days=1)
        self.assertEqual(import_history(single)["windows"][0]["problems"], ["portal_cap"])


class CommitTests(TestCase):
    def test_crash_rolls_back_contents_and_cursor_then_revalidates_boundary(self):
        trial = fixture(24)
        prefix = deepcopy(trial)
        del prefix["observations"][0]["attempts"][2:]
        failed = import_history(prefix)
        self.assertEqual([t["id"] for t in failed["tenders"]], ["1"])
        self.assertEqual(failed["windows"][0]["cursor"], 1)
        self.assertFalse(failed["approved"])
        self.assertTrue(import_history(trial)["approved"])
        del trial["observations"][0]["attempts"][2]
        with self.assertRaises(ValueError):
            import_history(trial)

    def test_repair_hole_requires_fresh_final_read(self):
        trial = fixture(14)
        attempts = trial["observations"][0]["attempts"]
        attempts.append(dict(page=3, rows=[notice("3")], bytes=256, evidence="repair"))
        result = import_history(trial)
        self.assertEqual(result["windows"][0]["cursor"], 5)
        self.assertEqual(result["gaps"][0]["reasons"], ["boundary_unconfirmed"])
        attempts.append(dict(attempts[-2], evidence="again"))
        self.assertTrue(import_history(trial)["approved"])

    def test_source_evidence_cannot_be_reused_and_revision_cannot_be_rewritten(self):
        trial = fixture(12)
        reads = trial["observations"][0]["attempts"]
        reads[-1]["evidence"] = reads[-2]["evidence"]
        with self.assertRaises(ValueError):
            import_history(trial)
        with self.assertRaises(ValueError):
            import_history(panel(sample([[notice("conflict"), notice("conflict", kind="extension")]])))

    def test_bytes_include_failed_attempts_and_repeat_reads(self):
        trial = fixture(24)
        trial["plan"]["byte_limit"] = 4 * 256
        result = import_history(trial)
        self.assertEqual(result["windows"][0]["spent"], 1024)
        self.assertEqual(result["windows"][0]["reads"][-1]["result"], "deferred")
        self.assertFalse(result["approved"])
        trial["plan"]["byte_limit"] += 256
        self.assertTrue(import_history(trial)["approved"])

    def test_withheld_approval_does_not_erase_visible_gaps(self):
        result = import_history(fixture(25))
        self.assertEqual(result["windows"][1]["predecessor"], 0)
        self.assertEqual(result["gaps"][0]["end"], "2025-10-01")
        self.assertFalse(result["approved"])


class IncrementalTests(TestCase):
    def test_busy_import_and_next_scan(self):
        result = import_history(busy(100))
        self.assertEqual([t["kind"] for t in result["live"]["scans"][1]["admitted"]],
                         ["notice", "extension"])
        self.assertEqual(result["live"]["committed"], 100)
        self.assertEqual(len(result["tenders"]), 101)
        for tick in result["live"]["scans"]:
            self.assertEqual(tick["archive_slots"], [3])

    def test_repeated_sighting_does_not_delay_extension_during_import(self):
        trial = busy(100)
        changes = trial["schedule"]["changes"]
        changes.insert(0, dict(deepcopy(changes[0]), visible_at=END+"T00:04:00Z"))
        result = import_history(trial)["live"]
        scan = result["scans"][1]
        self.assertEqual([a["kind"] for a in scan["admitted"]], ["notice", "extension"])
        self.assertEqual(scan["admitted"][0]["visible_at"], END+"T00:03:00Z")
        self.assertEqual(scan["queued_live"], 0)
        self.assertEqual(result["skipped_live"], 1)

    def test_duplicates_while_pending_and_after_admission_do_not_reconsume_slots(self):
        trial = busy(4)
        settings = trial["schedule"]
        settings.update(live_slots=1, lookback_minutes=60)
        changes = settings["changes"]
        changes.extend([dict(deepcopy(changes[1]), visible_at=END+"T00:11:00Z"),
                        dict(deepcopy(changes[0]), visible_at=END+"T00:13:00Z"),
                        dict(deepcopy(changes[1]), visible_at=END+"T00:21:00Z")])
        result = import_history(trial)["live"]
        self.assertEqual([s["queued_live"] for s in result["scans"]], [0, 1, 0, 0])
        self.assertEqual([a["kind"] for s in result["scans"] for a in s["admitted"]],
                         ["notice", "extension"])
        self.assertEqual(result["skipped_live"], 3)

    def test_live_promotion_after_archive_commit_and_new_revision_are_distinct(self):
        trial = fixture(16)
        changes = trial["schedule"]["changes"]
        changes[0].update(visible_at=END+"T00:01:00Z")
        changes.append(dict(deepcopy(changes[0]), visible_at=END+"T00:04:00Z"))
        changes.append(dict(visible_at=END+"T00:08:00Z", changed_at=END+"T00:06:00Z",
                            row=notice("shared", revision=2, kind="extension")))
        result = import_history(trial)
        self.assertEqual(result["live"]["scans"][1]["committed_before"], 1)
        self.assertEqual([a["revision"] for a in result["live"]["scans"][1]["admitted"]], [1, 2])
        self.assertFalse(result["tenders"][1]["archive_only"])
        self.assertEqual(len(result["tenders"][1]["revisions"]), 2)

    def test_conflicting_live_revisions_rejected_even_on_later_ineligible_sighting(self):
        for minute in ("04", "25"):
            trial = busy(3)
            changes = trial["schedule"]["changes"]
            conflict = deepcopy(changes[0])
            conflict["row"]["kind"] = "amendment"
            conflict["visible_at"] = END+f"T00:{minute}:00Z"
            changes.append(conflict)
            with self.subTest(minute=minute), self.assertRaises(ValueError):
                import_history(trial)

    def test_live_backpressure_preserves_a_due_change_after_archive_completion(self):
        trial = busy(2)
        settings = trial["schedule"]
        settings["live_slots"] = 1
        result = import_history(trial)
        scans = result["live"]["scans"]
        self.assertEqual([s["queued_live"] for s in scans], [0, 1, 0])
        self.assertEqual([s["archive_slots"] for s in scans], [[2, 3], [2], []])
        self.assertEqual(scans[2]["admitted"][0]["kind"], "extension")
        self.assertEqual(len(result["tenders"][0]["revisions"]), 2)

    def test_precise_publication_cannot_postdate_edit_or_visibility(self):
        trial = fixture(19)
        change = trial["schedule"]["changes"][0]
        change.update(changed_at=END+"T10:54:00Z", visible_at=END+"T10:56:00Z")
        for pub in ("T21:00:00Z", "T10:54:00.000001Z", "T12:55:00+02:00"):
            change["row"]["published"] = END+pub
            with self.subTest(pub=pub), self.assertRaises(ValueError):
                import_history(trial)
        change["row"]["published"] = END+"T12:54:00+02:00"
        self.assertEqual(import_history(trial)["tenders"][0]["revisions"][1]["kind"], "amendment")
        change["visible_at"] = END+"T10:53:00Z"
        with self.assertRaises(ValueError):
            import_history(trial)

    def test_coarse_publication_keeps_original_precision_when_edit_is_possible(self):
        for pub, precision, expected in [(END, "day", END), ("2026-07", "month", None)]:
            trial = fixture(19)
            trial["schedule"]["changes"][0]["row"]["published"] = pub
            record = import_history(trial)["tenders"][0]["revisions"][1]
            self.assertEqual((record["precision"], record["day"]), (precision, expected))

    def test_without_lookback_yesterdays_late_entry_is_skipped(self):
        trial = fixture(18)
        trial["schedule"]["lookback_minutes"] = 0
        result = import_history(trial)
        self.assertEqual(result["live"]["skipped_live"], 1)
        self.assertEqual(result["tenders"], [])

    def test_rejected_byte_lease_does_not_delay_live_or_consume_a_slot(self):
        trial = busy(4)
        trial["plan"]["byte_limit"] = 256
        result = import_history(trial)
        self.assertEqual(result["live"]["scans"][1]["archive_slots"], [])
        self.assertEqual(len(result["live"]["scans"][1]["admitted"]), 2)
        self.assertFalse(result["approved"])

    def test_observed_clock_and_validation(self):
        trial = fixture(23)
        trial["throughput"].update(backlog=50, completed=15, processed_at="2026-12-01T00:00:00Z")
        self.assertEqual(import_history(trial)["projection"]["hours"], 5)
        invalid = [panel(byte_limit=True), panel(overlap_days=4), panel(retention_days=0),
                   dict(panel(), schedule=dict(schedule(), live_slots=3)),
                   dict(trial, throughput=dict(trial["throughput"], completed=0)),
                   dict(panel(), unexpected="value")]
        for bad in invalid:
            with self.assertRaises(ValueError):
                import_history(bad)


class ProofTests(TestCase):
    def test_all_cases_replay_and_detect_prescribed_corruption(self):
        with patch("socket.getaddrinfo", side_effect=AssertionError), patch("socket.socket.connect", side_effect=AssertionError):
            for n in range(1, 27):
                with self.subTest(n=n):
                    record = prove(n)
                    original = fixture(n)
                    self.assertEqual(record["fixture"], original)
                    self.assertEqual(record["case"], f"P018.{n:02}")
                    self.assertEqual(record["pocket"], f"C018.{n - int(n > 9):02}")
                    self.assertEqual((record["replay"], record["result"]), ("pass", "pass"))
                    encoded = json.dumps(original, sort_keys=True, ensure_ascii=False).encode()
                    self.assertEqual(record["input_sha256"], sha256(encoded).hexdigest())
                    previous = deepcopy(record)
                    mutant, description = corrupt(n, original, record["decision"])
                    self.assertEqual(record["mutation_detected"], description)
                    self.assertEqual(record, previous)
                    with self.assertRaises(AssertionError):
                        verify(n, mutant)
                    if n == 14:
                        self.assertTrue(mutant["windows"][0]["complete"])
                    if n == 20:
                        self.assertEqual(mutant["windows"][0]["reads"][1]["result"], "committed")
                    if n == 26:
                        self.assertTrue(mutant["approved"])

    def test_cli_selectors_and_paired_pocket(self):
        self.assertEqual(CASES["all"], tuple(range(1, 27)))
        self.assertEqual(sum((CASES[f"C018.{i:02}"] for i in range(1, 26)), ()), CASES["all"])
        with TemporaryDirectory() as folder, redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            args = ["history", "import", "--out", folder, "--case"]
            for bad in ("C018.26", "P018.1", "P018.00", "ALL"):
                with self.assertRaises(SystemExit):
                    main(args + [bad])
            self.assertEqual(main(args + ["C018.09"]), 0)
            self.assertEqual(sorted(p.parent.name for p in Path(folder).rglob(REPORT)), ["P018.09", "P018.10"])

    def test_cli_private_json_rejects_duplicate_keys_and_overwriting(self):
        with TemporaryDirectory() as folder, redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            path = Path(folder) / "input.json"
            receipt = Path(folder) / REPORT
            args = ["history", "import", "--input", str(path), "--out", folder]
            for invalid in ("null", '{"a":1,"a":2}', "["):
                path.write_text(invalid)
                self.assertEqual(main(args), 1)
                self.assertFalse(receipt.exists())
            path.write_text(json.dumps(fixture(19)))
            self.assertEqual(main(args), 0)
            self.assertEqual(json.loads(receipt.read_text()), import_history(fixture(19)))
            self.assertEqual(receipt.stat().st_mode & 0o077, 0)
            self.assertEqual(main(args), 1)
