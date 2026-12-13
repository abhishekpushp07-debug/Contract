"""Caller changes, control boundaries and serialized decision checks."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from inspection.fixtures import archive, pdf, workbook
from sampling import freeze
from sampling.examples import design, source
from completeness import compare_manifest, replay, validate
from completeness.cli import CASES, REPORT, main, _write
from completeness.examples import NOW, checksum, exit_example, fixture, packet, request, response
from completeness.proofs import prove


def reverse_keys(value):
    if isinstance(value, dict):
        return {k: reverse_keys(v) for k, v in reversed(value.items())}
    if isinstance(value, list):
        return [reverse_keys(v) for v in value]
    return value


def first(panel):
    return panel["truth"]["packets"][0]["files"][0]["versions"][0]


def observation(panel):
    return panel["published"]["rows"][0]


def result(panel):
    return replay(panel)["packets"][0]["files"][0]


class Audit(unittest.TestCase):
    def test_renamed_revision_is_required(self):
        data = exit_example()
        self.assertEqual(compare_manifest(**data)["packs"]["complete"], 1)
        old = deepcopy(data)
        rows = data["published"]["rows"]
        rows.remove(next(r for r in rows if r["version"] == "V2"))
        report = compare_manifest(**data)
        self.assertEqual([report["files"][k] for k in ("present", "expected")], [9, 10])
        self.assertEqual([report["packs"][k] for k in ("complete", "expected")], [0, 1])
        self.assertEqual(report["critical_gaps"][0]["version"], "V2")
        self.assertTrue(report["packets"][0]["excluded"][0]["observed"])
        self.assertTrue(validate(data, report))
        with self.assertRaises(ValueError):
            validate(old, report)

    def test_separate_tenders_lots_and_role_obligations(self):
        panel = request()
        packet(panel, "one", ["A", "B", "C"], missing=["C"])
        packet(panel, "two", ["A"])
        other = packet(panel, "one", ["A"])
        other["lot"] = panel["published"]["rows"][-1]["lot"] = "02"
        report = replay(panel)
        row = report["roles"]["ANNEXURE"]
        self.assertEqual((row["numerator"], row["denominator"]), (4, 5))
        self.assertEqual((row["packets_with_all"], row["eligible_packets"]), (2, 3))
        self.assertEqual(report["packs"]["complete"], 2)

    def test_future_replacement_and_invalid_chains(self):
        data = fixture(10)
        new = data["truth"]["packets"][0]["files"][0]["versions"][-1]
        new["effective_at"] = "2026-01-26T01:00:00Z"
        data["published"]["rows"].pop()
        self.assertEqual(result(data)["version"], "V1")
        new["replaces"] = None
        with self.assertRaises(ValueError):
            replay(data)
        new.update(replaces="V1", effective_at=first(data)["effective_at"])
        with self.assertRaises(ValueError):
            replay(data)

    def test_stale_relabelled_and_unpinned(self):
        data = fixture(10)
        data["published"]["rows"][1]["source"] = observation(data)["source"]
        self.assertEqual(result(data)["reasons"], ["hash_mismatch_investigate"])
        data["truth"]["packets"][0]["files"][0]["versions"][1].pop("sha256")
        self.assertEqual(result(data)["reasons"], ["unverified_replacement"])
        data = fixture(5)
        observation(data)["source"]["checked_at"] = "2026-01-25T06:59:59Z"
        self.assertEqual(result(data)["reasons"], ["stale_check"])

    def test_scoped_checks_and_inspection_review(self):
        for mutate in (
            lambda d: d["published"]["scope"].update(tenant="west"),
            lambda d: d["truth"]["inspection_review"].update(effect="unknown"),
            lambda d: d["truth"]["inspection_review"].update(until=NOW),
            lambda d: d["truth"]["packets"][0].update(origin="automated"),
            lambda d: d["truth"]["packets"][0].update(total=3),
            lambda d: d["truth"]["packets"][0]["manifest"].update(kind="verbal"),
            lambda d: d["truth"]["packets"][0]["manifest"].update(observed_at="2026-01-26T01:00:00Z"),
            lambda d: first(d).update(url="https://road.example/file?token=x"),
            lambda d: observation(d).update(url="https://road.example/wrong"),
            lambda d: observation(d).update(lot="02"),
            lambda d: observation(d)["source"].update(status=True),
            lambda d: d["published"]["rows"].append(deepcopy(observation(d))),
            lambda d: d["truth"].update(extra="unknown"),
            lambda d: d["truth"].update(extra="x" * 1048577),
        ):
            with self.subTest(mutate=mutate):
                panel = fixture(5)
                mutate(panel)
                with self.assertRaises(ValueError):
                    replay(panel)

    def test_permission_and_bytes_are_separate(self):
        panel = fixture(5)
        row = observation(panel)
        row["copy"] = deepcopy(row["source"])
        doc = result(panel)
        self.assertEqual(doc["copy"]["reasons"], ["mirror_not_current"])
        self.assertEqual(doc["basis"], "source")
        first(panel)["link"] = "unknown"
        self.assertFalse(result(panel)["present"])
        first(panel)["link"] = "allow"
        row["source"].pop("body_b64")
        self.assertIn("unverified_response", result(panel)["reasons"])
        panel = fixture(15)
        grant = first(panel)["mirror"]
        grant.update(until="2026-01-28T12:00:00Z")
        self.assertTrue(result(panel)["copy"]["available"])
        grant["sha256"] = "8" * 64
        self.assertIn("outside_mirror_review", result(panel)["reasons"])
        first(panel).update(access="gated")
        self.assertFalse(result(panel)["present"])
        self.assertEqual(replay(panel)["files"]["expected"], 1)

    def test_fresh_route_conflict_and_no_double_count(self):
        panel = fixture(15)
        row = observation(panel)
        first(panel)["mirror"].update(until="2026-01-26T12:00:00Z")
        row["source"] = deepcopy(row["copy"])
        totals = replay(panel)["files"]
        self.assertEqual((totals["authorized_copies"], totals["source_links"], totals["present"]), (2, 1, 2))
        first(panel).pop("sha256")
        row["source"] = response(pdf(width=900), "other")
        self.assertEqual(result(panel)["reasons"], ["conflicting_bytes"])

    def test_unknowns_and_zero(self):
        panel = fixture(21)
        packet(panel, "extra", ["BOQ"])
        self.assertIsNone(replay(panel)["roles"]["BOQ"]["denominator"])
        panel = request()
        packet(panel, "empty", [])
        self.assertEqual(replay(panel)["packs"]["complete"], 0)
        panel = fixture(8)
        first(panel)["access"] = "unknown"
        self.assertIsNone(replay(panel)["files"]["expected"])
        self.assertFalse(result(panel)["present"])
        panel = fixture(8)
        first(panel)["version"] = observation(panel)["version"] = None
        self.assertIn("unknown_version", result(panel)["reasons"])

    def test_expiry_and_remediation(self):
        panel = fixture(5)
        first(panel)["expires_at"] = "2026-01-25T12:30:00+05:30"
        self.assertIn("expired", result(panel)["reasons"])
        first(panel)["expires_at"] = "2026-01-25T12:30:00"
        with self.assertRaises(ValueError):
            replay(panel)
        panel = fixture(25)
        row = observation(panel)
        row.pop("source")
        self.assertFalse(result(panel)["remediation"]["closed"])
        row.update(source=response(pdf(width=600), "proof"))
        first(panel).pop("sha256")
        self.assertFalse(result(panel)["remediation"]["closed"])

    def test_malformed_over_limit_and_inert_files(self):
        for body in [b"%PDF-invalid", b"PK\x03\x04", workbook(macro=True), workbook(external=True),
                     archive([("../file.pdf", pdf())]), archive([(str(i), b"a") for i in range(101)])]:
            with self.subTest(length=len(body)):
                data = fixture(8 if body.startswith(b"PK") else 6)
                first(data)["sha256"] = checksum(body)
                observation(data)["source"] = response(body, "local")
                self.assertFalse(result(data)["present"])
        data = fixture(9)
        first(data)["members"][0]["path"] = "../escape"
        with self.assertRaises(ValueError):
            replay(data)

    def test_member_index_requires_exact_paths(self):
        data = fixture(9)
        first(data)["members"][0]["path"] = "other/R2.pdf"
        doc = result(data)
        self.assertFalse(doc["present"])
        self.assertEqual(doc["members"][0]["reasons"], ["member_missing"])
        self.assertEqual(doc["source"]["unlisted_members"], 1)
        self.assertEqual(replay(data)["roles"]["ANNEXURE"]["source"], 1)
        first(data).pop("members")
        self.assertIn("unknown_archive_index", result(data)["reasons"])

    def test_sample_boundary(self):
        panel = fixture(26)
        panel["truth"]["sample"]["seed"] += 1
        with self.assertRaises(ValueError):
            replay(panel)
        panel["truth"]["sample"]["frame"] = freeze(design(source(), reserve=1), 73)
        with self.assertRaises(ValueError):
            replay(panel)

    def test_strict_revalidation(self):
        data = fixture(8)
        report = replay(data)
        report["files"]["present"] = True
        with self.assertRaisesRegex(ValueError, "files.present"):
            validate(data, report)

    def test_receipt_roundtrips(self):
        with TemporaryDirectory() as folder:
            for i in CASES["all"]:
                with self.subTest(i=i):
                    record = prove(i)
                    self.assertIn(i, CASES[record["pocket"]])
                    path = Path(folder) / record["case"]
                    _write(path, record)
                    saved = json.loads((path / REPORT).read_bytes())
                    self.assertTrue(validate(saved["fixture"], saved["decision"]))
                    self.assertEqual(replay(reverse_keys(saved["fixture"])), saved["decision"])

    def test_cli_input_and_no_overwrite(self):
        with TemporaryDirectory() as folder, redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            root = Path(folder)
            data = root / "in.json"
            data.write_text(json.dumps(fixture(6)))
            def run(path, out):
                return main(["completeness", "compare-manifest", "--input", str(path), "--out", str(out)])
            self.assertEqual(run(data, root), 0)
            original = (root / REPORT).read_bytes()
            self.assertNotIn(b"body_b64", original)
            self.assertNotIn(b"https://", original)
            self.assertEqual((root / REPORT).stat().st_mode & 0o777, 0o600)
            self.assertEqual(run(data, root), 1)
            self.assertEqual((root / REPORT).read_bytes(), original)
            (root / "linked").symlink_to(data)
            self.assertEqual(run(root / "linked", root / "other"), 1)
            (root / "alias").symlink_to(root)
            self.assertEqual(run(data, root / "alias" / "unsafe"), 1)
            data.write_text('{"truth":null,"truth":null}')
            self.assertEqual(run(data, root / "other"), 1)
            self.assertFalse((root / "other").exists())

    def test_concurrent_publish(self):
        with TemporaryDirectory() as folder:
            def publish(n):
                try:
                    _write(Path(folder), {"id": n})
                except FileExistsError:
                    return None
                return n
            with ThreadPoolExecutor(4) as pool:
                winners = [n for n in pool.map(publish, range(8)) if n is not None]
            self.assertEqual(winners, [json.loads((Path(folder)/REPORT).read_bytes())["id"]])
