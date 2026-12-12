"""Offline integration tests for the geography CLI and its controlled cases."""

from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from geo import DirectoryError
from geo.cli import case_numbers, evaluate, main
from geo.fixtures import assertion, fixture, historical_district
from geo.proofs import corrupt, phase_check, prove, verify


class Acceptance(unittest.TestCase):
    def test_canonical_order_and_pair(self):
        ordered = [n for i in range(1, 26) for n in case_numbers(f"C002.{i:02}")]
        self.assertEqual(ordered, list(range(1, 27)))
        self.assertEqual(case_numbers("C002.09"), (9, 10))
        for bad in ("P001.01", "P002.00", "P002.27", "C002.26", "C002.9", "../P002.01"):
            with self.assertRaises(ValueError):
                case_numbers(bad)

    def test_all_controls_and_input_receipts(self):
        for number in range(1, 27):
            with self.subTest(number=number):
                proof = prove(number)
                self.assertIn(number, case_numbers(proof["pocket"]))
                self.assertEqual(proof["case"], f"P002.{number:02}")
                self.assertEqual(proof["result"], "pass")
                self.assertEqual(proof["replay"], "pass")
                self.assertTrue(proof["mutation_detected"])
                frozen = json.dumps(fixture(number), ensure_ascii=False, sort_keys=True)
                self.assertEqual(proof["input_sha256"], sha256(frozen.encode()).hexdigest())
                original = deepcopy(proof["decision"])
                with self.assertRaises(AssertionError):
                    verify(number, corrupt(number, proof["decision"]))
                self.assertEqual(original, proof["decision"])
                self.assertEqual(prove(number), proof)

    def test_mutations_remove_real_bindings_or_sources(self):
        for number in (7, 20):
            self.assertIn("rejected", corrupt(number, evaluate(fixture(number))))
        split = corrupt(13, evaluate(fixture(13)))["assertions"]
        self.assertEqual([row["key"] for row in split], [None, "N"])
        merged = corrupt(14, evaluate(fixture(14)))["assertions"]
        self.assertEqual([row["parent"] for row in merged], ["D1", "B", "M"])
        renamed = corrupt(15, evaluate(fixture(15)))["assertions"]
        self.assertEqual([row["key"] for row in renamed], [None, None, "T1", None])
        collapsed = corrupt(16, evaluate(fixture(16)))["assertions"]
        self.assertEqual(collapsed[0]["status"], "resolved")

    def test_historic_notice_and_effective_date_cannot_be_separated(self):
        panel = historical_district()
        report = phase_check()
        self.assertEqual(report["decision"], evaluate(panel))
        self.assertEqual(report["mutation_detected"], "invalid_date")
        rows = report["decision"]["assertions"]
        self.assertEqual([row["raw"] for row in rows], ["North Bank", "River Bend", "River Bend"])
        self.assertEqual([row["label"] for row in rows], ["North Bank", "North Bank", "River Bend"])
        self.assertEqual({row["key"] for row in rows}, {"D1"})
        for name in ("North Bank", "River Bend"):
            self.assertEqual(report["matches"][name], [dict(
                id="N-17", raw="North Bank", key="D1", label="North Bank", date="2026-06-30"
            )])
        del panel["notices"]["N-17"][0]["date"]
        with self.assertRaises(DirectoryError):
            evaluate(panel)

    def test_as_of_and_notice_dates_are_independent(self):
        panel = fixture(8)
        panel["releases"].reverse()
        before = evaluate(panel)
        self.assertEqual(before["release"], "june")
        panel["as_of"] = "2026-07-01"
        after = evaluate(panel)
        self.assertEqual(after["release"], "july")
        self.assertEqual(after["assertions"][0]["date"], "2026-06-30")
        self.assertEqual(after["assertions"][0]["raw"], "North Bank")
        panel["as_of"] = "2026-05-31"
        with self.assertRaises(DirectoryError):
            evaluate(panel)

    def test_rename_replays_both_names_without_backdating_the_new_label(self):
        panel = fixture(24)
        result = evaluate(panel)
        del panel["compare"]
        self.assertEqual(result["replay"]["results"], evaluate(panel)["assertions"])
        rows = result["replay"]["results"]
        self.assertEqual([row["key"] for row in rows], ["D1", "D1", "D1"])
        self.assertEqual([row["label"] for row in rows], ["North Bank", "North Bank", "River Bend"])
        self.assertEqual([row["raw"] for row in rows], ["North Bank", "River Bend", "River Bend"])
        published = result["notices"]["N-17"]["assertions"][0]
        self.assertEqual(published["date"], "2026-06-30")
        self.assertEqual(published["raw"], "North Bank")
        self.assertEqual(published["key"], rows[1]["key"])

    def test_independent_issuer_and_worksite_filters(self):
        panel = fixture(22)
        for key, expected in [("BR", ["bridge"]), ("D2", ["bridge"]), ("DL", ["station"])]:
            panel["worksite_filter"] = key
            self.assertEqual(evaluate(panel)["matching_notices"], expected)
        panel = fixture(19)
        panel["worksite_filter"] = "C2"
        report = evaluate(panel)
        self.assertEqual(report["matching_notices"], [])
        self.assertEqual(report["notices"]["roads"]["review"], ["portal", "text"])

    def test_replay_agrees_with_full_lookup_without_remapping_unrelated_rows(self):
        panel = fixture(25)
        self.assertEqual([len(r["regions"]) for r in panel["releases"]], [50, 50])
        replayed = evaluate(panel)
        self.assertEqual(len(replayed["replay"]["skipped"]), 48)
        restored = deepcopy(panel)
        del restored["compare"]
        fresh = evaluate(restored)
        self.assertEqual(replayed["assertions"], fresh["assertions"])
        refreshed = {row["id"]: row["key"] for row in fresh["assertions"]}
        self.assertEqual(refreshed["added"], "D01")
        self.assertIsNone(refreshed["removed"])
        restored["as_of"] = "2026-06-30"
        original = {row["id"]: row["key"] for row in evaluate(restored)["assertions"]}
        self.assertEqual(original["removed"], "D01")
        self.assertIsNone(original["added"])

    def test_unsupported_panels_fail_before_publishing(self):
        panel = fixture(24)
        del panel["notices"]
        for update in (dict(compare="july"), dict(compare="missing"), dict(releases=[]),
                       dict(lineage=["D1", "D1"]), dict(worksite_filter="BR"), dict(unknown=True),
                       dict(assertions=[assertion("a", "Patna"), assertion("a", "Patna")]),
                       dict(notices={"x": []}), dict(coverage="other")):
            with self.subTest(update=update), self.assertRaises(ValueError):
                evaluate(dict(panel, **update))
        for number in (4, 23):
            with self.assertRaises(DirectoryError):
                evaluate(fixture(number))

    def test_custom_input_and_atomic_evidence_on_failures(self):
        with TemporaryDirectory() as folder, redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            root = Path(folder)
            path = root / "jurisdiction-resolution.json"
            request = root / "request.json"
            command = ["geo", "resolve", "--out", folder, "--input"]
            panel = fixture(6)
            panel["assertions"].append(assertion("extra", "  DARbhangā  "))
            request.write_text(json.dumps(panel), encoding="utf-8")
            self.assertEqual(main(command + [str(request)]), 0)
            original = path.read_bytes()
            self.assertEqual(json.loads(original), evaluate(panel))
            self.assertEqual(json.loads(original)["assertions"][2]["raw"], "  DARbhangā  ")
            self.assertEqual(main(command + [str(path)]), 1)
            for bad in ("{", '{"as_of":1,"as_of":2}', "NaN", json.dumps(fixture(4))):
                request.write_text(bad, encoding="utf-8")
                self.assertEqual(main(command + [str(request)]), 1)
                self.assertEqual(path.read_bytes(), original)

    def test_command_writes_separate_receipts_for_both_boundary_checks(self):
        tenderctl = Path(__file__).resolve().parents[2] / "tenderctl"
        with TemporaryDirectory() as folder:
            subprocess.run([sys.executable, "-B", str(tenderctl), "geo", "resolve",
                            "--case", "C002.09"], cwd=folder, check=True, capture_output=True)
            root = Path(folder) / "evidence" / "geo-resolve"
            paths = sorted(root.glob("P*/jurisdiction-resolution.json"))
            self.assertEqual([p.parent.name for p in paths], ["P002.09", "P002.10"])
            for i, path in enumerate(paths, 9):
                self.assertEqual(json.loads(path.read_bytes()), prove(i))
