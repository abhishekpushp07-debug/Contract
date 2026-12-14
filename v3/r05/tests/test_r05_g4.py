"""R05 group 4 (failure exercise): A, B and A-prime runs on disposable copies."""
import hashlib
import shutil
import tempfile
import unittest
from pathlib import Path

from v3.r05 import data as D
from v3.r05 import failure as X
from v3.r05 import fixtures as F
from v3.r05.common import Rejected, digest


def damaged_binary_exercise():
    """Truncate one staged binary in its own disposable directory and try to load all of them."""
    with tempfile.TemporaryDirectory() as tmp:
        digests = {}
        for name, raw in F.binaries().items():
            (Path(tmp) / name).write_bytes(raw)
            digests[name] = hashlib.sha256(raw).hexdigest()
        X.truncate_last_block(Path(tmp) / "reader.bin")
        return X.load_binaries(tmp, digests, lambda n, r: None)


class TestR05_16(unittest.TestCase):
    """R05.16 A missing required file is named before the service may start."""

    def run_original(self, extracted=None):
        calls = []
        extracted = F.REQUIRED_PATHS if extracted is None else extracted
        result = X.missing_before_start(F.REQUIRED_PATHS, extracted, lambda: calls.append("start"))
        return result, calls

    def test_a_original(self):
        result, calls = self.run_original()
        self.assertEqual((result["ok"], result["started"], calls), (True, True, ["start"]))

    def test_b_changed(self):
        extracted = [p for p in F.REQUIRED_PATHS if p != "schemas/lot.schema.json"]
        result, calls = self.run_original(extracted)
        self.assertEqual(result["missing"], ["schemas/lot.schema.json"])
        self.assertEqual((result["reason"], result["started"], calls), ("missing_required_file", False, []))
        self.assertNotIn("schemas/notice.schema.json", result["missing"])

    def test_a_replay(self):
        first = self.run_original()
        self.test_b_changed()
        self.assertEqual(digest(self.run_original()), digest(first))


class TestR05_17(unittest.TestCase):
    """R05.17 A truncated binary fails its own digest; siblings stay loaded and unchanged."""

    def stage(self, tmp):
        digests = {}
        for name, raw in F.binaries().items():
            (Path(tmp) / name).write_bytes(raw)
            digests[name] = hashlib.sha256(raw).hexdigest()
        return digests

    def run_original(self):
        with tempfile.TemporaryDirectory() as tmp:
            digests = self.stage(tmp)
            loaded = {}
            return X.load_binaries(tmp, digests, loaded.__setitem__), sorted(loaded)

    def test_a_original(self):
        result, loaded = self.run_original()
        self.assertEqual(result, {"loaded": ["indexer.bin", "pdf.bin", "reader.bin"], "rejected": []})
        self.assertEqual(loaded, ["indexer.bin", "pdf.bin", "reader.bin"])

    def test_b_changed(self):
        with tempfile.TemporaryDirectory() as tmp:
            digests = self.stage(tmp)
            self.assertEqual(X.truncate_last_block(Path(tmp) / "reader.bin"), 468)
            loaded = {}
            result = X.load_binaries(tmp, digests, loaded.__setitem__)
            self.assertEqual(result["rejected"], [{"name": "reader.bin", "reason": "digest_mismatch", "size": 1536}])
            self.assertEqual(result["loaded"], ["indexer.bin", "pdf.bin"])
            self.assertNotIn("reader.bin", loaded)
            for name in ("indexer.bin", "pdf.bin"):
                self.assertEqual(hashlib.sha256((Path(tmp) / name).read_bytes()).hexdigest(), digests[name])

    def test_a_replay(self):
        first = self.run_original()
        self.test_b_changed()
        self.assertEqual(digest(self.run_original()), digest(first))


class TestR05_18(unittest.TestCase):
    """R05.18 An interrupted migration leaves the prior snapshot readable at its schema."""

    def run_original(self, stop_after=None):
        with tempfile.TemporaryDirectory() as tmp:
            snapshot = Path(tmp) / "snapshot.sqlite"
            D.create_store(snapshot, "snapshot", F.sample_records())
            return X.interrupted_migration(snapshot, tmp, stop_after=stop_after)

    def test_a_original(self):
        result = self.run_original()
        self.assertEqual((result["interrupted"], result["applied"]), (False, ["2", "3"]))
        self.assertEqual((result["snapshot_after"]["version"], result["clone"]["version"]), (1, 3))

    def test_b_changed(self):
        base = self.run_original()
        result = self.run_original(stop_after="2")
        self.assertEqual((result["interrupted"], result["applied"]), (True, ["2"]))
        self.assertEqual(result["snapshot_after"], result["snapshot_before"])
        self.assertEqual(result["snapshot_after"]["version"], 1)
        self.assertEqual(result["snapshot_rows"], 4)
        self.assertEqual(result["clone"]["version"], 2)
        self.assertEqual(result["snapshot_before"], base["snapshot_before"])

    def test_a_replay(self):
        first = self.run_original()
        self.run_original(stop_after="2")
        self.assertEqual(digest(self.run_original()), digest(first))


class TestR05_19(unittest.TestCase):
    """R05.19 Replaying a batch after a failed write stores each record exactly once."""

    def run_original(self, tmp):
        con = X.open_batch_store(Path(tmp) / "batch.sqlite")
        written = X.apply_batch(con, F.batch())
        result = (written, X.counts(con))
        con.close()
        return result

    def test_a_original(self):
        with tempfile.TemporaryDirectory() as tmp:
            written, counts = self.run_original(tmp)
        self.assertEqual(written, 3)
        self.assertEqual(counts, {"S1|1": 1, "S1|2": 1, "S2|1": 1})

    def test_b_changed(self):
        with tempfile.TemporaryDirectory() as tmp:
            con = X.open_batch_store(Path(tmp) / "batch.sqlite")
            X.apply_batch(con, [F.PRIOR])
            prior = con.execute("SELECT body FROM records WHERE source_key='S0'").fetchone()
            with self.assertRaises(Rejected) as failed:
                X.apply_batch(con, F.batch(), fail_after=1)
            self.assertEqual(failed.exception.detail, {"committed_through": 1})
            self.assertEqual(X.counts(con), {"S0|1": 1, "S1|1": 1})
            self.assertEqual(X.apply_batch(con, F.batch()), 2)
            self.assertEqual(X.counts(con), {"S0|1": 1, "S1|1": 1, "S1|2": 1, "S2|1": 1})
            self.assertEqual(con.execute("SELECT body FROM records WHERE source_key='S0'").fetchone(), prior)
            con.close()

    def test_a_replay(self):
        with tempfile.TemporaryDirectory() as tmp:
            first = self.run_original(tmp)
        with tempfile.TemporaryDirectory() as tmp:
            again = self.run_original(tmp)
            con = X.open_batch_store(Path(tmp) / "batch.sqlite")
            self.assertEqual(X.apply_batch(con, F.batch()), 0)
            self.assertEqual(X.counts(con), first[1])
            con.close()
        self.assertEqual(digest(again), digest(first))


class TestR05_20(unittest.TestCase):
    """R05.20 Original source digests still match the recorded inventory after an exercise."""

    def run_original(self, tmp):
        root = F.original_sources(Path(tmp) / "original")
        recorded = X.inventory(root)
        X.make_read_only(root)
        rejected = damaged_binary_exercise()["rejected"]  # a failure exercise on a separate copy
        self.assertEqual([r["name"] for r in rejected], ["reader.bin"])
        return recorded, X.recheck_original(recorded, root)

    def test_a_original(self):
        with tempfile.TemporaryDirectory() as tmp:
            recorded, check = self.run_original(tmp)
        self.assertTrue(check["ok"])
        self.assertEqual(sorted(recorded), ["data/sample.json", "lib/search.ts", "schemas/notice.schema.json"])

    def test_b_changed(self):
        with tempfile.TemporaryDirectory() as tmp:
            recorded, _ = self.run_original(tmp)
            copy = Path(tmp) / "copy"
            shutil.copytree(Path(tmp) / "original", copy)
            target = copy / "data" / "sample.json"
            target.chmod(0o644)
            target.write_bytes(b'[{"id": "syn-1", "synthetic": true, "altered": 1}]\n')
            check = X.recheck_original(recorded, copy)
            self.assertEqual((check["ok"], check["changed"]), (False, ["data/sample.json"]))
            self.assertEqual((check["missing"], check["added"]), ([], []))
            self.assertTrue(X.recheck_original(recorded, Path(tmp) / "original")["ok"])

    def test_a_replay(self):
        with tempfile.TemporaryDirectory() as tmp:
            first = self.run_original(tmp)
        self.test_b_changed()
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(digest(self.run_original(tmp)), digest(first))


class TestGroupR05_4(unittest.TestCase):
    """R05-4 Corruption in any one component is quarantined and recovery is not marked complete."""

    COMPONENTS = ["schemas", "binaries", "migration", "batch", "original"]

    def exercise(self, tmp, corrupt=None):
        tmp = Path(tmp)
        status = {}
        extracted = [p for p in F.REQUIRED_PATHS if not (corrupt == "schemas" and p.startswith("schemas/lot"))]
        status["schemas"] = X.missing_before_start(F.REQUIRED_PATHS, extracted, lambda: None)["ok"]
        bins = tmp / "bins"
        bins.mkdir()
        digests = {}
        for name, raw in F.binaries().items():
            (bins / name).write_bytes(raw)
            digests[name] = hashlib.sha256(raw).hexdigest()
        if corrupt == "binaries":
            X.truncate_last_block(bins / "pdf.bin")
        status["binaries"] = not X.load_binaries(bins, digests, lambda n, r: None)["rejected"]
        snapshot = tmp / "snapshot.sqlite"
        D.create_store(snapshot, "snapshot", F.sample_records())
        mig = X.interrupted_migration(snapshot, tmp, stop_after="2" if corrupt == "migration" else None)
        status["migration"] = not mig["interrupted"] and mig["snapshot_after"] == mig["snapshot_before"]
        con = X.open_batch_store(tmp / "batch.sqlite")
        try:
            X.apply_batch(con, F.batch(), fail_after=1 if corrupt == "batch" else None)
            status["batch"] = all(c == 1 for c in X.counts(con).values()) and len(X.counts(con)) == 3
        except Rejected:
            status["batch"] = False
        con.close()
        original = F.original_sources(tmp / "original")
        recorded = X.inventory(original)
        if corrupt == "original":
            (original / "lib" / "search.ts").write_bytes(b"export const synthetic = false;\n")
        status["original"] = X.recheck_original(recorded, original)["ok"]
        return X.recovery_gate(status)

    def test_group_scenario(self):
        with tempfile.TemporaryDirectory() as tmp:
            clean = self.exercise(tmp)
        self.assertEqual(clean, {"complete": True, "quarantined": [], "verified": sorted(self.COMPONENTS)})
        for component in self.COMPONENTS:
            with tempfile.TemporaryDirectory() as tmp:
                gate = self.exercise(tmp, corrupt=component)
            self.assertFalse(gate["complete"], component)
            self.assertEqual(gate["quarantined"], [component])
            self.assertEqual(gate["verified"], sorted(set(self.COMPONENTS) - {component}))
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(digest(self.exercise(tmp)), digest(clean))
