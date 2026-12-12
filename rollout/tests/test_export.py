from contextlib import redirect_stderr, redirect_stdout
import csv
from hashlib import sha256
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rollout.cli import main
from rollout.report import CSV, JSON, render


class Export(unittest.TestCase):
    def setUp(self):
        root = TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.path = Path(root.name) / "restricted-data.json"
        self.out = Path(root.name) / "output"
        self.source = dict(id="ledger", citation="book", buyers=[], notices=[])
        self.revision = dict(id="r1", predecessor=None, as_of="2026-04-01", baseline=[self.source],
                             candidates=[dict(id="=SUM(1,2)", region="＋tests", citation="@id", notices=[],
                                              cost=1, cadence_days=1)])
        self.panel = dict(revisions=[self.revision])

    def invoke(self, code=0):
        captured = io.StringIO()
        with redirect_stdout(captured), redirect_stderr(captured):
            status = main(["rollout", "rank", "--input", str(self.path), "--out", str(self.out)])
        self.assertEqual(status, code)
        self.assertNotIn(self.path.name, captured.getvalue())
        self.assertNotIn("SUM", captured.getvalue())

    def test_private_files_and_formula_quoting(self):
        self.path.write_text(json.dumps(self.panel))
        self.invoke()
        for path in self.out.iterdir():
            self.assertEqual(path.stat().st_mode & 0o077, 0)
        receipt = json.loads((self.out / JSON).read_bytes())
        data = (self.out / CSV).read_bytes()
        self.assertEqual(receipt["csv_sha256"], sha256(data).hexdigest())
        self.assertEqual(render(receipt), data)
        row, = csv.DictReader(io.StringIO(data.decode()))
        self.assertEqual((row["source"], row["region"], row["citation"]), ("'=SUM(1,2)", "'＋tests", "'@id"))
        self.assertEqual(receipt["history"][0]["priorities"][0]["source"], "=SUM(1,2)")

    def test_only_append_or_select_existing_history(self):
        self.path.write_text(json.dumps(self.panel))
        self.invoke()
        old = self.path.read_bytes()
        self.panel["revisions"].append(dict(self.revision, id="r2", predecessor="r1"))
        self.path.write_text(json.dumps(self.panel))
        self.invoke()
        self.panel["read"] = "r1"
        self.path.write_text(json.dumps(self.panel))
        self.invoke()
        self.path.write_bytes(old)
        self.invoke(1)
        self.assertEqual(len(json.loads((self.out / JSON).read_bytes())["history"]), 2)

    def test_ambiguous_input_or_output_alias(self):
        self.path.write_text('{"revisions": [], "revisions": ["=SUM()"]}')
        self.invoke(1)
        self.assertFalse(self.out.exists())
        data = json.dumps(self.panel)
        self.path.write_text(data)
        self.out.mkdir()
        (self.out / CSV).symlink_to(self.path)
        self.invoke(1)
        self.assertEqual(self.path.read_text(), data)
        (self.out / JSON).hardlink_to(self.path)
        (self.out / CSV).unlink()
        self.invoke(1)
        self.assertEqual(self.path.read_text(), data)

    def test_second_replace_failure_and_interrupted_update(self):
        from unittest.mock import patch

        self.path.write_text(json.dumps(self.panel))
        self.invoke()
        pair = [self.out / name for name in (CSV, JSON)]
        original = [path.read_bytes() for path in pair]
        self.panel["revisions"].append(dict(self.revision, id="r2", predecessor="r1"))
        update = json.dumps(self.panel)
        self.path.write_text(update)
        replace = Path.replace

        def fail(path, target):
            if target == pair[1]:
                raise failure
            return replace(path, target)

        failure = OSError("temporary failure")
        with patch.object(Path, "replace", fail):
            self.invoke(1)
        self.assertEqual([path.read_bytes() for path in pair], original)

        failure = KeyboardInterrupt()
        with patch.object(Path, "replace", fail), self.assertRaises(KeyboardInterrupt):
            self.invoke()
        self.path.write_text(update.replace("r2", "other"))
        self.invoke(1)
        self.path.write_text(update)
        self.invoke()
        receipt = json.loads(pair[1].read_bytes())
        self.assertEqual(receipt["history"][:1], json.loads(original[1])["history"])
        self.assertEqual(receipt["current"], "r2")
        self.assertEqual(render(receipt), pair[0].read_bytes())
        self.assertEqual(sorted(self.out.iterdir()), pair)

    def test_simultaneous_competing_appends(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        from rollout import rank
        from rollout.cli import _export

        self.path.write_text(json.dumps(self.panel))
        self.invoke()
        ready = Barrier(2)

        def append(name):
            second = dict(self.revision, id=name, predecessor="r1")
            report = rank(dict(revisions=[self.revision, second]))
            ready.wait()
            try:
                _export(self.out, report, self.path)
                return name
            except ValueError:
                return None

        with ThreadPoolExecutor(2) as pool:
            winners = [item for item in pool.map(append, ("one", "two")) if item]
        receipt = json.loads((self.out / JSON).read_bytes())
        self.assertEqual(winners, [receipt["current"]])
        self.assertEqual(render(receipt), (self.out / CSV).read_bytes())
