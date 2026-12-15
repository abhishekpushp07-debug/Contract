"""R26 group 1 (read model): A, B and A-prime runs on synthetic revisions."""
import json
import tempfile
import unittest
from pathlib import Path

from v3.r26 import fixtures as F
from v3.r26 import readmodel as R
from v3.r26.core import Rejected, digest

BUILT = "2026-12-14T10:00:00Z"
NEXT_DAY = "2026-12-15T10:00:00Z"


class TestR26_01(unittest.TestCase):
    """R26.01 A newer draft never displaces the verified published revision."""

    def run_original(self):
        return R.current_projection(F.g1_revisions())

    def test_a_original(self):
        projection = self.run_original()
        self.assertEqual(sorted(projection), ["N1", "N2"])
        self.assertEqual((projection["N1"]["seq"], projection["N1"]["verification"]), (1, "verified"))
        self.assertEqual(projection["N2"]["seq"], 3)

    def test_b_changed(self):
        base = self.run_original()
        changed = R.current_projection(F.g1_revisions() + [F.g1_draft()])
        self.assertEqual(changed["N1"]["seq"], 1)
        self.assertEqual(changed["N1"]["title"], "Construction of boundary wall")
        self.assertNotIn("culvert", json.dumps(changed))
        self.assertEqual(digest(changed["N2"]), digest(base["N2"]))
        # A verified draft is still a draft: publication state alone keeps it out.
        verified_draft = F.revision("N1", 2, "Construction of boundary wall and culvert", [("01", "x")],
                                    verification="verified", publication="draft")
        self.assertEqual(R.current_projection(F.g1_revisions() + [verified_draft])["N1"]["seq"], 1)
        # A newer verified publication still advances the projection.
        newer = F.revision("N1", 4, "Construction of boundary wall (revised)", [("01", "Boundary wall")])
        self.assertEqual(R.current_projection(F.g1_revisions() + [F.g1_draft(), newer])["N1"]["seq"], 4)

    def test_a_replay(self):
        first = self.run_original()
        R.current_projection(F.g1_revisions() + [F.g1_draft()])
        again = self.run_original()
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(len(again), 2)


class TestR26_02(unittest.TestCase):
    """R26.02 Type codes map to canonical types, each checked against a labelled example."""

    def run_original(self):
        labelled = F.labelled_types()
        return R.check_type_fixtures(R.TYPE_MAP, labelled), R.index_types(labelled)

    def test_a_original(self):
        report, index = self.run_original()
        self.assertEqual(report["missing"], [])
        self.assertEqual(report["wrong"], [])
        self.assertEqual(len(report["ok"]), 7)
        self.assertEqual(R.by_type(index, "limited_tender"), ["T-LT"])
        with self.assertRaises(Rejected) as refused:
            R.classify("ZZ")
        self.assertEqual(refused.exception.reason, "unsupported_type_code")

    def test_b_changed(self):
        _, base = self.run_original()
        index = R.index_types(F.labelled_types() + F.twin_titles())
        self.assertEqual(R.by_type(index, "open_tender"), ["T-OT", "X1"])
        self.assertEqual(R.by_type(index, "limited_tender"), ["T-LT", "X2"])
        report = R.check_type_fixtures(R.TYPE_MAP, F.labelled_types() + F.twin_titles())
        self.assertEqual((report["missing"], report["wrong"], len(report["ok"])), ([], [], 9))
        self.assertEqual({k: index[k] for k in base}, base)
        partial = {k: v for k, v in R.TYPE_MAP.items()}
        partial["CN"] = "corrigendum_notice"
        self.assertEqual(R.check_type_fixtures(partial, F.labelled_types())["missing"], ["CN"])

    def test_a_replay(self):
        first = self.run_original()
        R.index_types(F.labelled_types() + F.twin_titles())
        again = self.run_original()
        self.assertEqual(digest(again), digest(first))


class TestR26_03(unittest.TestCase):
    """R26.03 Lots keyed by notice and lot ID find their own parent when lot numbers repeat."""

    def run_original(self):
        notices = F.g1_lot_notices()
        return notices, R.index_lots(notices)

    def test_a_original(self):
        notices, docs = self.run_original()
        self.assertEqual(sorted(docs), [("N1", "01"), ("N1", "02"), ("N2", "02")])
        hit = R.search_lots(docs, "boundary wall")
        self.assertEqual(hit, [("N1", "01")])
        self.assertEqual(R.parent_of(docs, notices, hit[0])["notice_id"], "N1")

    def test_b_changed(self):
        notices = F.g1_lot_change()
        docs = R.index_lots(notices)
        self.assertEqual(len(docs), 4)
        hit = R.search_lots(docs, "culvert")
        self.assertEqual(hit, [("N2", "01")])
        self.assertEqual(R.parent_of(docs, notices, hit[0]),
                         {"notice_id": "N2", "title": "Repair of rural road"})
        self.assertEqual(R.parent_of(docs, notices, ("N1", "01")),
                         {"notice_id": "N1", "title": "Construction of boundary wall"})
        self.assertEqual(docs[("N1", "01")]["title"], "Boundary wall at block office")
        with self.assertRaises(Rejected) as refused:
            R.index_lots(notices + [F.revision("N2", 3, "Repair of rural road", [("01", "Again")])])
        self.assertEqual(refused.exception.reason, "duplicate_lot_key")

    def test_a_replay(self):
        _, first = self.run_original()
        R.index_lots(F.g1_lot_change())
        _, again = self.run_original()
        flat = lambda docs: digest({"/".join(k): v for k, v in docs.items()})
        self.assertEqual(flat(again), flat(first))
        self.assertEqual(len(again), 3)


class TestR26_04(unittest.TestCase):
    """R26.04 Search documents keep the source locator and observation time across rebuilds."""

    def run_original(self, built=BUILT):
        return [R.search_document(rev, lot, built) for rev in F.g1_revisions() for lot in rev["lots"]]

    def test_a_original(self):
        docs = self.run_original()
        self.assertEqual(docs[0]["evidence"]["locator"], "https://records.example.invalid/N1/r1.pdf#page=1")
        self.assertEqual(docs[0]["observed_at"], "2026-06-01T10:00:00+05:30")
        self.assertEqual(docs[1]["observed_at"], "2026-06-02T11:30:00+05:30")
        self.assertEqual(docs[0]["built_at"], BUILT)

    def test_b_changed(self):
        base = self.run_original()
        later = self.run_original(NEXT_DAY)
        self.assertEqual([d["built_at"] for d in later], [NEXT_DAY, NEXT_DAY])
        self.assertEqual([d["observed_at"] for d in later], [d["observed_at"] for d in base])
        self.assertEqual([d["evidence"] for d in later], [d["evidence"] for d in base])
        self.assertEqual([d["content_digest"] for d in later], [d["content_digest"] for d in base])
        self.assertNotEqual(later[0]["observed_at"], NEXT_DAY)

    def test_a_replay(self):
        first = self.run_original()
        self.run_original(NEXT_DAY)
        self.assertEqual(digest(self.run_original()), digest(first))


class TestR26_05(unittest.TestCase):
    """R26.05 Batches with an unsupported schema major are refused without touching the index."""

    def run_original(self):
        index = R.SearchIndex()
        return index, index.accept_batch(F.batch("b1", "2.1", F.g1_revisions()), BUILT)

    def test_a_original(self):
        index, result = self.run_original()
        self.assertEqual(result, {"decision": "accepted", "batch": "b1", "notices": ["N1", "N2"]})
        self.assertEqual(sorted(index.docs), ["N1/01", "N2/01"])

    def test_b_changed(self):
        index, _ = self.run_original()
        before = index.visible_digest()
        sibling = dict(index.docs["N2/01"])
        newer = [F.revision("N1", 5, "Construction of boundary wall phase two", [("01", "Phase two wall")])]
        result = index.accept_batch(F.batch("b2", "3.0", newer), BUILT)
        self.assertEqual(result, {"decision": "rejected", "reason": "unsupported_schema_major", "batch": "b2"})
        self.assertEqual(index.visible_digest(), before)
        self.assertEqual(index.docs["N2/01"], sibling)
        self.assertEqual(index.search("phase two"), [])
        self.assertEqual(index.accepted, ["b1"])
        for bad, reason in (("three", "invalid_schema_version"), (None, "invalid_schema_version")):
            self.assertEqual(index.accept_batch(F.batch("b3", bad, newer), BUILT)["reason"], reason)
        self.assertEqual(index.accept_batch(F.batch("b4", "2.9", newer), BUILT)["decision"], "accepted")
        self.assertEqual(index.search("phase two"), ["N1/01"])

    def test_a_replay(self):
        first_index, first = self.run_original()
        self.test_b_changed()
        index, again = self.run_original()
        self.assertEqual(again, first)
        self.assertEqual(index.visible_digest(), first_index.visible_digest())
        self.assertEqual(index.accepted, ["b1"])


class TestGroupR26_1(unittest.TestCase):
    """R26-1 Draft or unverified revisions stay out of published search; replay and private diff kept."""

    def publish(self, revisions):
        index = R.SearchIndex()
        decision = index.accept_batch(F.batch("g1", "2.0", revisions), BUILT)
        return index, decision

    def test_scenario(self):
        base, _ = self.publish(F.g1_lot_notices())
        before = {k: d["content_digest"] for k, d in base.docs.items()}
        draft = F.revision("N2", 9, "Repair of rural road", [("01", "Culvert near rural road"),
                                                             ("02", "Rural road repair stretch A")],
                           verification="verified", publication="draft")
        unverified = F.g1_draft()
        changed, decision = self.publish(F.g1_lot_notices() + [draft, unverified])
        self.assertEqual(decision["notices"], ["N1", "N2"])
        self.assertEqual(changed.search("culvert"), [])
        self.assertEqual(changed.docs["N2/02"]["seq"], 3)
        self.assertEqual(R.index_types(F.g1_lot_notices() + [draft]), {"N1": "open_tender", "N2": "open_tender"})
        self.assertEqual(R.search_lots(R.index_lots(R.current_projection(F.g1_lot_notices() + [draft]).values()),
                                       "culvert"), [])
        self.assertEqual(changed.docs["N1/01"]["evidence"]["locator"],
                         "https://records.example.invalid/N1/r1.pdf#page=1")
        after = {k: d["content_digest"] for k, d in changed.docs.items()}
        diff = R.diff_record(before, after)
        self.assertEqual(diff, {"added": [], "removed": [], "changed": []})
        refused = changed.accept_batch(F.batch("g2", "1.4", [draft]), BUILT)
        self.assertEqual(refused["reason"], "unsupported_schema_major")
        replay, _ = self.publish(F.g1_lot_notices())
        self.assertEqual(replay.visible_digest(), base.visible_digest())
        with tempfile.TemporaryDirectory() as private:
            record = Path(private) / "r26-1-review.json"
            record.write_text(json.dumps({"check": "R26-1", "diff": diff, "replay_digest": replay.visible_digest(),
                                          "review": "awaiting independent V3 reviewer", "synthetic": True}))
            self.assertEqual(json.loads(record.read_text())["diff"], diff)


if __name__ == "__main__":
    unittest.main()
