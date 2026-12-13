"""Verify saved reports, private output and CLI safety."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from identity.model import encode
from search import query
from search.cli import CASES, REPORT, _save, main
from search.examples import fixture
from search.proofs import replay


class TestReports(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)

    def call(self, *args):
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            return main(["search", "query", *map(str, args), "--out", str(self.folder / "out")])

    def test_caller_input_and_cursor(self):
        data = fixture(18)
        data["cursor"] = query(data["filters"])["next"]
        data.pop("before_next")
        src = self.folder / "input.json"
        src.write_text(encode(data), encoding="utf-8")
        self.assertEqual(self.call("--input", src), 0)
        path = self.folder / "out" / REPORT
        found = json.loads(path.read_bytes())
        self.assertEqual([i["tender_id"] for i in found["items"]], ["C", "D"])
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.call("--input", src), 1)
        self.assertEqual(json.loads(path.read_bytes()), found)

    def test_disk_replay_and_reverse_key_order(self):
        self.assertEqual(CASES["C075.18"], (18, 19))
        self.assertEqual(sum((CASES[f"C075.{n:02}"] for n in range(1, 26)), ()), CASES["all"])
        self.assertEqual(self.call("--case", "all"), 0)
        for n in range(1, 27):
            case = f"P075.{n:02}"
            path = self.folder / "out" / case / REPORT
            data = json.loads(path.read_bytes(), object_pairs_hook=lambda pairs: dict(reversed(pairs)))
            self.assertEqual(data["pocket"], f"C075.{n-(n>18):02}")
            self.assertEqual(data["case"], case)
            self.assertEqual(data["input_sha256"], sha256(encode(data["fixture"]).encode()).hexdigest())
            self.assertEqual(encode(replay(data["fixture"])), encode(data["decision"]))
            self.assertTrue(data["mutation_detected"])

    def test_input_limits_symlinks_and_duplicate_members(self):
        path = self.folder / "input"
        for raw in ('{"filters":{"archive":[],"archive":[]}}', '{"filters":{"archive":[],"limit":1.5}}',
                    " " * (1 << 20) + "{}", "[]"):
            path.write_text(raw, encoding="utf-8")
            self.assertEqual(self.call("--input", path), 1)
        path.write_text('{"filters":{"archive":[]}}', encoding="utf-8")
        alias = self.folder / "alias"
        alias.symlink_to(path)
        self.assertEqual(self.call("--input", alias), 1)
        (self.folder / "out").symlink_to(self.folder, target_is_directory=True)
        self.assertEqual(self.call("--input", path), 1)
        self.assertFalse((self.folder / REPORT).exists())

    def test_concurrent_publication(self):
        def attempt(value):
            try:
                _save(self.folder, dict(value=value))
                return value
            except FileExistsError:
                return None
        with ThreadPoolExecutor(2) as pool:
            winners = [n for n in pool.map(attempt, range(6)) if n is not None]
        self.assertEqual([json.loads((self.folder / REPORT).read_text())["value"]], winners)
        self.assertEqual(list(self.folder.iterdir()), [self.folder / REPORT])
