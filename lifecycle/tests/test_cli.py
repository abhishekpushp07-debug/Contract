from contextlib import redirect_stdout, redirect_stderr
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
from concurrent.futures import ThreadPoolExecutor
import unittest

from lifecycle import project
from lifecycle.cli import CASES, REPORT, main
from lifecycle.fixtures import fixture
from lifecycle.proofs import prove


class InterfaceTests(unittest.TestCase):
    def test_all_controls_and_pairing(self):
        self.assertEqual(CASES["C034.11"], (11, 12))
        self.assertEqual(CASES["all"], tuple(range(1, 27)))
        for n in CASES["all"]:
            with self.subTest(n=n):
                proof = prove(n)
                self.assertEqual((proof["result"], proof["replay"]), ("pass", "pass"))
                self.assertEqual(CASES[proof["case"]], (n,))
                self.assertIn(n, CASES[proof["pocket"]])
                raw = json.dumps(proof["fixture"], ensure_ascii=False, sort_keys=True).encode()
                self.assertEqual(sha256(raw).hexdigest(), proof["input_sha256"])
                self.assertTrue(proof["expected"] and proof["mutation_detected"])

    def test_regular_local_file_and_concurrent_no_overwrite(self):
        with TemporaryDirectory() as work, redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            name = Path(work) / "panel.json"
            name.write_text(json.dumps(fixture(18)))
            args = ["lifecycle", "replay", "--input", str(name), "--out", work]
            barrier = Barrier(2)

            def run(_):
                barrier.wait()
                return main(args)

            with ThreadPoolExecutor(2) as workers:
                self.assertEqual(sorted(workers.map(run, range(2))), [0, 1])
            path = Path(work) / REPORT
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(json.loads(path.read_text()), project(fixture(18)))
            self.assertEqual(main(args), 1)

    def test_reject_bad_panels_and_unsafe_paths(self):
        with TemporaryDirectory() as work, redirect_stderr(StringIO()) as errors:
            name = Path(work) / "panel"
            fake = Path(work) / "link"
            fake.symlink_to(name)
            args = ["lifecycle", "replay", "--out", work, "--input"]
            for payload in ('{"private":"secret","private":"data"}', " " * (4*1024*1024+1),
                            json.dumps(dict(fixture(1), deliveries=None))):
                name.write_text(payload)
                self.assertEqual(main(args+[str(name)]), 1)
            name.write_text(json.dumps(fixture(1)))
            self.assertEqual(main(args+[str(fake)]), 1)
            self.assertFalse((Path(work) / REPORT).exists())
            self.assertNotIn("secret", errors.getvalue())
