"""Offline scan, integrity and access checks in addition to the 26 examples."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from ocr import locate, recognise, reopen, replay, validate
from ocr.cli import CASES, REPORT, main
from ocr.fields import character_errors
from ocr.fixtures import fixture, request, scan
from ocr.glyphs import ALPHABET
from ocr.proofs import prove
from pdftext.fixtures import pdf, source


def _single(panel):
    return panel["page_image"]["pages"][0]["regions"][0]["words"][0]


class OCR(unittest.TestCase):
    def test_closing_digit_covered_in_scan(self):
        def run(obscure):
            data = request([scan(["अंतिम दिनांक २१/०२/२०२७"], kinds=["deadline"], obscure=obscure)])
            return data, recognise(data["page_image"], data["locale"])

        _, control = run(None)
        data, blocked = run((0, 2, 1))
        before = control["pages"][0]
        after = blocked["pages"][0]
        self.assertEqual(before["raw"], "अंतिम दिनांक २१/०२/२०२७")
        self.assertNotIn("uncertain_glyph", before["warnings"])
        self.assertNotEqual(before["image_sha256"], after["image_sha256"])
        self.assertEqual(after["raw"], "अंतिम दिनांक २�/०२/२०२७")
        self.assertIn("uncertain_glyph", after["warnings"])
        self.assertTrue(blocked["review_required"])
        self.assertEqual(blocked["alerts"], [])
        region = after["regions"][0]
        self.assertEqual(region["status"], "unconfirmed")
        self.assertEqual(region["normalized"], "अंतिम दिनांक 2�/02/2027")
        crop = reopen(data, region["words"][2]["locator"])
        self.assertTrue(all(crop[i+14:i+28] == bytes(14) for i in range(0, len(crop), 140)))

    def test_alphabet_and_changed_pixels(self):
        self.assertEqual(len(ALPHABET), len(set(ALPHABET.values())))
        masks = [scan(["A२Z09"]), scan(["A२X09"])]
        self.assertEqual(masks[0][1], masks[1][1])
        data = request(masks, locale="en-IN")
        reports = recognise(**data)["pages"]
        self.assertEqual([r["raw"] for r in reports], ["A२Z09", "A२X09"])
        self.assertEqual(reports[0]["regions"][0]["model"], "hi+en")

    def test_white_erasure_and_unsupported_shape(self):
        for color in (255, 100):
            spec, layout = scan(["निविदा १२"])
            start = layout["regions"][0]["words"][1]["box"][0]
            pixels = bytearray(spec["image"][-1])
            for row in range(16, 32):
                offset = start+360*row
                pixels[offset:offset+14] = bytes([color])*14
            spec["image"] = (*spec["image"][:-1], bytes(pixels))
            result = replay(request([(spec, layout)]))
            self.assertTrue(result["review_required"])
            self.assertIn("�", result["pages"][0]["raw"])
            self.assertFalse(result["alerts"])

    def test_rotation_and_skew(self):
        data = request([scan(["EMD ५००"], upside_down=True, skew=1)], locale="en")
        page = replay(data)["pages"][0]
        self.assertEqual((page["orientation"], page["skew"]), (180, 1))
        self.assertEqual(page["raw"], "EMD ५००")
        word = page["regions"][0]["words"][0]
        self.assertEqual(word["source_baseline"], [343, 33, 302, 32])
        self.assertEqual(word["locator"]["box"], [302, 31, 344, 48])
        sample = reopen(data, word["locator"])
        self.assertEqual(sha256(sample).hexdigest(), word["locator"]["crop_sha256"])

    def test_caller_reading_bound_to_authorised_crop(self):
        data = request([scan(["CLOSE"])], revisions=["caller"])
        word = _single(data)
        word["box"] = [14, 15, 96, 38]
        loc = locate(data["page_image"], 1, word["box"])
        word["readings"] = [dict(model="reader", revision="2", raw="CLOSE", score_bp=9800,
                                 locator=loc, citation="Offline job report 302")]
        result = replay(data)
        self.assertEqual(result["pages"][0]["raw"], "CLOSE")
        self.assertTrue(result["review_required"])
        word["readings"].append(dict(model="other", revision="2", raw="CL0SE", score_bp=9999,
                                     locator=loc, citation="Offline job report 303"))
        disputed = replay(data)["pages"][0]["regions"][0]
        self.assertEqual(disputed["status"], "disputed")
        self.assertEqual(disputed["raw"], "�")
        for key in ("hash", "scope_id", "job_id", "crop_sha256", "image_sha256"):
            wrong = deepcopy(data)
            _single(wrong)["readings"][0]["locator"][key] = "a"*64
            with self.assertRaises(ValueError):
                recognise(**wrong)

    def test_correction_changes_no_observation(self):
        data = fixture(24)
        before = deepcopy(data)
        decision = replay(data)
        self.assertEqual(data, before)
        word = decision["pages"][0]["regions"][0]["words"][0]
        self.assertEqual(word["readings"][0]["raw"], "05")
        self.assertEqual(word["correction"]["corrected"], "08")
        self.assertEqual(word["locator"], word["correction"]["locator"])
        _single(data)["correction"]["prior"] = "06"
        with self.assertRaises(ValueError):
            replay(data)

    def test_changed_placement_and_physical_page_refused(self):
        data = request([scan(["A1"]), scan(["A1"])], select=[2])
        locator = replay(data)["pages"][0]["regions"][0]["locator"]
        self.assertEqual(locator["page"], 2)
        with self.assertRaises(ValueError):
            locate(data["page_image"], 1, locator["box"])
        for field, replacement in (("page", 1), ("box", [14, 16, 42, 32]), ("pdf_box", [1, 2, 3, 4])):
            with self.assertRaises(ValueError):
                reopen(data, dict(locator, **{field: replacement}))

    def test_stale_grant_or_wrong_digest(self):
        for cause in ("pdf", "ocr", "expires", "hash"):
            data = request([scan(["BID"])])
            image = data["page_image"]
            grant = image["source"]["manifest"]["grants"][0]
            if cause == "hash":
                image["hash"] = "d"*64
            elif cause == "expires":
                grant["expires"] = "2026-04-07T12:04:00Z"
            else:
                grant["readers"].remove(cause)
            with self.assertRaises(ValueError):
                replay(data)

    def test_exclude_clipped_rotated_or_text_layer(self):
        for patch in (dict(rotation=90), dict(crop=[40, 0, 612, 792]), dict(runs=[(1, 2, "hidden")])):
            page, layout = scan(["TEST"])
            body = pdf([dict(page, **patch)])
            image = dict(source=source(body), hash=sha256(body).hexdigest(), pages=[dict(layout, page=1)])
            with self.assertRaises(ValueError):
                recognise(image, "hi")

    def test_over_limit_or_invalid_geometry(self):
        for bad in ([1, 1, 1000, 17], [True, 1, 15, 17], [1, 1, 18, 17], [3, 3, 2, 2]):
            data = request([scan(["NOTICE"])])
            _single(data)["box"] = bad
            with self.assertRaises(ValueError):
                recognise(**data)
        data = request([scan(["CLOSE 15:00"])])
        region = data["page_image"]["pages"][0]["regions"][0]
        region["words"][1]["box"] = region["words"][0]["box"]
        with self.assertRaises(ValueError):
            replay(data)
        self.assertFalse(replay(fixture(15))["pages"][0]["decoded"])

    def test_unmapped_ink_requires_review(self):
        data = request([scan(["SCHEDULE 17:00"])])
        data["page_image"]["pages"][0]["regions"][0]["words"].pop()
        result = replay(data)
        self.assertTrue(result["review_required"])
        self.assertIn("unmapped_ink", result["pages"][0]["warnings"])

    def test_contrast_review_is_per_page(self):
        data = request([scan(["PAGE"], ink=222 if i in (0, 2) else 0) for i in range(3)])
        jobs = replay(data)["retry_jobs"]
        self.assertEqual([j["page"] for j in jobs], [1, 3])
        self.assertEqual(len({j["retry_id"] for j in jobs}), 2)
        self.assertTrue(all(j["state"] == "proposed" for j in jobs))

    def test_amount_grammar(self):
        spec = scan(["₹२,००,०००", "₹2,0,00", "₹0001"], kinds=["amount"]*3)
        good, broken, leading = replay(request([spec]))["pages"][0]["regions"]
        self.assertEqual(good["amount"]["rupees"], 200000)
        self.assertFalse(good["amount"]["separator_repaired"])
        self.assertIsNone(broken["amount"])
        self.assertIsNone(leading["amount"])

    def test_insert_and_delete_are_not_substitutions(self):
        self.assertEqual(character_errors("ABC", "XAB")["errors"], 2)
        self.assertEqual(character_errors("A\nB", "A\nB")["cer"], 0)
        self.assertEqual(character_errors("30", "३०")["errors"], 2)

    def test_cli_rejects_duplicate_keys_and_replacement(self):
        with TemporaryDirectory() as folder, redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            root = Path(folder)
            path = root/"input.json"
            args = ["ocr", "recognise", "--input", str(path), "--out", str(root)]
            path.write_text('{"locale":"hi","locale":"hi"}')
            self.assertEqual(main(args), 1)
            data = request([scan(["NOTICE"])])
            path.write_text(json.dumps(data))
            self.assertEqual(main(args), 0)
            result = (root/REPORT).read_bytes()
            self.assertTrue(validate(data, json.loads(result)))
            self.assertEqual(main(args), 1)
            self.assertEqual((root/REPORT).read_bytes(), result)

    def test_case_replay_and_pockets(self):
        self.assertEqual(CASES["C053.06"], (6, 7))
        self.assertEqual(CASES["C053.25"], (26,))
        with TemporaryDirectory() as folder:
            for n in CASES["all"]:
                with self.subTest(case=n):
                    record = prove(n)
                    path = Path(folder)/record["case"]
                    path.write_text(json.dumps(record, sort_keys=True))
                    saved = json.loads(path.read_text(), object_pairs_hook=lambda items: dict(reversed(items)))
                    self.assertIn(n, CASES[saved["pocket"]])
                    self.assertEqual(replay(saved["fixture"]), saved["decision"])
                    self.assertIn("Wrong report.", saved["mutation_detected"])
