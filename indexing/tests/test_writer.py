"""Generalization across source, lifecycle, retry and maintenance boundaries."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from indexing import index_projection
from indexing.examples import find, row
from indexing.model import scope
from indexing.store import open_store, deliver


def delayed(*items):
    return dict(revisions=list(items), faults=[dict(position=len(items), fail="defer")])


class Documents(unittest.TestCase):
    def test_exact_scope_and_lossless_fields(self):
        a = row(lot="01", title="गृह-निर्माण RFP", extra={"corr": "Line V"},
                reference="A.1-04", estimate_inr=0)
        b = row(lot="1", reference="A.1-04")
        siblings = [row(tenant="west"), row(source_id="B"), row(selector="backup")]
        panel = dict(revisions=[a, b, *siblings], queries=[
            find(a, q="गृह निर्माण"), find(a, reference="A.1-04"),
            find(a, reference="a.1-04"), find(a, q="RFP", lot="1")])
        snapshot = deepcopy(panel)
        out = index_projection(panel)
        self.assertEqual(snapshot, panel)
        self.assertEqual(5, len({d["key"] for d in out["documents"]}))
        self.assertEqual([["01"], ["01", "1"], [], []],
                         [[x["lot"] for x in result] for result in out["results"]])
        selected = next(d for d in out["documents"] if d["key"] == out["results"][0][0]["key"])
        self.assertEqual(0, selected["estimate_inr"])
        self.assertEqual(a["extra"], selected["extra"])
        selected["extra"].clear()
        self.assertEqual(snapshot, panel)

    def test_unknowns_and_time(self):
        item = row(deadline=None, lifecycle="unknown", reference=None,
                   publication={"basis": "Asia/Kolkata", "local": "2026-05-29T03:30"})
        out = index_projection(dict(revisions=[item], queries=[find(item, lifecycle="open")]))
        self.assertEqual([[]], out["results"])
        doc, = out["documents"]
        self.assertEqual("2026-05-28T22:00:00Z", doc["publication"]["utc"])
        self.assertIn("lifecycle_unconfirmed", doc["warnings"])
        self.assertIsNone(doc["precision"])
        self.assertIsNone(doc["deadline_utc"])

    def test_strict_input_and_record_binding(self):
        invalid = [row(revision=True), row(revision=0), row(tender_id="unknown"),
                   row(deadline="2026-02-29"), row(deadline="2026-05-15"), row(deadline=None),
                   row(lifecycle="withdrawn"), row(lifecycle="probably_open"),
                   row(estimate_inr=True), row(estimate_inr=-1), row(title="x"*9000),
                   row(publication=dict(local="2026-04-01T07:11", basis="UTC")),
                   row(source_key="unverified"), row(freeform=True), row(extra={"test": 7}),
                   row(categories=[dict(lot="B", category="works", citation="Schedule A")]),
                   row(categories=[dict(lot="A", category="mystery", citation="Schedule A")]),
                   row(locations=[dict(lot="A", key="state:S/district:K", role="issuer",
                                       citation="Head office")]), dict(revisions=[], repair=True),
                   dict(revisions=[], repair=4), dict(revisions=[], drain="yes"),
                   dict(revisions=[row()], as_of="2025-01-01T00:00:00Z")]
        for k in ("tenant", "source_id", "selector", "lot", "revision", "tender_id"):
            item = row()
            item[k] = 2 if k == "revision" else "changed"
            invalid.append(item)
        for bad in invalid:
            with self.subTest(item=str(bad)[:80]), self.assertRaises(ValueError):
                index_projection(bad)

    def test_no_access_upgrade_and_page_verification(self):
        file = dict(document="order-v3", role="specification",
                    pages=[dict(page=4, text="Stainless pipe assembly")])
        for access in ("link_only", "downloadable", "restricted", "unknown"):
            with self.assertRaises(ValueError):
                index_projection(row(documents=[dict(file, access=access)]))
        a = row(12, documents=[dict(file, access="index_text")])
        hit = dict(scope=scope(a), revision=12, document="order-v3", page=4, text="pipe")
        highlights = [hit, dict(hit, revision=11), dict(hit, page=3), dict(hit, text="steel"),
                      dict(hit, scope=dict(scope(a), tenant="another"))]
        report = index_projection(dict(revisions=[a], highlights=highlights))
        self.assertEqual(["verified", "stale_revision", "stale_pointer", "stale_pointer", "orphan"],
                         report["audit"])
        self.assertFalse(report["documents"][0]["files"][0]["downloadable"])
        self.assertFalse(report["publication_allowed"])

    def test_semantics_do_not_replace_revision_fence(self):
        a, b, c = row(6), row(7), row(8, title="Moved")
        report = index_projection(dict(revisions=[a, b, a, c]))
        writes = report["writes"]
        self.assertEqual(writes[0]["fingerprint"], writes[1]["fingerprint"])
        self.assertNotEqual(writes[2]["fingerprint"], writes[3]["fingerprint"])
        self.assertEqual(7, writes[2]["retained"])
        self.assertEqual(8, report["documents"][0]["revision"])

    def test_key_samples_and_growth(self):
        panel = dict(revisions=[], key_sample=dict(database=["B"], index=["A"]),
                     storage_sample=dict(before_bytes=18000, after_bytes=10000, added_records=4))
        result = index_projection(panel)
        self.assertEqual(["A"], result["comparison"]["orphans"])
        self.assertEqual(["B"], result["comparison"]["missing"])
        self.assertEqual(-8000, result["storage"]["growth_bytes"])


class Persistent(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.db = Path(temp.name) / "test.sqlite"

    def write(self, value):
        return index_projection(value, database=self.db)

    def test_conflicting_retry_is_not_a_correction(self):
        self.write(row(10))
        with self.assertRaises(ValueError):
            self.write(row(10, title="Different"))
        again = self.write(row(10))
        self.assertEqual("retry", again["writes"][0]["status"])
        self.assertEqual(0, self.db.stat().st_mode & 0o077)
        self.assertEqual(1, again["counts"]["index"])

    def test_interrupt_and_reopen(self):
        old = self.write(row(2))
        fail = self.write(dict(revisions=[row(3)], faults=[dict(position=1, fail="before_outbox")]))
        self.assertEqual(old["documents"], fail["documents"])
        temp = self.write(dict(revisions=[row(3)], faults=[dict(position=1, fail="temporary")]))
        self.assertEqual([], temp["documents"])
        self.assertEqual(1, temp["counts"]["withheld"])
        self.assertEqual(1, self.write(dict(revisions=[]))["counts"]["pending"])
        done = self.write(dict(revisions=[], drain=True))
        self.assertEqual(temp["writes"][0]["event"], done["retried"][0]["event"])
        self.assertEqual(3, done["documents"][0]["revision"])
        self.assertEqual([], self.write(dict(revisions=[], drain=True))["retried"])

    def test_old_worker_is_superseded_after_cancellation(self):
        old = self.write(delayed(row(4)))
        event = old["writes"][0]["event"]
        self.write(row(5))
        hidden = self.write(delayed(row(6, lifecycle="cancelled", deadline=None)))
        self.assertEqual([], hidden["documents"])
        self.assertEqual(0, hidden["counts"]["gap"])
        self.assertEqual(1, hidden["counts"]["withheld"])
        with open_store(self.db) as db:
            self.assertEqual("superseded", deliver(db, event)["status"])
        self.write(dict(revisions=[], drain=True))
        report = self.write(row(5))
        self.assertEqual([], report["documents"])
        self.assertEqual(6, report["tombstones"][0]["revision"])

    def test_generation_swap_compares_actual_contents(self):
        original = row()
        self.write(original)
        for wrong in (row(lot="C"), row(title="Edited"), row(2)):
            report = self.write(dict(revisions=[], replacement=dict(alias="new", revisions=[wrong])))
            self.assertFalse(report["replacement"]["switched"])
            self.assertEqual("initial", report["alias"])
        report = self.write(dict(revisions=[], replacement=dict(alias="new", revisions=[original])))
        self.assertTrue(report["replacement"]["switched"])
        self.assertEqual("new", self.write(row(2))["alias"])
        self.assertEqual(2, self.write(row())["documents"][0]["revision"])

    def test_repair_never_mutates_other_partition(self):
        a, b = row(tender_id="T1"), row(tender_id="T14")
        report = self.write(dict(revisions=[a, b]))
        shard = report["documents"][0]["shard"]
        self.assertNotEqual(shard, report["documents"][1]["shard"])
        with sqlite3.connect(self.db) as db:
            for op in ("DELETE", "UPDATE"):
                db.execute(f"CREATE TRIGGER guard_{op} BEFORE {op} ON copies WHEN OLD.shard != {shard}"
                           " BEGIN SELECT RAISE(ABORT, 'other partition'); END")
        panel = dict(revisions=[row(4, tender_id="T1"), row(7, tender_id="T14")],
                     faults=[dict(position=i, fail="defer") for i in (1, 2)], repair=shard)
        result = self.write(panel)
        self.assertEqual([4], [x["revision"] for x in result["documents"]])
        self.assertEqual(1, result["counts"]["pending"])
        with sqlite3.connect(self.db) as db:
            db.execute("DROP TRIGGER guard_UPDATE")
        done = self.write(dict(revisions=[], drain=True))
        self.assertEqual([4, 7], [x["revision"] for x in done["documents"]])

    def test_concurrent_writers_converge(self):
        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(self.write, [row(i) for i in (8, 1, 11, 4, 6, 13, 8, 13)]))
        final = self.write(dict(revisions=[]))
        self.assertEqual([13], [d["revision"] for d in final["documents"]])
        self.assertEqual(1, final["counts"]["outbox"])
