"""R05 group 3 (data recovery): A, B and A-prime runs on synthetic SQLite stores."""
import hashlib
import sqlite3
import tempfile
import unittest
from pathlib import Path

from v3.r05 import data as D
from v3.r05 import fixtures as F
from v3.r05.common import Rejected, digest


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class TestR05_11(unittest.TestCase):
    """R05.11 The restored sample contains only records in the permitted snapshot."""

    def run_original(self, tmp, name="restored.sqlite"):
        path = Path(tmp) / name
        result = D.restore_sample(F.sample_records(), F.allowlist(), path, "restored-copy")
        return result, D.read_records(path)

    def test_a_original(self):
        with tempfile.TemporaryDirectory() as tmp:
            result, rows = self.run_original(tmp)
        self.assertEqual(result["records"], 4)
        self.assertEqual([D.record_key(r) for r in rows], F.allowlist())

    def test_b_changed(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.run_original(tmp, "earlier.sqlite")
            earlier = sha(Path(tmp) / "earlier.sqlite")
            target = Path(tmp) / "restored.sqlite"
            with self.assertRaises(Rejected) as refused:
                D.restore_sample(F.sample_records() + [F.OUT_OF_SCOPE], F.allowlist(), target, "restored-copy")
            self.assertEqual(refused.exception.reason, "out_of_scope_record")
            self.assertEqual(refused.exception.detail, ["portal-c.invalid|X9|1"])
            self.assertFalse(target.exists())
            self.assertEqual(sha(Path(tmp) / "earlier.sqlite"), earlier)

    def test_a_replay(self):
        with tempfile.TemporaryDirectory() as tmp:
            first = self.run_original(tmp, "one.sqlite")
            again = self.run_original(tmp, "two.sqlite")
        self.assertEqual(digest(again), digest(first))


class TestR05_12(unittest.TestCase):
    """R05.12 Migrations change the restored copy while the source store stays intact."""

    def stores(self, tmp):
        source, copy = Path(tmp) / "source.sqlite", Path(tmp) / "copy.sqlite"
        D.create_store(source, "source-store", F.sample_records())
        D.copy_store(source, copy)
        con = sqlite3.connect(copy)
        with con:
            con.execute("UPDATE store_meta SET value='restored-copy' WHERE key='store_id'")
        con.close()
        return source, copy

    def run_original(self):
        with tempfile.TemporaryDirectory() as tmp:
            source, copy = self.stores(tmp)
            return D.migrate_copy(source, copy, "restored-copy", "source-store")

    def test_a_original(self):
        result = self.run_original()
        self.assertEqual(result["applied"], ["2", "3"])
        self.assertEqual((result["source_schema"]["version"], result["target_schema"]["version"]), (1, 3))

    def test_b_changed(self):
        with tempfile.TemporaryDirectory() as tmp:
            source, copy = self.stores(tmp)
            before_source, before_copy = D.schema_hash(source), D.schema_hash(copy)
            with self.assertRaises(Rejected) as refused:
                D.migrate_copy(source, source, "source-store", "source-store", dry_run=True)
            self.assertEqual(refused.exception.reason, "target_is_source")
            self.assertEqual(D.schema_hash(source), before_source)
            self.assertEqual(D.schema_hash(copy), before_copy)
            self.assertEqual(len(D.read_records(source)), 4)

    def test_a_replay(self):
        first = self.run_original()
        self.test_b_changed()
        self.assertEqual(digest(self.run_original()), digest(first))


# Original parent export written out literally, independent of the restored lot rows (synthetic).
ORIGINAL_EXPORT = {"N1|r1|01": ["N1", "r1"], "N1|r1|02": ["N1", "r1"], "N2|r1|01": ["N2", "r1"]}


class TestR05_13(unittest.TestCase):
    """R05.13 Each restored lot points to its own notice and revision."""

    def run_original(self, lots=None, export=None):
        lots = lots if lots is not None else F.lots()
        rebuilt = D.rebuild_lot_parents(F.revisions(), lots)
        return rebuilt, D.compare_parents(rebuilt["parents"], ORIGINAL_EXPORT if export is None else export)

    def test_a_original(self):
        rebuilt, check = self.run_original()
        self.assertTrue(check["ok"])
        self.assertEqual(rebuilt["parents"]["N1|r1|02"], ["N1", "r1"])
        self.assertEqual(rebuilt["orphans"], [])

    def test_b_changed(self):
        base, _ = self.run_original()
        rebuilt, check = self.run_original(F.lots() + [F.REUSED_LOT],
                                           dict(ORIGINAL_EXPORT, **{"N1|r2|01": ["N1", "r2"]}))
        self.assertTrue(check["ok"])
        self.assertEqual(rebuilt["parents"]["N1|r2|01"], ["N1", "r2"])
        self.assertEqual(rebuilt["parents"]["N1|r1|01"], ["N1", "r1"])
        self.assertEqual(len(rebuilt["parents"]), 4)
        self.assertEqual(rebuilt["parents"]["N2|r1|01"], base["parents"]["N2|r1|01"])
        # A lot whose revision r9 was not restored is an orphan and the comparison shows it missing.
        orphan = {"notice_id": "N1", "revision_id": "r9", "lot": "03"}
        rebuilt, check = self.run_original(F.lots() + [orphan], dict(ORIGINAL_EXPORT, **{"N1|r9|03": ["N1", "r9"]}))
        self.assertEqual(rebuilt["orphans"], ["N1|r9|03"])
        self.assertNotIn("N1|r9|03", rebuilt["parents"])
        self.assertEqual(check, {"ok": False, "differs": ["N1|r9|03"]})
        self.assertEqual(rebuilt["parents"], base["parents"])

    def test_a_replay(self):
        first = self.run_original()
        self.run_original(F.lots() + [F.REUSED_LOT])
        self.assertEqual(digest(self.run_original()), digest(first))


class TestR05_14(unittest.TestCase):
    """R05.14 A search rebuilt from records finds the sample notices without cached segments."""

    def run_original(self, with_segments=True):
        index = D.recover_search(F.search_bundle(with_segments))
        return index, {q: D.query(index, q) for q in F.SAMPLE_QUERIES}

    def test_a_original(self):
        index, hits = self.run_original()
        self.assertEqual(hits, F.SAMPLE_QUERIES)
        self.assertEqual(index["used_segments"], 0)

    def test_b_changed(self):
        base, _ = self.run_original()
        bundle = F.search_bundle(with_segments=False)
        self.assertNotIn("segments", bundle)
        index, hits = self.run_original(with_segments=False)
        self.assertEqual(hits, F.SAMPLE_QUERIES)
        self.assertEqual(index["digest"], base["digest"])
        self.assertEqual(bundle["records"], F.sample_records())

    def test_a_replay(self):
        first = self.run_original()
        self.run_original(with_segments=False)
        self.assertEqual(digest(self.run_original()), digest(first))


class TestR05_15(unittest.TestCase):
    """R05.15 Equal row totals still fail when one restored record changed."""

    def run_original(self):
        return D.verify_rows(F.sample_records(), F.sample_records())

    def test_a_original(self):
        self.assertEqual(self.run_original(), {"ok": True, "counts": [4, 4], "changed": [], "missing": [],
                                               "extra": []})

    def test_b_changed(self):
        restored = F.sample_records()
        restored[2]["deadline"] = "2026-06-29T15:00"
        result = D.verify_rows(F.sample_records(), restored)
        self.assertEqual(result["counts"], [4, 4])
        self.assertEqual(result["changed"], ["portal-b.invalid|N2|1"])
        self.assertFalse(result["ok"])
        a, b = D.row_hashes(F.sample_records()), D.row_hashes(restored)
        self.assertEqual({k: v for k, v in a.items() if k != "portal-b.invalid|N2|1"},
                         {k: v for k, v in b.items() if k != "portal-b.invalid|N2|1"})

    def test_a_replay(self):
        first = self.run_original()
        self.test_b_changed()
        self.assertEqual(digest(self.run_original()), digest(first))


class TestGroupR05_3(unittest.TestCase):
    """R05-3 An interrupted import leaves the last good snapshot usable."""

    def scenario(self, tmp, interrupt):
        good = F.sample_records()[:3]
        current = D.import_snapshot(tmp, "s1", good, [D.record_key(r) for r in good], "snapshot-1")
        before = sha(current)
        outcome = None
        try:
            D.import_snapshot(tmp, "s2", F.sample_records(), F.allowlist(), "snapshot-2",
                              fail_after=2 if interrupt else None)
        except Rejected as error:
            outcome = error.reason
        rows = D.read_records(Path(tmp) / "current.sqlite")
        index = D.recover_search({"records": rows})
        lots = D.rebuild_lot_parents(F.revisions(), F.lots())
        return {"outcome": outcome, "unchanged": sha(current) == before, "rows": D.verify_rows(good, rows),
                "museum": D.query(index, "museum"), "lots": D.compare_parents(lots["parents"],
                                                                               F.lot_export(F.lots()))["ok"],
                "count": len(rows)}

    def test_group_scenario(self):
        with tempfile.TemporaryDirectory() as tmp:
            broken = self.scenario(tmp, interrupt=True)
        self.assertEqual(broken["outcome"], "import_interrupted")
        self.assertTrue(broken["unchanged"])
        self.assertTrue(broken["rows"]["ok"])
        self.assertEqual((broken["museum"], broken["lots"], broken["count"]), (["N2"], True, 3))
        with tempfile.TemporaryDirectory() as tmp:
            replay = self.scenario(tmp, interrupt=False)
        self.assertIsNone(replay["outcome"])
        self.assertEqual(replay["count"], 4)
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(digest(self.scenario(tmp, interrupt=False)), digest(replay))
