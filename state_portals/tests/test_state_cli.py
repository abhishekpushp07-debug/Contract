from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from state_portals.cli import CASES, REPORT, main, _publish
from state_portals.fixtures import fixture
from state_portals.proofs import _check, _damage, _get, prove


class CommandTests(unittest.TestCase):
    def setUp(self):
        self.folder = TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)
        self.panel = self.root / "panel.json"
        self.panel.write_text(json.dumps(fixture(20)), encoding="utf-8")
        self.output = self.root / "reports"

    def invoke(self, *options):
        with redirect_stderr(StringIO()), redirect_stdout(StringIO()):
            return main(["state", "inspect", *options, "--out", str(self.output)])

    def test_all_facts_and_digest(self):
        self.assertEqual(CASES["C024.01"], (1, 2))
        self.assertEqual(CASES["C024.25"], (26,))
        for n in range(1, 27):
            r = prove(n)
            payload = json.dumps(r["fixture"], allow_nan=False, ensure_ascii=False, sort_keys=True)
            self.assertEqual(r["input_sha256"], sha256(payload.encode()).hexdigest())
            self.assertIn(n, CASES[r["pocket"]])
            self.assertIn(n, CASES[r["case"]])
            self.assertTrue(r["mutation_detected"])
            self.assertEqual(r["result"], r["replay"])

    def test_estimate_proof_fails_when_source_detached_without_changing_conversion(self):
        proof = prove(15)
        decision = proof["decision"]
        row = "profiles.0.invitations.0."
        field = row + "observations.0.fields.2."
        source = "profiles.0.pages.0.source."
        estimate = _get(decision, row + "estimate")
        damaged, _ = _damage(15, proof["fixture"], decision)
        self.assertEqual(_get(damaged, row + "estimate"), estimate)
        self.assertEqual(_check(15, damaged), field.rstrip("."))
        for path in (row+"observations", row+"observations.0.sample", row+"observations.0.reference",
                     field+"label", field+"raw", field+"cell", source+"sha256", source+"evidence",
                     source+"source_key", "profiles.0.pages", row+"estimate.sample", row+"estimate.cell"):
            with self.subTest(path=path):
                damaged = deepcopy(decision)
                parent, _, key = path.rpartition(".")
                del _get(damaged, parent)[key]
                self.assertEqual(_get(damaged, row+"estimate.paise"), 27500000)
                self.assertTrue(_check(15, damaged))

    def test_paired_selector(self):
        self.assertEqual(self.invoke("--case", "C024.01"), 0)
        self.assertEqual(sorted(p.parent.name for p in self.output.glob("*/*.json")), ["P024.01", "P024.02"])
        self.assertEqual(self.invoke("--case", "P024.01"), 1)

    def test_private_no_clobber(self):
        self.assertEqual(self.invoke("--input", str(self.panel)), 0)
        report = self.output / REPORT
        payload = report.read_bytes()
        self.assertEqual(report.stat().st_mode & 0o777, 0o600)
        self.assertNotIn(b"body_b64", payload)
        self.assertEqual(self.invoke("--input", str(self.panel)), 1)
        self.assertEqual(report.read_bytes(), payload)

    def test_concurrent_publication_is_exclusive(self):
        def attempt(n):
            try:
                _publish(self.output / REPORT, {"winner": n})
                return True
            except FileExistsError:
                return False

        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(attempt, range(4)))
        self.assertEqual(sum(results), 1)
        written = json.loads((self.output / REPORT).read_text(encoding="utf-8"))
        self.assertEqual(written["winner"], results.index(True))

    def test_invalid_panels_and_symlink(self):
        for body in [b" " * 2097153, b'{"layout":"x","layout":"y"}', b'{', b'[NaN]', b'\xff']:
            self.panel.write_bytes(body)
            self.assertEqual(self.invoke("--input", str(self.panel)), 1)
        self.assertFalse(self.output.exists())
        self.panel.write_text(json.dumps(fixture(1)), encoding="utf-8")
        alias = self.root / "link"
        alias.symlink_to(self.panel)
        self.assertEqual(self.invoke("--input", str(alias)), 1)
        self.output.symlink_to(self.root, target_is_directory=True)
        self.assertEqual(self.invoke("--input", str(self.panel)), 1)
        self.assertFalse((self.root / REPORT).exists())
