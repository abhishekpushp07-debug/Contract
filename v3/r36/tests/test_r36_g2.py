"""R36 group 2 (change detection): A, B and A-prime runs on synthetic captures, notices and files."""
import tempfile
import unittest
from pathlib import Path

from v3.r36 import detection as D
from v3.r36 import fixtures as F
from v3.r36.core import PrivateRecord, Rejected, digest, sha


class TestR36_06(unittest.TestCase):
    """R36.06 A rotating banner changes neither the tender record nor its alert history."""

    def run_two(self, second):
        records = D.TenderRecords()
        records.observe(F.capture())
        records.observe(F.capture("TND-2"))
        out = records.observe(second)
        return out, records

    def test_a_original(self):
        out, records = self.run_two(F.capture())
        self.assertIsNone(out)
        self.assertEqual([v["version"] for v in records.versions["TND-1"]], [1])
        self.assertEqual(records.alerts, [])
        self.assertNotIn("banner", records.versions["TND-1"][0]["fields"])

    def test_b_changed(self):
        base_out, base = self.run_two(F.capture())
        out, records = self.run_two(F.capture(banner="banner-winter.jpg", rendered_at="2026-12-14T11:00:00Z"))
        self.assertIsNone(out)
        self.assertEqual(digest(records.versions), digest(base.versions))
        self.assertEqual(records.alerts, [])
        # A business change on the sibling tender still makes a version and one alert.
        made = records.observe(F.capture("TND-2", emd="300000"))
        self.assertEqual((made["version"], records.alerts[0]["tender"]), (2, "TND-2"))
        self.assertEqual(len(records.versions["TND-1"]), 1)

    def test_a_replay(self):
        first = self.run_two(F.capture())
        self.run_two(F.capture(banner="banner-winter.jpg"))
        again = self.run_two(F.capture())
        self.assertEqual(digest([again[0], again[1].versions, again[1].alerts]),
                         digest([first[0], first[1].versions, first[1].alerts]))


class TestR36_07(unittest.TestCase):
    """R36.07 Equivalent date forms yield no change after normalisation."""

    def test_a_original(self):
        self.assertEqual(D.snapshot_changes(F.notice(), F.notice(), F.RULES), [])
        snap = D.snapshot(F.notice(), F.RULES)
        self.assertEqual(snap["closing"], {"value": "2026-12-21T09:30:00Z", "precision": "minute"})
        self.assertEqual(snap["title"], "Feeder bay extension")

    def test_b_changed(self):
        changed = F.notice(closing="21 Dec 2026 3:00 PM")
        self.assertNotEqual(changed["closing"], F.notice()["closing"])
        self.assertEqual(D.snapshot_changes(F.notice(), changed, F.RULES), [])
        self.assertEqual(D.snapshot(changed, F.RULES)["opening"], D.snapshot(F.notice(), F.RULES)["opening"])
        moved = D.snapshot_changes(F.notice(), F.notice(closing="22 Dec 2026 15:00"), F.RULES)
        self.assertEqual([(c["field"], c["after"]["value"]) for c in moved], [("closing", "2026-12-22T09:30:00Z")])
        with self.assertRaises(Rejected) as refused:
            D.snapshot(F.notice(closing="21/12/2026"), dict(F.RULES, day_first=False))
        self.assertEqual(refused.exception.reason, "date_order_unknown")

    def test_a_replay(self):
        first = D.snapshot(F.notice(), F.RULES)
        D.snapshot_changes(F.notice(), F.notice(closing="21 Dec 2026 3:00 PM"), F.RULES)
        again = D.snapshot(F.notice(), F.RULES)
        self.assertEqual(digest(again), digest(first))


class TestR36_08(unittest.TestCase):
    """R36.08 A revised schedule at an unchanged address produces a distinct content digest."""

    URL = F.BASE + "files/schedule.csv"

    def run_index(self, second):
        index = D.AttachmentIndex()
        index.observe("SCH-1", self.URL, "schedule.csv", F.schedule(), True)
        index.observe("DRG-7", F.BASE + "files/sld.pdf", "sld.pdf", F.DRAWING, True)
        return index.observe("SCH-1", self.URL, "schedule.csv", second, True), index

    def test_a_original(self):
        out, index = self.run_index(F.schedule())
        self.assertEqual(out, {"ref": "SCH-1", "events": [], "sha256": sha(F.schedule())})
        with self.assertRaises(Rejected) as refused:
            index.observe("SCH-1", self.URL, "schedule.csv", F.schedule(), False)
        self.assertEqual(refused.exception.reason, "download_not_permitted")

    def test_b_changed(self):
        out, index = self.run_index(F.schedule("125"))
        self.assertEqual(out["events"], ["content_revision"])
        self.assertEqual(index.refs["SCH-1"]["contents"], [sha(F.schedule()), sha(F.schedule("125"))])
        self.assertNotEqual(sha(F.schedule("125")), sha(F.schedule()))
        self.assertEqual(index.refs["SCH-1"]["url"], self.URL)
        self.assertEqual(index.refs["DRG-7"]["contents"], [sha(F.DRAWING)])

    def test_a_replay(self):
        first = self.run_index(F.schedule())
        self.run_index(F.schedule("125"))
        again = self.run_index(F.schedule())
        self.assertEqual(digest([again[0], again[1].refs]), digest([first[0], first[1].refs]))
        self.assertEqual(len(again[1].refs["SCH-1"]["contents"]), 1)


class TestR36_09(unittest.TestCase):
    """R36.09 An unchanged attachment with a new filename keeps its existing content history."""

    def run_index(self, name):
        index = D.AttachmentIndex()
        index.observe("DRG-7", F.BASE + "files/sld.pdf", "sld.pdf", F.DRAWING, True)
        index.observe("SCH-1", F.BASE + "files/schedule.csv", "schedule.csv", F.schedule(), True)
        return index.observe("DRG-7", F.BASE + "files/sld.pdf", name, F.DRAWING, True), index

    def test_a_original(self):
        out, index = self.run_index("sld.pdf")
        self.assertEqual(out["events"], [])
        self.assertEqual(index.refs["DRG-7"]["filenames"], ["sld.pdf"])

    def test_b_changed(self):
        out, index = self.run_index("single-line-diagram-revA.pdf")
        self.assertEqual(out["events"], ["renamed"])
        self.assertEqual(index.refs["DRG-7"]["filenames"], ["sld.pdf", "single-line-diagram-revA.pdf"])
        self.assertEqual(index.refs["DRG-7"]["contents"], [sha(F.DRAWING)])
        self.assertEqual(index.refs["SCH-1"], {"url": F.BASE + "files/schedule.csv", "filenames": ["schedule.csv"],
                                               "contents": [sha(F.schedule())]})

    def test_a_replay(self):
        first = self.run_index("sld.pdf")
        self.run_index("single-line-diagram-revA.pdf")
        again = self.run_index("sld.pdf")
        self.assertEqual(digest([again[0], again[1].refs]), digest([first[0], first[1].refs]))


def _fail(path, data):
    raise OSError("synthetic evidence write failure")


class TestR36_10(unittest.TestCase):
    """R36.10 A proposed revision lacking supporting evidence leaves the previous verified version intact."""

    DIFF = {"field": "closing", "before": "2026-12-15T09:30:00Z", "after": "2026-12-21T09:30:00Z"}

    def setup_store(self, root):
        store = D.VerifiedStore(root)
        store.seed("TND-1", {"closing": "2026-12-15T09:30:00Z"})
        store.seed("TND-2", {"closing": "2026-12-18T11:30:00Z"})
        store.propose("TND-2", {"field": "emd", "before": "250000", "after": "300000"}, b"order WR-022 p2")
        return store

    def run_store(self, root, writer=None):
        store = self.setup_store(root)
        kwargs = {"write_evidence": writer} if writer else {}
        return store.propose("TND-1", self.DIFF, b"corrigendum 2 p1", **kwargs), store

    def test_a_original(self):
        with tempfile.TemporaryDirectory() as root:
            out, store = self.run_store(root)
            self.assertEqual(out, {"tender": "TND-1", "version": 2, "new": True})
            self.assertEqual(store.verified("TND-1")["evidence.bin"], b"corrigendum 2 p1")

    def test_b_changed(self):
        with tempfile.TemporaryDirectory() as root:
            store = self.setup_store(root)
            with self.assertRaises(Rejected) as refused:
                store.propose("TND-1", self.DIFF, b"corrigendum 2 p1", write_evidence=_fail)
            self.assertEqual(refused.exception.reason, "evidence_write_failed")
            self.assertEqual(store.pointer, {"TND-1": 1, "TND-2": 2})
            self.assertEqual(store.verified("TND-1"), {"snapshot.json": b'{"closing": "2026-12-15T09:30:00Z"}'})
            self.assertFalse(Path(root, "versions", "TND-1", "v2").exists())
            self.assertEqual(list(Path(root, "staging").iterdir()), [])
            self.assertEqual(store.verified("TND-2")["evidence.bin"], b"order WR-022 p2")
            with self.assertRaises(Rejected) as missing:
                store.propose("TND-1", self.DIFF, b"")
            self.assertEqual((missing.exception.reason, store.pointer["TND-1"]), ("evidence_missing", 1))

    def test_a_replay(self):
        with tempfile.TemporaryDirectory() as one, tempfile.TemporaryDirectory() as two:
            first, s1 = self.run_store(one)
            with tempfile.TemporaryDirectory() as bad:
                with self.assertRaises(Rejected):
                    self.run_store(bad, _fail)
            again, s2 = self.run_store(two)
            self.assertEqual(digest([again, {k: v.hex() for k, v in s2.verified("TND-1").items()}]),
                             digest([first, {k: v.hex() for k, v in s1.verified("TND-1").items()}]))
            self.assertEqual(s2.propose("TND-1", self.DIFF, b"corrigendum 2 p1")["new"], False)
            self.assertEqual(sorted(p.name for p in Path(two, "versions", "TND-1").iterdir()), ["v1", "v2"])


class TestGroupR36_2(unittest.TestCase):
    """R36-2 A rotating banner, reformatted date and re-downloaded same file create no new tender version."""

    def scenario(self, root, records, index, store):
        cap = F.capture(banner="banner-winter.jpg", closing="21 Dec 2026", rendered_at="2026-12-15T10:00:00Z")
        version = records.observe(cap)
        changes = D.snapshot_changes(F.notice(), F.notice(closing="21 Dec 2026 15:00"), F.RULES)
        files = index.observe("SCH-1", F.BASE + "files/schedule.csv", "schedule.csv", F.schedule(), True)
        proposal = store.propose("TND-1", {"changes": changes}, b"no evidence needed") if changes else None
        record = PrivateRecord(root)
        wrote = record.write("diff-r36-2", {"tender": "TND-1", "changes": changes, "file_events": files["events"]})
        wrote = [wrote, record.write("review-r36-2", {"new_version": version, "alerts": records.alerts,
                                                      "synthetic": True})]
        return version, changes, files, proposal, wrote

    def test_group(self):
        with tempfile.TemporaryDirectory() as root:
            records, index = D.TenderRecords(F.RULES), D.AttachmentIndex()
            store = D.VerifiedStore(Path(root, "store"))
            records.observe(F.capture())
            index.observe("SCH-1", F.BASE + "files/schedule.csv", "schedule.csv", F.schedule(), True)
            store.seed("TND-1", {"closing": "2026-12-21"})
            version, changes, files, proposal, wrote = self.scenario(root, records, index, store)
            self.assertIsNone(version)
            self.assertEqual((changes, files["events"], proposal), ([], [], None))
            self.assertEqual((len(records.versions["TND-1"]), records.alerts, store.pointer["TND-1"]), (1, [], 1))
            self.assertEqual(records.versions["TND-1"][0]["fields"]["closing"], {"value": "2026-12-21", "precision": "day"})
            # Guard check: without publisher date rules the same reformatted capture would have made version 2.
            raw = D.TenderRecords()
            raw.observe(F.capture())
            self.assertEqual(raw.observe(F.capture(banner="banner-winter.jpg", closing="21 Dec 2026"))["version"], 2)
            self.assertEqual(wrote, [True, True])
            # Replay the original unchanged: same outputs, no duplicate version, alert or record.
            again = self.scenario(root, records, index, store)
            self.assertEqual(digest(again[:4]), digest([version, changes, files, proposal]))
            self.assertEqual(again[4], [False, False])
            self.assertEqual((len(records.versions["TND-1"]), len(records.alerts)), (1, 0))


if __name__ == "__main__":
    unittest.main()
