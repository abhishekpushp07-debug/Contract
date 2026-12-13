from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
import csv
from hashlib import sha256
from io import StringIO
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from attachments import audit, csv_bytes, validate
from attachments.cli import CASES, main
from attachments.export import CSV, REPORT, write_pair
from attachments.fixtures import drawings, exit_example, fixture, freeze
from budget.model import digest
from identity.model import encode
from packs import publication_digest


class Reconciliation(unittest.TestCase):
    def test_separate_denominators(self):
        report = audit(exit_example())
        counts = report["counts"]
        self.assertEqual([counts[k] for k in ("declared_files", "downloads", "mirror_grants",
                                               "verified_current")], [10, 8, 2, 7])
        self.assertEqual(counts["version_denominator"], 10)
        held = report["references"][7]
        self.assertTrue(held["download"]["sha256"])
        self.assertFalse(held["verified_current"])
        self.assertFalse(report["publication_allowed"])
        self.assertFalse(report["network_started"])

    def test_another_population(self):
        report = audit(freeze(drawings(6, 5, 3, 1)))
        counts = report["counts"]
        self.assertEqual([counts[k] for k in ("expected", "discovered", "downloads",
                                              "mirror_grants", "verified_current", "link_only")],
                         [6, 5, 3, 1, 3, 2])
        self.assertEqual(report["references"][-1]["issues"], ["not_discovered"])
        self.assertEqual(report["references"][1]["mirror_checks"][0]["layers"][0]["status"], "deny")

    def test_frozen_and_independent(self):
        panel = fixture(4)
        sample, = panel["samples"]
        sample["reference"]["authority_notices"] = 11
        with self.assertRaises(ValueError):
            audit(panel)
        for key, value in [("origin", "export"), ("citation", sample["collector"]["citation"].upper()),
                           ("lots", ["2"]), ("as_of", "2026-04-12T10:00:00Z"),
                           ("identity", dict(sample["reference"]["identity"], tenant="borrowed"))]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                audit(freeze(dict(sample, reference=dict(sample["reference"], **{key: value}))))
        with self.assertRaises(ValueError):
            audit(freeze(sample, sample))
        file = sample["reference"]["files"][0]
        sample["reference"]["files"].append(dict(file, id="other"))
        with self.assertRaises(ValueError):
            audit(freeze(sample))

    def test_rebuild_and_compare_typed_evidence(self):
        panel = fixture(1)
        result = audit(panel)
        self.assertTrue(validate(panel, result))
        result["counts"]["downloads"] = True
        with self.assertRaisesRegex(ValueError, "report.counts.downloads"):
            validate(panel, result)
        source, = panel["samples"]
        pub, = source["pack"]["publications"]
        pub["manifest"]["reviews"][0]["attempts"][0]["length"] += 1
        pub["sha256"] = publication_digest(pub)
        with self.assertRaises(ValueError):
            audit(freeze(source))

    def test_no_version_default_or_cross_lot_credit(self):
        sample, = fixture(1)["samples"]
        entry, = sample["reference"]["files"]
        entry["version"] = None
        counts = audit(freeze(sample))["counts"]
        self.assertEqual(counts["pack_verified_current"], 1)
        self.assertEqual(counts["verified_current"], 0)
        self.assertEqual(counts["version_denominator"], 0)
        wrong = audit(fixture(16))["references"][0]
        self.assertEqual((wrong["lot"], wrong["wrong_lot"]), ("A", "B"))
        self.assertFalse(wrong["discovered"])
        self.assertIsNone(wrong["download"])

    def test_same_reference_across_tenants(self):
        panel = fixture(25)
        first, second = panel["samples"]
        first["pack"], second["pack"] = second["pack"], first["pack"]
        with self.assertRaises(ValueError):
            audit(freeze(first, second))
        first["pack"], second["pack"] = second["pack"], first["pack"]
        second["reference"]["files"][1]["locator"] = first["reference"]["files"][0]["locator"]
        report = audit(freeze(first, second))
        held, = report["holds"]
        self.assertEqual((held["tenant"], held["role"]), ("west", "boq"))
        self.assertEqual(report["counts"]["downloads"], 1)

    def test_unknowns_and_nonpublic_access(self):
        sample, = fixture(9)["samples"]
        sample["reference"].update(authority_notices=None, closes_at=None, value_inr=None)
        result = audit(freeze(sample))
        for key in ("authority", "closing", "value_band"):
            self.assertEqual(result["strata"][key]["unknown"]["office"], 1)
        sample["reference"]["files"][0]["access"] = "public"
        result = audit(freeze(sample))
        self.assertIn("access_unconfirmed", result["misses"][0]["reasons"])
        self.assertIsNone(result["references"][0]["missing_binary"])

    def test_unmatched_label_cannot_date_replacement(self):
        sample, = fixture(18)["samples"]
        sample["reference"]["files"][0]["replacement_label"] = "Sibling R2"
        report = audit(freeze(sample))
        self.assertIsNone(report["references"][0]["replacement"])
        self.assertIn("replacement_unconfirmed", report["misses"][0]["reasons"])


class Outputs(unittest.TestCase):
    def setUp(self):
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)

    def run_cli(self, *args):
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            return main(["attachments", "audit", *map(str, args)])

    def test_disk_round_trip_both_paired_cases(self):
        self.assertEqual(CASES["C050.11"], (11, 12))
        self.assertEqual(CASES["C050.25"], (26,))
        self.assertEqual(self.run_cli("--case", "C050.11", "--out", self.root), 0)
        for pid in ("P050.11", "P050.12"):
            folder = self.root / pid
            self.assertEqual({f.name for f in folder.iterdir()}, {CSV, REPORT})
            record = json.loads((folder / REPORT).read_bytes(),
                                object_pairs_hook=lambda pairs: dict(reversed(pairs)))
            self.assertEqual(record["input_sha256"], digest(record["fixture"]))
            rebuilt = audit(record["fixture"])
            self.assertEqual(encode(rebuilt), encode(record["decision"]))
            data = (folder / CSV).read_bytes()
            self.assertEqual(csv_bytes(rebuilt), data)
            self.assertEqual(record["csv_sha256"], sha256(data).hexdigest())
            self.assertTrue(record["mutation_detected"])

    def test_input_csv_and_exclusivity(self):
        source = self.root / "sample.json"
        destination = self.root / "result"
        sample, = fixture(4)["samples"]
        item = sample["reference"]["files"][0]
        item["clause"] = '=SUM(1,2) "unsafe"'
        source.write_text(encode(freeze(sample)))
        self.assertEqual(self.run_cli("--input", source, "--out", destination), 0)
        record = json.loads((destination / REPORT).read_text())
        data = (destination / CSV).read_bytes()
        self.assertEqual(record["csv_sha256"], sha256(data).hexdigest())
        rows = list(csv.DictReader(StringIO(data.decode())))
        rendered, = [r for r in rows if r["section"] == "references"]
        self.assertEqual(rendered["clause"], "'" + item["clause"])
        self.assertEqual(record["decision"]["references"][0]["clause"], item["clause"])
        self.assertEqual((destination / CSV).stat().st_mode & 0o077, 0)
        self.assertEqual(self.run_cli("--input", source, "--out", destination), 1)
        self.assertEqual(data, (destination / CSV).read_bytes())

    def test_bad_file_and_unsafe_output(self):
        f = self.root / "request"
        out = self.root / "result"
        for data in ('{"x": 1, "x": 2}', " " * (4*1024*1024+1)):
            f.write_text(data)
            self.assertEqual(self.run_cli("--input", f, "--out", out), 1)
            self.assertFalse(out.exists())
        out.symlink_to(self.root)
        f.write_text(encode(fixture(6)))
        self.assertEqual(self.run_cli("--input", f, "--out", out / "next"), 1)
        self.assertFalse((self.root / "next").exists())

    def test_concurrent_writers_and_existing_half_pair(self):
        destination = self.root / "result"
        records = [dict(decision=audit(fixture(n))) for n in (2, 4)]
        def publish(record):
            try:
                write_pair(destination, record)
                return True
            except (OSError, ValueError):
                return False
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sum(pool.map(publish, records)), 1)
        original = (destination / REPORT).read_bytes()
        self.assertEqual(csv_bytes(json.loads(original)["decision"]), (destination / CSV).read_bytes())
        (destination / CSV).unlink()
        self.assertFalse(publish(records[0]))
        self.assertEqual(original, (destination / REPORT).read_bytes())
        self.assertFalse((destination / CSV).exists())

    def test_failed_commit_removes_new_table(self):
        folder = self.root / "result"
        link = os.link
        def interrupted(old, new, **kwargs):
            if new == REPORT:
                raise OSError("interrupted")
            link(old, new, **kwargs)
        with patch("attachments.export.os.link", interrupted), self.assertRaises(OSError):
            write_pair(folder, dict(decision=audit(fixture(6))))
        self.assertEqual(list(folder.iterdir()), [])
