from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from identity.cli import CASES, REPORT, _write, main
from identity.fixtures import fixture
from identity.model import MAX_INPUT
from identity.proofs import prove


class CommandTests(unittest.TestCase):
    def run_cli(self, root, *args):
        with redirect_stderr(StringIO()), redirect_stdout(StringIO()):
            return main(["identity", "resolve", "--out", str(root), *args])

    def test_all_cases_and_pairing(self):
        self.assertEqual(CASES["C031.05"], (5, 6))
        self.assertEqual(CASES["C031.06"], (7,))
        self.assertEqual(CASES["C031.25"], (26,))
        for n in range(1, 27):
            with self.subTest(n=n):
                report = prove(n)
                self.assertEqual(report["pocket"], f"C031.{n if n <= 5 else n - 1:02}")
                self.assertEqual(report["case"], f"P031.{n:02}")
                self.assertEqual((report["result"], report["replay"]), ("pass", "pass"))
                self.assertTrue(report["mutation_detected"])
                raw = json.dumps(report["fixture"], sort_keys=True, ensure_ascii=False, allow_nan=False)
                self.assertEqual(sha256(raw.encode()).hexdigest(), report["input_sha256"])

    def test_pair_writes_private_files_without_overwrite(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertEqual(self.run_cli(root, "--case", "C031.05"), 0)
            self.assertEqual(sorted(p.name for p in root.iterdir()), ["P031.05", "P031.06"])
            path = root / "P031.06" / REPORT
            self.assertEqual(path.stat().st_mode & 0o077, 0)
            path.write_text("existing")
            self.assertEqual(self.run_cli(root, "--case", "P031.06"), 1)
            self.assertEqual(path.read_text(), "existing")

    def test_input_mode_and_malformed_files(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "input.json"
            path.write_text(json.dumps(fixture(24)))
            out = Path(tmp) / "decision"
            self.assertEqual(self.run_cli(out, "--input", str(path)), 0)
            result = json.loads((out / REPORT).read_text())
            self.assertEqual(len(result["public_identity"]), 1)
            self.assertEqual(len(result["observations"]), 2)
            self.assertEqual(self.run_cli(out, "--input", str(path)), 1)
            rejected = Path(tmp) / "rejected"
            link = Path(tmp) / "link.json"
            link.symlink_to(path)
            self.assertEqual(self.run_cli(rejected, "--input", str(link)), 1)
            for invalid in (b"{", b"null", b"\xff", b" " * (MAX_INPUT + 1),
                            b'{"deliveries":[],"deliveries":[]}', b'{"deliveries":[NaN]}'):
                path.write_bytes(invalid)
                self.assertEqual(self.run_cli(rejected, "--input", str(path)), 1)
            self.assertFalse(rejected.exists())

    def test_concurrent_writers_publish_only_one_document(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "private" / REPORT

            def publish(index):
                try:
                    _write(path, dict(winner=index))
                    return index
                except FileExistsError:
                    return None

            with ThreadPoolExecutor(max_workers=4) as pool:
                winners = [i for i in pool.map(publish, range(8)) if i is not None]
            self.assertEqual(winners, [json.loads(path.read_text())["winner"]])
            link = root / "redirect"
            link.symlink_to(path.parent)
            with self.assertRaises(ValueError):
                _write(link / "new.json", dict(failed=True))
            self.assertEqual(list(path.parent.iterdir()), [path])
