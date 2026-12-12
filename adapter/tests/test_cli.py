from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout, redirect_stderr
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
from unittest import TestCase
from unittest.mock import patch

from adapter import replay
from adapter.cli import CASES, PANEL_LIMIT, REPORT, main
from adapter.fixtures import fixture
from adapter.proofs import prove, verify


class CommandTests(TestCase):
    def test_aliases_and_separate_decisions(self):
        self.assertEqual(CASES["all"], tuple(range(1, 27)))
        for n in range(1, 27):
            self.assertEqual(CASES[f"P021.{n:02}"], (n,))
            self.assertIn(n, CASES[f"C021.{n-(n > 19):02}"])
        with TemporaryDirectory() as tmp, redirect_stdout(StringIO()):
            self.assertEqual(main(["adapter", "replay", "--case", "C021.19", "--out", tmp]), 0)
            reports = [json.loads(p.read_text()) for p in sorted(Path(tmp).glob(f"*/{REPORT}"))]
            self.assertEqual([r["case"] for r in reports], ["P021.19", "P021.20"])
            self.assertEqual([r["decision"]["status"] for r in reports], ["empty", "unparseable"])

    def test_cli_reads_caller_capture_and_rejects_overwrite_and_duplicate_fields(self):
        with TemporaryDirectory() as tmp, redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            source = Path(tmp, "panel.json")
            report = Path(tmp, REPORT)
            args = ["adapter", "replay", "--input", str(source), "--out", tmp]
            for raw in ('{"request":1,"request":2}', " " * (PANEL_LIMIT+1), "{}"):
                source.write_text(raw)
                self.assertEqual(main(args), 1)
                self.assertFalse(report.exists())
            panel = fixture(14)
            source.write_text(json.dumps(panel))
            self.assertEqual(main(args), 0)
            self.assertEqual(main(args), 1)
            self.assertEqual(json.loads(report.read_text()), replay(panel))

    def test_concurrent_private_writers_cannot_replace_one_another(self):
        rendezvous = Barrier(2, timeout=10)

        def synchronized(panel):
            result = replay(panel)
            rendezvous.wait()  # Both calls passed their initial existence check.
            return result

        with TemporaryDirectory() as tmp, redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            out = Path(tmp, "reports")
            args = []
            panels = [fixture(14), fixture(23)]
            for i, panel in enumerate(panels):
                source = Path(tmp, f"page-{i}.json")
                source.write_text(json.dumps(panel))
                args.append(["adapter", "replay", "--input", str(source), "--out", str(out)])
            with patch("adapter.cli.replay", side_effect=synchronized), ThreadPoolExecutor(2) as pool:
                statuses = list(pool.map(main, args))
            self.assertEqual(sorted(statuses), [0, 1])
            self.assertEqual(list(out.iterdir()), [out / REPORT])
            self.assertEqual(json.loads((out / REPORT).read_text()), replay(panels[statuses.index(0)]))

    def test_all_cases_have_detected_mutations_and_bound_inputs(self):
        for n in range(1, 27):
            with self.subTest(n=n):
                report = prove(n)
                self.assertEqual(report["case"], f"P021.{n:02}")
                self.assertEqual(report["pocket"], f"C021.{n-(n > 19):02}")
                self.assertTrue(report["mutation_detected"])
                self.assertEqual(verify(n, report["decision"]), report["expected"])
                data = json.dumps(report["fixture"], sort_keys=True, ensure_ascii=False).encode()
                self.assertEqual(report["input_sha256"], sha256(data).hexdigest())

    def test_a_control_that_misses_the_defect_must_fail(self):
        with patch("adapter.proofs.corrupt", side_effect=lambda n, p, r: (r, "no change")):
            with self.assertRaisesRegex(AssertionError, "Missed"):
                prove(5)
