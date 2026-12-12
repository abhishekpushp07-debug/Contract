import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

if __package__:
    from .compare_runs import compare
else:
    from compare_runs import compare


class EvidenceComparison(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.roots = [Path(temp.name) / role for role in ("builder", "reviewer")]
        for n in range(1, 27):
            case = f"P002.{n:02}"
            fixture = {"name": "दरभंगा", "n": n}
            raw = json.dumps(fixture, ensure_ascii=False, sort_keys=True).encode()
            report = dict(case=case, pocket=f"C002.{n - (n > 9):02}", fixture=fixture,
                          decision={"key": "D1"}, expected={"key": "D1"}, result="pass",
                          input_sha256=hashlib.sha256(raw).hexdigest(),
                          mutation_detected="wrong key", replay="pass")
            for root in self.roots:
                (root / case).mkdir(parents=True)
                (root / case / "result.json").write_text(json.dumps(report), encoding="utf-8")

    def test_pair_and_replay(self):
        report = compare(*self.roots, "C002", 9)
        self.assertEqual(report["matched_cases"], 26)
        self.assertEqual(report["files"]["P002.10"]["pocket"], "C002.09")
        with self.assertRaisesRegex(ValueError, "mapping"):
            compare(*self.roots, "C002", 10)
        with self.assertRaisesRegex(ValueError, "separate"):
            compare(self.roots[0], self.roots[0], "C002", 9)

    def test_divergence_and_invalid_identical_outputs(self):
        first, second = (root / "P002.02" / "result.json" for root in self.roots)
        record = json.loads(first.read_text())
        for key, value, reason in [("mutation_detected", "", "negative control"),
                                   ("replay", "failed", "replay"),
                                   ("input_sha256", "stale", "digest")]:
            second.write_text(json.dumps({**record, key: value}))
            with self.assertRaisesRegex(ValueError, "outputs differ"):
                compare(*self.roots, "C002", 9)
            first.write_bytes(second.read_bytes())
            with self.assertRaisesRegex(ValueError, reason):
                compare(*self.roots, "C002", 9)
