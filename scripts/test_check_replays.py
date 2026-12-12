from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

if __package__:
    from .check_replays import verify
else:
    from check_replays import verify


class ReplayChecks(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        fixture = {"name": "दरभंगा"}
        checksum = sha256(json.dumps(fixture, ensure_ascii=False).encode()).hexdigest()
        digest = sha256()
        for n in range(1, 11):
            case = f"P002.{n:02}"
            pocket = f"C002.{min(n, 9):02}"
            record = dict(case=case, pocket=pocket, fixture=fixture, input_sha256=checksum,
                          expected={"id": 1}, decision={"id": 1}, result="pass", replay="pass",
                          mutation_detected="wrong ID")
            payload = json.dumps(record).encode()
            self.path = self.root / case / "decision.json"
            self.path.parent.mkdir()
            self.path.write_bytes(payload)
            digest.update(case.encode() + sha256(payload).digest())
        self.args = self.root, "C002", 9, 10, digest.hexdigest()

    def test_paired_case_and_exact_decision_bytes(self):
        verify(*self.args)
        self.path.write_bytes(self.path.read_bytes() + b"\n")
        with self.assertRaisesRegex(ValueError, "decisions changed"):
            verify(*self.args)

    def test_bad_records(self):
        record = json.loads(self.path.read_bytes())
        for key, value, reason in (
            ("case", "P002.01", "mapping"), ("pocket", "C002.10", "mapping"),
            ("result", "failed", "replay"), ("replay", "failed", "replay"),
            ("mutation_detected", " ", "negative control"), ("decision", {}, "incomplete"),
            ("fixture", {"name": "other"}, "input digest"), ("decision", {"id": 2}, "decisions changed"),
        ):
            with self.subTest(key=key, value=value), self.assertRaisesRegex(ValueError, reason):
                self.path.write_bytes(json.dumps({**record, key: value}).encode())
                verify(*self.args)

    def test_duplicate_and_missing_second_decision(self):
        duplicate = self.path.with_name("other.json")
        duplicate.write_bytes(self.path.read_bytes())
        with self.assertRaisesRegex(ValueError, "P002.10"):
            verify(*self.args)
        duplicate.unlink()
        self.path.unlink()
        with self.assertRaisesRegex(ValueError, "P002.10"):
            verify(*self.args)
