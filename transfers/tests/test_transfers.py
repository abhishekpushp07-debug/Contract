"""Exercise independent observations, failure boundaries and persisted proofs."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from transfers import binding, history_before, validate, verify
from transfers.cli import CASES, main, REPORT
from transfers.fixtures import add, block, drawing, fixture, panel, response


class TransferTests(TestCase):
    def test_multiple_interruptions(self):
        p = panel(lot="2")
        data = drawing(b"z", 74215)
        add(p, response(data, cut=501))
        add(p, response(data, offset=501, cut=32000))
        add(p, response(data, offset=32000))
        d = verify(p)
        self.assertEqual([a["charged_bytes"] for a in d["attempts"]], [501, 31499, 42215])
        self.assertEqual(d["history"][0]["sha256"], sha256(data).hexdigest())
        self.assertEqual(d["route"]["scope"]["lot"], "2")
        self.assertTrue(validate(p, d))

    def test_no_weak_or_unsolicited_append(self):
        p = fixture(11)
        p["steps"][0]["response"]["headers"]["ETag"] = 'W/"a"'
        d = verify(p)
        self.assertFalse(d["attempts"][0]["resumable"])
        self.assertEqual(d["attempts"][1]["reason"], "unsolicited_range")
        self.assertEqual(d["history"], [])

    def test_range_end_and_size(self):
        for k, value in (("Content-Range", "bytes 100-198/200"),
                         ("Content-Range", "bytes 100-200/201"), ("Content-Length", "99"),
                         ("Content-Range", "bytes 100-199/*")):
            p = fixture(11)
            p["steps"][1]["response"]["headers"][k] = value
            d = verify(p)
            self.assertEqual(d["attempts"][1]["reason"], "invalid_range")
            self.assertEqual(d["attempts"][1]["read_bytes"], 0)
            self.assertFalse(d["resumable"])

    def test_representation_and_body_tampering(self):
        p = fixture(11)
        p["steps"][1]["response"]["expected_sha256"] = "0" * 64
        self.assertEqual(verify(p)["attempts"][-1]["reason"], "representation_changed")
        p = fixture(11)
        p["steps"][1]["response"]["chunks"] = [block(b"D" * 100, 20)]
        d = verify(p)
        self.assertEqual(d["attempts"][-1]["reason"], "checksum_mismatch")
        self.assertFalse(d["history"])

    def test_replacement_at_halftime(self):
        p = panel()
        old = drawing(b"q", 1380)
        new = drawing(b"w", 1906)
        add(p, response(old, cut=690))
        add(p, response(new, tag="r4", offset=690))
        add(p, response(new, tag="r4"))
        d = verify(p)
        self.assertEqual(d["warnings"], ["before_eof", "validator_changed"])
        self.assertEqual(d["objects"], [dict(bytes=1906, sha256=sha256(new).hexdigest())])
        self.assertNotEqual(d["history"][0]["sha256"], sha256(old[:690] + new[690:]).hexdigest())

    def test_grant_scope_and_timeline(self):
        p = fixture(3)
        p["grant"]["collection"] = False
        self.assertFalse(verify(p)["attempts"][0]["dispatched"])
        p["grant"].update(collection=True, metadata=False)
        self.assertEqual(verify(p)["manifest"], [])
        p["grant"]["expires"] = "2026-04-07T12:00:01Z"
        p["steps"][0]["response"]["end_ms"] = 1000
        d = verify(p)
        self.assertEqual(d["attempts"][0]["reason"], "grant_expired")
        self.assertFalse(d["history"])
        p = fixture(11)
        p["total_ms"] = 1020
        self.assertEqual(verify(p)["attempts"][1]["reason"], "total_deadline")
        p["steps"][1]["at"] = p["steps"][0]["at"]
        with self.assertRaises(ValueError):
            verify(p)

    def test_cross_lot_and_mismatched_budget(self):
        p = fixture(3)
        p["steps"][0]["binding"] = panel(lot="2")["grant"]["binding"]
        with self.assertRaises(ValueError):
            verify(p)
        p = fixture(3)
        conf = p["plan"]["sources"]["board"]["tenants"]["east"]
        conf["buyer"] = "someone-else"
        with self.assertRaises(ValueError):
            verify(p)
        p = fixture(3)
        p["locator"]["manifest"]["reviews"][0]["access"] = "official_link_only"
        with self.assertRaises(ValueError):
            binding(p["locator"], 1)

    def test_timing_and_limits(self):
        p = fixture(3)
        saved = p["steps"][0]["response"]
        saved["end_ms"] = 5500
        self.assertEqual(verify(p)["warnings"], ["read_deadline"])
        saved["end_ms"] = 20
        saved["chunks"] = [block(b"A", 10, 65537)]
        with self.assertRaises(ValueError):
            verify(p)
        saved["chunks"] = [block(b"A", 10, 201)]
        self.assertEqual(verify(p)["warnings"], ["length_exceeded"])
        p["max_bytes"] = 199
        self.assertEqual(verify(p)["warnings"], ["byte_limit"])
        p["max_bytes"] = True
        with self.assertRaises(ValueError):
            verify(p)

    def test_budget_window_and_concurrent_capacity(self):
        p = fixture(20)
        add(p, response(drawing(b"v", 145)), at="2026-04-07T12:00:06Z")
        d = verify(p)
        self.assertEqual([a["state"] for a in d["attempts"]], ["failed", "deferred", "verified"])
        self.assertEqual(d["pending"], {})
        p = fixture(23)
        p["plan"]["hosts"]["board.example"]["concurrent"] = 1
        d = verify(p)
        self.assertEqual(d["attempts"][1]["reason"], "concurrent")
        self.assertFalse(d["attempts"][1]["dispatched"])
        self.assertEqual(len(d["objects"]), 1)

    def test_history_transitions_and_private_outputs(self):
        p = panel()
        for mark in ("B", "Z", "B"):
            add(p, response(drawing(mark.encode(), 360), tag=mark))
        add(p, response(b"\xef\xbb\xbf <html>Sign in</html>", tag="login"))
        d = verify(p)
        self.assertEqual(len(d["objects"]), 2)
        self.assertEqual(len(d["history"]), 3)
        self.assertEqual(history_before(d, 4), d["history"])
        self.assertEqual(d["attempts"][-1]["access"], "restricted")
        self.assertEqual(d["manifest"], [])
        text = json.dumps(d)
        for term in ("Sign in", "https://", "data_b64", "token"):
            self.assertNotIn(term, text)

    def test_header_and_json_errors(self):
        p = fixture(3)
        h = p["steps"][0]["response"]["headers"]
        del h["Content-Length"]
        self.assertEqual(verify(p)["warnings"], ["unknown_length"])
        h["etag"] = "private"
        with self.assertRaisesRegex(ValueError, "^Invalid transfer evidence$") as failure:
            verify(p)
        self.assertIsNone(failure.exception.__context__)
        with TemporaryDirectory() as tmp, redirect_stderr(StringIO()) as log:
            src = Path(tmp) / "sample"
            args = ["transfers", "verify", "--input", str(src), "--out", tmp]
            for data in ('{"secret":1,"secret":2}', " " * (4194304 + 1)):
                src.write_text(data)
                self.assertEqual(main(args), 1)
                self.assertFalse((Path(tmp) / REPORT).exists())
            self.assertNotIn("secret", log.getvalue())

    def test_racing_cli_writers(self):
        with TemporaryDirectory() as tmp, redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            src = Path(tmp) / "panel.json"
            p = fixture(23)
            src.write_text(json.dumps(p))
            args = ["transfers", "verify", "--input", str(src), "--out", tmp]
            with ThreadPoolExecutor(max_workers=2) as pool:
                self.assertEqual(sorted(pool.map(main, [args, args])), [0, 1])
            path = Path(tmp) / REPORT
            self.assertEqual(json.loads(path.read_bytes()), verify(p))
            self.assertFalse(path.stat().st_mode & 0o077)

    def test_saved_proofs(self):
        self.assertEqual(CASES["C044.11"], (11, 12))
        self.assertEqual(CASES["C044.25"], (26,))
        with TemporaryDirectory() as tmp, redirect_stdout(StringIO()):
            self.assertEqual(main(["transfers", "verify", "--case", "all", "--out", tmp]), 0)
            for i in range(1, 27):
                case = f"P044.{i:02}"
                record = json.loads((Path(tmp) / case / REPORT).read_text(),
                                    object_pairs_hook=lambda pairs: dict(reversed(pairs)))
                self.assertEqual(verify(record["fixture"]), record["decision"], case)
                self.assertTrue(record["mutation_detected"].startswith("Incorrect report."))
                self.assertEqual(record["pocket"], f"C044.{i - int(i > 11):02}")
