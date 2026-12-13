"""Exercise fresh private captures, release history, reopened coordinates and controls."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from boq.fixtures import line
from clauses import open_section
from identity.model import MAX_INPUT, encode
from pdftext import Reader
from tables import reopen
from diffing import Differ, compare, packet_hash, replay, validate
from diffing.cli import CASES, REPORT, main
from diffing.fixtures import bill, document, fixture, request
from diffing.tests.examples import academic, walkway


def changes(panel):
    pair, = replay(panel)["pairs"]
    return pair["changes"]


class CompareTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        saved = Path(__file__).resolve().parents[2] / "data" / "sample.json"
        cls.archive = {notice["id"]: notice for notice in json.loads(saved.read_bytes())}

    def test_academic_reconstruction(self):
        source = self.archive["nlsiu-academic-2025"]
        self.assertIn("560 to 590", source["lots"][0]["notes"][0])
        panel = academic(source["reference"])
        differ = Differ(panel["old"], panel["new"])
        result = differ.compare(panel["old_hash"], panel["new_hash"])
        self.assertEqual(result, compare(**panel))
        event, = result["pairs"][0]["changes"]
        self.assertEqual((event["subject"], event["details"]["delta"]), ("C1", "+30"))
        for side, sheet, cell, amount in (("before", "Civil + Structure BOQ", "E206", "560"),
                                          ("after", "BOQ TO SEND", "D200", "590")):
            point = event[side]["locator"]
            self.assertEqual((point["sheet"], point["cell"]), (sheet, cell))
            self.assertEqual((event[side]["quantity"], event[side]["raw_unit"]), (amount, "Cum"))
            self.assertIn(sheet+"!"+cell, encode(source["lots"][0]["evidence"]))
        self.assertIsNone(result["order"])
        self.assertFalse(result["publisher_authenticated"] or result["publication_allowed"])
        with self.assertRaises(ValueError):
            differ.compare(panel["new_hash"], panel["old_hash"])

    def test_walkway_steel_across_formats(self):
        source = self.archive["nlsiu-walkway-2023"]
        self.assertIn("8 to 17 MT", encode(source["lots"][0]["notes"]))
        panel = walkway(source["reference"])
        event, = changes(panel)
        self.assertEqual((event["subject"], event["details"]["delta"]), ("SS-6.10", "+9"))
        old, new = event["before"], event["after"]
        self.assertEqual([side["raw_unit"] for side in (old, new)], ["MT", "MT"])
        self.assertEqual((old["quantity"], new["quantity"]), ("8", "17"))
        self.assertEqual(old["locator"]["page"], 3)
        self.assertEqual((new["locator"]["sheet"], new["locator"]["cell"]), ("BOQ", "G63"))
        self.assertIn("unresolved_unit", old["warnings"])
        file = panel["old"]["files"][0]
        checked = dict(source=file["source"], hash=file["sha256"], regions=file["regions"])
        self.assertEqual(reopen(checked, old["locator"])["text"], "8")

    def test_reopen_moved_clause(self):
        panel = request([document(["8 EMD: ₹2.5 lakh."])],
                        [document(["1 Notice."], ["8 EMD: ₹1 crore."])])
        event = changes(panel)[0]
        self.assertEqual(event["details"]["multiple"], "40")
        for side, packet in (("before", "old"), ("after", "new")):
            file = panel[packet]["files"][0]
            quote = event[side]
            saved = open_section(dict(source=file["source"], hash=file["sha256"]), quote["section_id"])
            self.assertEqual(saved["raw"], quote["excerpt"])
            reader = Reader(file["source"], "A")
            point = reader.reopen(quote["citations"][0]["locator"])
            self.assertEqual([point["page"]], quote["pages"])

    def test_unsupported_clauses_keep_full_wording(self):
        panel = request([document(["2 ₹2 lakh", "3 EMD ₹2 lakh or 5%", "4 Due 2026-03-10."])],
                        [document(["2 ₹2.00 lakh", "3 EMD ₹1 lakh or 6%", "4 Due 2026-02-30."])])
        self.assertEqual([e["kind"] for e in changes(panel)], ["wording"]*3)

    def test_partial_packet_and_disjoint_roles(self):
        partial = fixture(8)
        partial["new"]["complete"] = False
        self.assertEqual(changes(partial)[0]["kind"], "absence_unconfirmed")
        panel = request([document(["9 Test."])],
                        [document(["9 Amended."], role="nit", label="NIT", name="Notice.pdf")])
        panel["new"]["complete"] = False
        self.assertEqual([p["status"] for p in replay(panel)["pairs"]], ["absence_unconfirmed", "added"])

    def test_missing_and_withdrawn_permissions(self):
        panel = fixture(9)
        manifest = panel["old"]["files"][0]["source"]["manifest"]
        manifest["grants"][0]["expires"] = manifest["as_of"]
        report = replay(panel)
        self.assertEqual(report["pairs"][0]["status"], "unreadable")
        self.assertFalse(report["digest"])
        self.assertNotIn("₹10 lakh", encode(report))
        manifest["grants"] = []
        self.assertEqual(replay(panel)["pairs"][0]["warnings"], ["reader_not_permitted"])
        panel["old"]["files"][0]["source"]["file"]["transfer"]["grant"]["metadata"] = False
        with self.assertRaises(ValueError):
            replay(panel)

    def test_subject_and_unit_safety(self):
        rows = [line("2", "S-2", "Pipe", "m", 3)]
        panel = request([bill(rows)], [bill([line("9", "S-2", "Pipe", "kg", 15)])])
        event, = changes(panel)
        self.assertEqual(event["subject"], "S-2")
        self.assertIsNone(event["details"]["delta"])
        panel = request([bill(rows)], [bill(rows+[line("5", "S-2", "Pipe", "m", 5)])])
        self.assertEqual(changes(panel)[0]["alignment"], "uncertain")

    def test_other_lot_or_invitation_never_compares(self):
        file = bill([line()])
        for options in (dict(lot="B"), dict(reference="HAR-999")):
            with self.assertRaises(ValueError):
                replay(request([file], [bill([line()], **options)]))

    def test_packet_pin_and_review(self):
        panel = fixture(1)
        panel["old"]["files"].reverse()
        with self.assertRaises(ValueError):
            replay(panel)
        panel["old_hash"] = packet_hash(panel["old"])
        panel["old"]["files"][0]["source"]["manifest"]["grants"][0]["sha256"] = "f"*64
        with self.assertRaises(ValueError):
            replay(panel)

    def test_order_and_release_bindings(self):
        panel = fixture(2)
        other = document(["Annexure III: Changed."], role="annexure", name="Plans.pdf", label="Annexure III")
        panel.update(new_hash=other["sha256"])
        panel["new"]["files"] = [other]
        with self.assertRaises(ValueError):
            replay(panel)
        panel = fixture(24)
        panel["previous"]["pairs"][0]["version"] = "v2"
        with self.assertRaises(ValueError):
            replay(panel)

    def test_reuse_identical_bytes_without_extraction(self):
        panel = fixture(4)
        with patch("diffing.compare.evaluate", side_effect=AssertionError):
            report = replay(panel)
        self.assertEqual(report["pairs"][0]["events"], ["rename"])
        self.assertFalse(report["recomputed"])

    def test_tampered_review_and_links(self):
        panel = fixture(21)
        result = replay(panel)
        self.assertTrue(validate(panel, result))
        result["digest"][0]["source"] = "https://other.example/fake"
        with self.assertRaisesRegex(ValueError, "digest.0.source"):
            validate(panel, result)
        with self.assertRaises(ValueError):
            replay(dict(panel, version="v3"))

    def test_case_mapping_and_persisted_decision(self):
        self.assertEqual(CASES["C064.03"], (3, 4))
        self.assertEqual([n for i in range(1, 26) for n in CASES[f"C064.{i:02}"]], list(CASES["all"]))
        with TemporaryDirectory() as root, redirect_stdout(StringIO()):
            self.assertEqual(main(["diffing", "compare", "--case", "P064.17", "--out", root]), 0)
            saved = (Path(root) / "P064.17" / REPORT).read_bytes()
            record = json.loads(saved, object_pairs_hook=lambda rows: dict(reversed(rows)))
            self.assertEqual(record["decision"], replay(record["fixture"]))

    def test_cli_permissions_and_exclusive_outputs(self):
        with TemporaryDirectory() as root, redirect_stderr(StringIO()), redirect_stdout(StringIO()):
            file = Path(root) / "panel.json"
            target = Path(root) / "result"
            args = ["diffing", "compare", "--input", str(file), "--out", str(target)]
            for raw in (b'{"old":1,"old":2}', b" "*(MAX_INPUT+1)):
                file.write_bytes(raw)
                self.assertEqual(main(args), 1)
            file.unlink()
            original = Path(root) / "input"
            original.write_text(encode(fixture(3)))
            file.symlink_to(original)
            self.assertEqual(main(args), 1)
            file.unlink()
            file.write_bytes(original.read_bytes())
            with ThreadPoolExecutor(2) as pool:
                self.assertEqual(sorted(pool.map(main, [args, args])), [0, 1])
            report = target / REPORT
            self.assertEqual(report.stat().st_mode & 0o077, 0)
            self.assertTrue(validate(json.loads(file.read_bytes()), json.loads(report.read_bytes())))
