"""Private report handling, case aliases and reproducible proof checks."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from gem.cli import CASES, REPORT
from gem.fixtures import bid, document, fixture, LATER, NUMBER, source
from gem.proofs import prove
from gem.reader import PANEL_LIMIT


ROOT = Path(__file__).resolve().parents[2]
COMMAND = (sys.executable, "-B", str(ROOT / "tenderctl"), "gem", "inspect")


class CommandTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root / "panel"
        self.out = self.root / "new"
        self.args = [*COMMAND, "--input", str(self.path), "--out", str(self.out)]

    def test_amendment_uses_the_instant_and_retains_printed_clocks(self):
        raw = "2026-05-01T15:00:00+05:30"

        def notice(when):
            return document("amendment", "Extension", "extension", number=NUMBER, effective_at=when)

        for reading, changed in (("2026-05-01T09:30:00Z", []),
                                 ("2026-05-01T09:30:01Z", ["documents"])):
            with self.subTest(reading=reading):
                first = source(bid(documents=[notice(raw), document()]))
                later = source(bid(documents=[document(), notice(reading)]), at=LATER)
                self.path.write_text(json.dumps(dict(sources=[first, later])), encoding="utf-8")
                out = self.root / ("later" if changed else "equivalent")
                subprocess.run([*self.args[:-1], str(out)], capture_output=True, check=True)
                item, = json.loads((out / REPORT).read_bytes())["opportunities"]
                before, after = item["history"]
                self.assertEqual(before["documents"][0]["effective_at"], raw)
                self.assertEqual(after["documents"][1]["effective_at"], reading)
                comparison, = item["comparisons"]
                self.assertEqual(comparison["changed"], changed)
                self.assertEqual(comparison["outcome"], "changed" if changed else "unchanged")
                self.assertEqual([r["fields"] for r in item["material_revisions"]],
                                 [changed] if changed else [])

    def test_concurrent_writers_preserve_private_file(self):
        self.path.write_text(json.dumps(fixture(25)), encoding="utf-8")
        workers = [subprocess.Popen(self.args, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                   for _ in range(2)]
        for child in workers:
            child.communicate(timeout=30)
        self.assertEqual(sorted(c.returncode for c in workers), [0, 1])
        target = self.out / REPORT
        self.assertEqual(target.stat().st_mode & 0o077, 0)
        self.assertEqual(json.loads(target.read_bytes())["sample"]["fraction"], "4/5")
        self.assertEqual(list(self.out.iterdir()), [target])
        earlier = target.read_bytes()
        self.path.write_text(json.dumps(fixture(16)), encoding="utf-8")
        self.assertEqual(subprocess.run(self.args, capture_output=True).returncode, 1)
        self.assertEqual(target.read_bytes(), earlier)

    def test_duplicate_keys_size_and_failure_messages(self):
        for data in (b'{"sources":[],"sources":[]}', b" " * (PANEL_LIMIT+1),
                     b'{"unsafe-field":1}', b"\xff", b'{"sources":[1.5]}'):
            self.path.write_bytes(data)
            result = subprocess.run(self.args, capture_output=True)
            self.assertEqual(result.returncode, 1)
            self.assertNotIn(b"unsafe-field", result.stderr)
            self.assertNotIn(b"Traceback", result.stderr)
            self.assertFalse((self.out / REPORT).exists())

    def test_aliases_and_controls(self):
        self.assertEqual(CASES["C023.04"], (4, 5))
        cases = [n for i in range(1, 26) for n in CASES[f"C023.{i:02}"]]
        self.assertEqual(cases, list(range(1, 27)))
        self.assertEqual(list(CASES["all"]), cases)
        for n in cases:
            with self.subTest(case=n):
                proof = prove(n)
                encoded = json.dumps(proof["fixture"], sort_keys=True, ensure_ascii=False).encode()
                self.assertEqual(proof["input_sha256"], sha256(encoded).hexdigest())
                self.assertEqual(proof["pocket"], f"C023.{n-int(n >= 5):02}")
                self.assertEqual(proof["case"], f"P023.{n:02}")
                self.assertIn(proof["rejected_field"], proof["expected"])
                self.assertEqual(proof["result"], "pass")
                self.assertEqual(proof["replay"], "pass")
                self.assertTrue(proof["mutation_detected"])

    def test_pair_exports_only_the_two_decisions(self):
        subprocess.run([*COMMAND, "--case", "C023.04", "--out", str(self.out)],
                       capture_output=True, check=True)
        self.assertEqual(sorted(p.name for p in self.out.iterdir()), ["P023.04", "P023.05"])
        for i in (4, 5):
            path = self.out / f"P023.0{i}" / REPORT
            self.assertEqual(json.loads(path.read_bytes()), prove(i))
