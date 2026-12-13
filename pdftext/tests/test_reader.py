"""Tests of caller-supplied evidence beyond the saved measurements."""
from contextlib import closing, redirect_stdout, redirect_stderr
from copy import deepcopy
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from ingestion.fixtures import fixture as routed
from inspection.fixtures import pdf as inspected_pdf
from pdftext import Reader, bind, extract_page, replay, validate
from pdftext.cli import CASES, REPORT, main
from pdftext.fixtures import fixture, pdf, request, source
from pdftext.proofs import prove


class EvidenceTests(unittest.TestCase):
    def test_real_pdf_tree_and_bound_api(self):
        first = routed(6)
        second = fixture(14)
        with self.assertRaises(ValueError):
            extract_page(second["hash"], 1)
        with bind(first) as reader:
            digest = reader.sha256
            self.assertEqual(extract_page(digest, 1)["images"][0]["pixels"], [1, 1])
            self.assertEqual(extract_page(digest, 2)["verbatim"], "Schedule 2")
            box = reader.quote(digest, 2, "2")["rectangles"][0]["box"]
            self.assertEqual(box, [54.47, 698, 60.03, 708])
            for invalid in [0, True, 3, "1"]:
                with self.assertRaises(ValueError):
                    extract_page(digest, invalid)
            with bind(second["source"]):
                self.assertEqual(extract_page(second["hash"], 1)["search"], "contractor")
                with self.assertRaises(ValueError):
                    extract_page(digest, 1)
            self.assertEqual(extract_page(digest, 2)["status"], "complete")
        with self.assertRaises(ValueError):
            extract_page(digest, 1)

    def test_review_and_object_required(self):
        cases = [source(inspected_pdf(encrypted=True)), source(inspected_pdf(), readers=()),
                 source(inspected_pdf(), readers=["ocr"]), source(pdf([{}]), readers=["pdf"])]
        no_manual = source(pdf([{}]))
        no_manual["manifest"]["terminal"] = []
        cases.append(no_manual)
        for changes in [dict(sha256="1"*64), dict(expires="2026-04-07T13:00:00Z"), dict(binding="other")]:
            invalid = source(inspected_pdf())
            invalid["manifest"]["grants"][0].update(changes)
            cases.append(invalid)
        altered = source(inspected_pdf())
        altered["file"]["transfer"]["steps"][0]["response"]["chunks"][0]["data_b64"] = "PDw="
        cases.append(altered)
        for saved in cases:
            with self.assertRaises(ValueError):
                Reader(saved)

    def test_four_cropped_rotation_lookups(self):
        # Rotating the page changes displayed rectangles. Origin and glyph range stay fixed.
        boxes = {0: [158, 392, 200, 402], 90: [288, 158, 298, 200],
                 180: [276, 288, 318, 298], 270: [392, 276, 402, 318]}
        for turn, displayed in boxes.items():
            body = pdf([{}, {}, {}, {}, dict(label="iii", rotation=turn, crop=[24, 30, 500, 720],
                        runs=[(140, 320, "RETURN DEPOSIT HERE"), (230, 50, "iii")])])
            saved = source(body)
            reader = Reader(saved)
            loc = reader.quote(sha256(body).hexdigest(), 5, "deposit")
            self.assertEqual((loc["label"], loc["printed_label"], loc["page"]), ("iii", "iii", 5))
            self.assertEqual(loc["rectangles"][0]["box"], [182, 318, 224, 328])
            self.assertEqual(loc["rectangles"][0]["upright"], displayed)
            self.assertEqual(Reader(saved).reopen(loc), loc)
            loc["rectangles"][0]["box"][1] += 1
            with self.assertRaises(ValueError):
                reader.reopen(loc)

    def test_counter_rotation_and_filters(self):
        for turn in (90, 180, 270):
            reader = Reader(source(pdf([dict(rotation=turn, runs=[
                dict(x=340, y=400, text="a test", turn=turn),
                dict(x=110, y=220, text="secret", hidden=True),
                (620, 400, "outside"), (180, 190, "side"), (210, 190, "ways")])])))
            page = reader.extract_page(reader.sha256, 1)
            self.assertEqual(page["search"], "a test")
            loc = reader.quote(reader.sha256, 1, "test")
            rect = loc["rectangles"][0]["upright"]
            self.assertEqual(rect[2]-rect[0], 24)
            self.assertEqual(rect[3]-rect[1], 10)
            for word in ["secret", "outside", "sideways", "side ways"]:
                with self.assertRaises(ValueError):
                    reader.quote(reader.sha256, 1, word)

    def test_repeated_quotation_and_scope(self):
        body = pdf([dict(runs=[(30, 600, "verify verify")])])
        reader = Reader(source(body))
        second = reader.quote(reader.sha256, 1, "verify", 2)
        self.assertEqual(second["rectangles"][0]["range"], [7, 13])
        for other in (Reader(source(body, name="Another.pdf")), Reader(source(body), version="A")):
            with self.assertRaises(ValueError):
                other.reopen(second)
        first = reader.extract_page(reader.sha256, 1)
        first["crop"].clear()
        self.assertEqual(reader.reopen(second), second)

    def test_multirun_and_version_boundaries(self):
        data = request([dict(runs=[(40, 560, "pay-"), (40, 544, "ment"),
                                   (40, 500, "only")])], compare=True, quote=dict(page=1, text="payment"))
        result = replay(data)
        self.assertEqual([s["text"] for s in result["locator"]["rectangles"]], ["pay-", "ment"])
        self.assertEqual(result["comparison"]["previous"][0]["search"], "pay- ment\n\nonly")
        data["quote"]["text"] = "payment only"
        with self.assertRaises(ValueError):
            replay(data)
        result = replay(fixture(7))
        self.assertEqual(result["pages"][0]["verbatim"], "Fee �500")

    def test_unmapped_glyphs_do_not_restore_excluded_or_uncertain_runs(self):
        mark = dict(x=100, y=520, text=bytes([17, 18]), font="Mark")
        styles = [dict(hidden=True), dict(x=605), dict(turn=90), dict(y=760), dict(y=760),
                  dict(y=20), dict(y=20), dict(x=700, turn=90, hidden=True), {}]
        pages = [dict(runs=[dict(mark, **style)]) for style in styles]
        pages.append(dict(runs=[(40, 520, "Fee"), mark, (140, 520, "due"), (100, 380, "4")]))
        reader = Reader(source(pdf(pages)))
        roles = ["invisible", "clipped", "sideways", "repeated_header", "repeated_header",
                 "repeated_footer", "repeated_footer", "clipped", "unmapped"]
        for n, role in enumerate(roles, 1):
            with self.subTest(page=n, role=role):
                page = reader.extract_page(reader.sha256, n)
                span, = page["spans"]
                self.assertEqual((span["text"], span["role"], span["unmapped"]), ("4�", role, [1]))
                self.assertEqual(page["warnings"][0]["offset"], span["offset"]+3)
                self.assertEqual(page["status"], "partial")
                self.assertEqual(page["verbatim"], "4�" if n == 9 else "")
                self.assertEqual(page["search"], "�" if n == 9 else "")
                if n == 8:
                    self.assertEqual({w["reason"] for w in page["warnings"]},
                                     {"unmapped_glyph", "invisible_text", "sideways_text", "clipped_text"})
                with self.assertRaises(ValueError):
                    reader.quote(reader.sha256, n, "4")
        for query in ("Fee due", "Fee 4", "4 due"):
            with self.assertRaises(ValueError):
                reader.quote(reader.sha256, 10, query)
        only = reader.quote(reader.sha256, 10, "4")
        self.assertEqual(only["rectangles"][0]["span"], 4)
        self.assertEqual(reader.reopen(only), only)

    def test_rules_images_and_currency(self):
        samples = bytes([1, 2, 3, 4])
        data = request([dict(runs=[(40, 490, "Rate ≥₹5/m²")], image=(10, 10, 20, 40, 2, 2, samples),
                                  lines=[(40, 510, 250, 510), (250, 510, 250, 470)])])
        page = replay(data)["pages"][0]
        self.assertEqual(page["verbatim"], "Rate ≥₹5/m²")
        self.assertEqual(page["images"][0]["sha256"], sha256(samples).hexdigest())
        self.assertEqual(page["lines"][1]["upright"], [250, 282, 250, 322])
        self.assertEqual(page["status"], "mixed")

    def test_malformed_pages_and_limits(self):
        data = request([dict(extra=b"BT /F1 10 Tf 70 300 Td (ok) Tj ET"),
                        dict(extra=b"BT /F1 10 Tf (unsupported) TJ ET"),
                        dict(extra=b"BT /F1 10 Tf (" + b"A"*1400 + b") Tj ET"),
                        dict(rotation=45), dict(crop=[10, 0, 624, 640]),
                        dict(image=(0, 0, 80, 40, 1, 3, b"x")),
                        dict(runs=[(40, 550, "Final")])])
        report = replay(data)
        self.assertEqual([p["status"] for p in report["pages"]], ["complete"]+["failed"]*5+["complete"])
        self.assertFalse(report["complete"])
        for item in report["pages"][1:-1]:
            self.assertEqual(item["spans"], [])
            self.assertTrue(item["warnings"])

    def test_real_checkpoint_and_tamper(self):
        data = fixture(22)
        pins, writes = [], []

        def callback(n, pin):
            writes.append(n)
            pins.append(pin)
            if n == 4:
                raise InterruptedError

        with TemporaryDirectory() as directory:
            file = Path(directory)/"ledger"
            with closing(sqlite3.connect(file)) as db, self.assertRaises(InterruptedError):
                Reader(data["source"]).resume(db, after_commit=callback)
            with closing(sqlite3.connect(file)) as db:
                fresh = Reader(data["source"])
                with self.assertRaises(ValueError):
                    Reader(data["source"], "A").resume(db, pins[-1])
                with self.assertRaises(ValueError):
                    fresh.resume(db, pins[-2])
                result = fresh.resume(db, pins[-1], after_commit=callback)
                self.assertEqual(writes, list(range(1, 8)))
                self.assertEqual(result["written"], [5, 6, 7])
                self.assertEqual(fresh.resume(db, pins[-1])["written"], [])
                db.execute("UPDATE pdf_pages SET payload='{}' WHERE n=2")
                db.commit()
                with self.assertRaises(ValueError):
                    fresh.resume(db, pins[-1])

    def test_cli_replay_and_overwrite(self):
        self.assertEqual(CASES["C052.02"], (2, 3))
        self.assertEqual(CASES["C052.25"], (26,))
        with TemporaryDirectory() as directory, redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            path = Path(directory)
            args = ["pdftext", "extract-page", "--out", str(path)]
            self.assertEqual(main(args+["--case", "P052.17"]), 0)
            saved = json.loads((path/"P052.17"/REPORT).read_bytes())
            self.assertTrue(validate(saved["fixture"], saved["decision"]))
            bad = deepcopy(saved["decision"])
            bad["locator"]["page"] = True
            with self.assertRaises(ValueError):
                validate(saved["fixture"], bad)
            file = path/"source.json"
            file.write_text(json.dumps(saved["fixture"], sort_keys=True))
            args.extend(["--input", str(file)])
            self.assertEqual(main(args), 0)
            self.assertEqual(json.loads((path/REPORT).read_bytes()), saved["decision"])
            self.assertEqual(main(args), 1)
            file.write_text('{"hash":"ok","hash":"bad"}')
            self.assertEqual(main(args+["--out", str(path/"other")]), 1)
            self.assertFalse((path/"other").exists())

    def test_saved_examples_and_controls(self):
        for n in range(1, 27):
            with self.subTest(example=n):
                result = prove(n)
                self.assertEqual(result["pocket"], f"C052.{n-int(n>2):02}")
                self.assertEqual(result["replay"], "pass")
                self.assertTrue(result["mutation_detected"].startswith("Wrong report."))
