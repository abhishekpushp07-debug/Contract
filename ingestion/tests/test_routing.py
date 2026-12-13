import contextlib
from copy import deepcopy
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from inspection.fixtures import archive, panel, pdf, workbook
from ingestion import classify, replay, validate
from ingestion.cli import CASES, REPORT, main
from ingestion.fixtures import example, fixture, joint, _png, _compound
from transfers.fixtures import panel as transfer, add, response


class RoutingTests(unittest.TestCase):
    def test_suffix_alias_and_immutable_replay(self):
        data = workbook(("Civil", "Electrical", "Mechanical"), formula=True)
        f = panel(data, "Notice.PDF", declared_mime="application/pdf")
        other = dict(f, name="Estimate.XLSX", declared_mime="application/octet-stream")
        saved = example(f, other, f, readers=["workbook"])
        original = deepcopy(saved)
        result = classify(f, saved["manifest"])
        self.assertEqual(saved, original)
        artifact, = result["artifacts"]
        decision, = result["decisions"]
        self.assertEqual(artifact["sha256"], sha256(data).hexdigest())
        self.assertEqual(artifact["display_names"], ["Notice.PDF", "Estimate.XLSX"])
        self.assertEqual(decision["sheets"], ["Civil", "Electrical", "Mechanical"])
        self.assertEqual(decision["warnings"], ["extension_mismatch", "mime_mismatch"])
        self.assertEqual(result["observations"][1]["file"]["declared_mime"], "application/octet-stream")
        self.assertEqual([job["reader"] for job in result["jobs"]], ["workbook"])
        self.assertTrue(validate(f, saved["manifest"], result))
        result["observations"][0]["file"]["formulas_executed"] = 0
        with self.assertRaisesRegex(ValueError, "formulas_executed"):
            validate(f, saved["manifest"], result)

    def test_shared_bytes_do_not_share_grants(self):
        sample = workbook(("Freight",))
        a, b = joint([("BOQ", "boq", sample, "Freight.xlsx", None),
                      ("SBD", "sbd", sample, "SBD.pdf", None)])
        saved = example(a, b, readers=["workbook"])
        saved["manifest"]["grants"].pop()
        result = replay(saved)
        self.assertEqual(len(result["artifacts"]), 1)
        self.assertEqual(len(result["inventory"]), 2)
        self.assertEqual([job["name"] for job in result["jobs"]], ["Freight.xlsx"])
        self.assertEqual(result["decisions"][1]["missing_permissions"], ["workbook"])
        saved["manifest"]["also"] = []
        self.assertEqual(replay(saved)["open_items"][1]["reasons"], ["missing_copy"])

    def test_no_text_grant_or_expired_review(self):
        f = panel(b"Schedule\nIncludes plans TX-81.dwg and TX-82.dwg", "register")
        saved = example(f, readers=["text"])
        self.assertEqual([m["identifier"] for m in replay(saved)["decisions"][0]["references"]],
                         ["TX-81", "TX-82"])
        saved["manifest"]["grants"][0]["expires"] = saved["manifest"]["as_of"]
        result = replay(saved)
        self.assertEqual(result["decisions"][0]["reader_review"], "inactive_review")
        for result in (result, replay(example(f))):
            self.assertFalse(result["jobs"])
            self.assertNotIn("references", result["decisions"][0])
            self.assertNotIn("TX-81", json.dumps(result))

    def test_metadata_and_binding(self):
        saved = example(panel(pdf(), "check.pdf"), readers=["pdf"])
        for key in ("binding", "transfer_reference", "sha256"):
            altered = deepcopy(saved)
            altered["manifest"]["grants"][0][key] = "0"*64
            with self.assertRaises(ValueError):
                replay(altered)
        for key in ("collection", "metadata"):
            altered = deepcopy(saved)
            altered["file"]["transfer"]["grant"][key] = False
            with self.assertRaises(ValueError):
                replay(altered)
        for when in ("2026-04-07T12:00:00Z", "2026-04-08T00:00:00Z"):
            altered = deepcopy(saved)
            altered["manifest"]["as_of"] = when
            with self.assertRaises(ValueError):
                replay(altered)
        saved["file"]["transfer"]["steps"][-1]["response"]["expected_sha256"] = "0"*64
        with self.assertRaises(ValueError):
            replay(saved)

    def test_different_lot_or_checklist(self):
        f = panel(pdf(), "one.pdf")
        second = transfer(lot="2")
        add(second, response(pdf()))
        with self.assertRaises(ValueError):
            replay(example(f, dict(transfer=second, name="two.pdf")))
        saved = example(f)
        saved["manifest"]["checklist"]["invitation"]["delivery"]["profile"]["tenant"] = "west"
        with self.assertRaises(ValueError):
            replay(saved)
        with self.assertRaises(ValueError):
            replay(example(f, panel(pdf(2), "incompatible.pdf")))

    def test_ocr_is_separate_bounded_work(self):
        f = panel(pdf(8, scan_first=True), "pages")
        result = replay(example(f, readers=["pdf"], page_budget=3))
        self.assertEqual([j["pages"] for j in result["jobs"]], [[2, 3, 4], [5, 6, 7], [8]])
        self.assertEqual(result["decisions"][0]["missing_permissions"], ["ocr"])
        result = replay(example(f, readers=["ocr"]))
        self.assertEqual([j["pages"] for j in result["jobs"]], [[1]])
        self.assertEqual(result["decisions"][0]["missing_permissions"], ["pdf"])
        broken = pdf(scan_first=True).replace(b"/Width 1 ", b"/Width 2 ")
        result = replay(example(panel(broken, "scan.pdf"), readers=["ocr", "review"]))
        self.assertEqual(result["decisions"][0]["uncertain_pages"], [1])
        self.assertEqual([j["reader"] for j in result["jobs"]], ["review"])

    def test_incomplete_and_over_limit_inputs_do_not_schedule_parser(self):
        for f in (panel(b"%PDF-1.7\n%%EOF", "a.pdf"), panel(pdf(5), "b.pdf", limits={"pages": 4}),
                  panel(pdf(encrypted=True), "locked.pdf"), panel(_png()[:32], "partial.png"),
                  panel(_compound(True)[:1536], "broken.xls"), panel(b"stuff", "table.xlsx"),
                  panel(archive([("xl/workbook.xml", b"<bad/>")]), "defective.xlsx")):
            result = replay(example(f, readers=["image", "pdf", "legacy_workbook", "workbook", "archive"]))
            self.assertFalse(result["jobs"])
            self.assertFalse(result["complete"])
        data = archive([("small.dat", bytes(64))], compress=True)
        result = replay(example(panel(data, "s.zip"), member_bytes=63))
        self.assertEqual(result["observations"][0]["used"]["expanded_bytes"], 0)
        self.assertEqual(result["decisions"][0]["holds"][0]["action"], "capped")

    def test_terminal_requires_this_job_and_chronology(self):
        saved = example(panel(pdf(), "tender.pdf"), readers=["pdf"])
        job, = replay(saved)["jobs"]
        row = dict(job_id=job["job_id"], citation="Example record", at="2026-04-07T12:02:00Z", outcome="done")
        manifest = saved["manifest"]
        manifest["terminal"] = [row]
        self.assertTrue(replay(saved)["complete"])
        row["outcome"] = "failed"
        self.assertEqual(replay(saved)["open_items"][0]["reasons"], ["failed"])
        for entry in (dict(row, job_id="unknown"), dict(row, outcome="pending"),
                      dict(row, at="2026-04-07T12:00:00Z"), dict(row, at="2026-04-07T13:00:01Z")):
            manifest["terminal"] = [entry]
            with self.assertRaises(ValueError):
                replay(saved)
        manifest["terminal"] = [row]
        manifest["page_budget"] = 4
        with self.assertRaises(ValueError):
            replay(saved)

    def test_invalid_controls(self):
        saved = example(panel(pdf(), "doc"))
        for options in (dict(page_budget=True), dict(large_bytes=0), dict(detectors=["C"]),
                        dict(detectors=["B", "B"]), dict(member_bytes=20_000_001),
                        dict(also=[saved["file"]]*8), dict(unknown=True)):
            with self.assertRaises(ValueError):
                classify(saved["file"], dict(saved["manifest"], **options))
        with self.assertRaises(ValueError):
            classify(dict(saved["file"], name="x" * 4194305), saved["manifest"])

    def test_cli_output_exclusive_and_redacted(self):
        with TemporaryDirectory() as directory, contextlib.redirect_stdout(StringIO()), \
                contextlib.redirect_stderr(StringIO()) as messages:
            path = Path(directory) / "source.json"
            path.write_text(json.dumps(fixture(1)))
            args = ["ingestion", "classify", "--input", str(path), "--out", directory]
            self.assertEqual(main(args), 0)
            target = Path(directory) / REPORT
            self.assertEqual(target.stat().st_mode & 0o077, 0)
            saved = target.read_bytes()
            self.assertEqual(json.loads(saved)["decisions"][0]["reader"], "pdf")
            self.assertNotIn(b"body_b64", saved)
            self.assertEqual(main(args), 1)
            self.assertEqual(saved, target.read_bytes())
            for text in ('{"private-token":1,"private-token":2}', '"private-token"', " "*4194305):
                path.write_text(text)
                self.assertEqual(main(args), 1)
            self.assertNotIn("private-token", messages.getvalue())

    def test_persisted_cases_and_reversed_object_order(self):
        self.assertEqual(CASES["C051.17"], (17, 18))
        self.assertEqual(CASES["C051.25"], (26,))
        with TemporaryDirectory() as directory, contextlib.redirect_stdout(StringIO()):
            self.assertEqual(main(["ingestion", "classify", "--case", "all", "--out", directory]), 0)
            for n in range(1, 27):
                case = f"P051.{n:02}"
                with self.subTest(case=case):
                    path = Path(directory) / case / REPORT
                    proof = json.loads(path.read_bytes(), object_pairs_hook=lambda pairs: dict(reversed(pairs)))
                    self.assertIn(n, CASES[proof["pocket"]])
                    self.assertEqual(proof["case"], case)
                    self.assertEqual(proof["result"], "pass")
                    self.assertTrue(proof["mutation_detected"].startswith("Incorrect report."))
                    self.assertEqual(classify(**proof["fixture"]), proof["decision"])
