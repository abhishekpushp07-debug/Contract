"""R26 group 5 (safe replacement): A, B and A-prime runs on synthetic index versions and aliases."""
import json
import tempfile
import unittest
from pathlib import Path

from v3.r26 import fixtures as F
from v3.r26 import replacement as X
from v3.r26.core import Rejected, digest

OLD_OBSERVED = "2026-12-11T21:00:00+00:00"
NEW_OBSERVED = "2026-12-12T21:00:00+00:00"


def serving_catalog():
    catalog = X.Catalog()
    X.build(catalog, "v1", F.g5_rows(), OLD_OBSERVED, "2026-12-12T02:00:00Z")
    decision = X.promote(catalog, "v1", F.g5_rows(), F.g5_pinned(), "2026-12-12T03:00:00Z")
    assert decision["decision"] == "switched"
    return catalog


def switched_catalog():
    catalog = serving_catalog()
    X.build(catalog, "v2", F.g5_rows("new"), NEW_OBSERVED, "2026-12-13T02:00:00Z")
    decision = X.promote(catalog, "v2", F.g5_rows("new"), F.g5_pinned(), "2026-12-13T03:00:00Z")
    assert decision["decision"] == "switched"
    return catalog


class TestR26_21(unittest.TestCase):
    """R26.21 A partial build in its own namespace is never visible through the serving alias."""

    def test_a_original(self):
        catalog = serving_catalog()
        manifest = X.build(catalog, "v2", F.g5_rows("new"), NEW_OBSERVED, "2026-12-13T02:00:00Z")
        self.assertEqual((manifest["complete"], manifest["done"]), (True, ["bihar", "central", "meghalaya"]))
        self.assertEqual(catalog.resolve(), "v1")
        self.assertEqual(X.promote(catalog, "v2", F.g5_rows("new"), F.g5_pinned(), "t")["serving"], "v2")
        self.assertEqual(X.search(catalog, "roof", limit=10)["total"], 4)

    def test_b_changed(self):
        catalog = serving_catalog()
        before = X.search(catalog, "roof", limit=10)
        seen = []
        observe = lambda channel, n: seen.append((channel, n, X.search(catalog, "roof", limit=10)))
        with self.assertRaises(X.Interrupted):
            X.build(catalog, "v2", F.g5_rows("new"), NEW_OBSERVED, "2026-12-13T02:00:00Z", stop_after=4,
                    on_row=observe)
        self.assertEqual([(c, n) for c, n, _ in seen], [("bihar", 1), ("bihar", 2), ("bihar", 3), ("central", 4)])
        self.assertTrue(all(result == before for _, _, result in seen))
        self.assertEqual(catalog.manifest("v2")["done"], ["bihar"])
        self.assertFalse(catalog.manifest("v2")["complete"])
        refused = X.promote(catalog, "v2", F.g5_rows("new"), F.g5_pinned(), "t")
        self.assertEqual(refused, {"decision": "refused", "reason": "incomplete_build", "serving": "v1"})
        self.assertEqual(X.search(catalog, "roof", limit=10), before)
        self.assertEqual(catalog.manifest("v1")["digest"], X.visible_digest(F.g5_rows()))

    def test_a_replay(self):
        first = serving_catalog()
        self.test_b_changed()
        again = serving_catalog()
        self.assertEqual(again.manifest("v1"), first.manifest("v1"))
        self.assertEqual(again.switches, first.switches)
        self.assertEqual(len(again.switches), 1)


class TestR26_22(unittest.TestCase):
    """R26.22 Bucket counts by channel and status expose moves hidden by equal totals."""

    def test_a_original(self):
        self.assertEqual(X.compare_counts(F.g5_rows(), F.g5_rows()), [])

    def test_b_changed(self):
        moved = F.g5_rows()
        moved[4] = dict(moved[4], channel="bihar")
        self.assertEqual(len(moved), len(F.g5_rows()))
        self.assertEqual(X.compare_counts(F.g5_rows(), moved), [
            {"channel": "bihar", "status": "active", "source": 1, "index": 2},
            {"channel": "meghalaya", "status": "active", "source": 1, "index": 0}])
        status = F.g5_rows()
        status[3] = dict(status[3], status="active")
        self.assertEqual(X.compare_counts(F.g5_rows(), status), [
            {"channel": "bihar", "status": "active", "source": 1, "index": 2},
            {"channel": "bihar", "status": "cancelled", "source": 1, "index": 0}])
        catalog = serving_catalog()
        X.build(catalog, "v2", moved, NEW_OBSERVED, "t")
        refused = X.promote(catalog, "v2", F.g5_rows(), F.g5_pinned(), "t")
        self.assertEqual((refused["reason"], refused["serving"]), ("count_mismatch", "v1"))

    def test_a_replay(self):
        rows = F.g5_rows()
        first = digest(sorted(X.bucket_counts(rows).items()))
        moved = [dict(r, channel="bihar") for r in rows]
        self.assertEqual(len(X.compare_counts(rows, moved)), 3)
        self.assertEqual(X.compare_counts(rows, F.g5_rows()), [])
        self.assertEqual(X.bucket_counts(rows), {("bihar", "active"): 1, ("bihar", "cancelled"): 1,
                                                 ("central", "active"): 2, ("meghalaya", "active"): 1})
        self.assertEqual(digest(sorted(X.bucket_counts(rows).items())), first)


class TestR26_23(unittest.TestCase):
    """R26.23 Pinned reference, scope and district triples gate promotion."""

    def test_a_original(self):
        self.assertEqual(X.check_known(F.g5_rows(), F.g5_pinned()), [])

    def test_b_changed(self):
        rows = F.g5_rows()
        rows[0] = dict(rows[0], districts=["Kanpur Nagar"], state="Uttar Pradesh")
        failures = X.check_known(rows, F.g5_pinned())
        self.assertEqual(failures, [{"reference": "CPW/EE/12/2026-27",
                                     "expected": {"scopes": ["national"], "districts": ["Darbhanga"]},
                                     "observed": {"scopes": ["national"], "districts": ["Kanpur Nagar"]}}])
        catalog = serving_catalog()
        X.build(catalog, "v2", rows, NEW_OBSERVED, "t")
        refused = X.promote(catalog, "v2", rows, F.g5_pinned(), "t")
        self.assertEqual((refused["reason"], refused["serving"]), ("known_query_mismatch", "v1"))
        self.assertEqual([f["reference"] for f in refused["failures"]], ["CPW/EE/12/2026-27"])

    def test_a_replay(self):
        rows = F.g5_rows()
        self.assertEqual(len(X.check_known([dict(r, districts=[]) for r in rows], F.g5_pinned())), 2)
        self.assertEqual(X.check_known(rows, F.g5_pinned()), [])
        self.assertEqual(digest(rows), digest(F.g5_rows()))


class TestR26_24(unittest.TestCase):
    """R26.24 One request reads one version for count, cards and later pages."""

    def staged(self):
        catalog = serving_catalog()
        X.build(catalog, "v2", F.g5_rows("new"), NEW_OBSERVED, "2026-12-13T02:00:00Z")
        return catalog

    def test_a_original(self):
        catalog = self.staged()
        first = X.search(catalog, "roof", limit=2)
        self.assertEqual((first["version"], first["total"]), ("v1", 3))
        self.assertEqual([c["doc_id"] for c in first["cards"]], ["B1/01", "C1/01"])
        second = X.search(catalog, "roof", limit=2, cursor=first["next"])
        self.assertEqual([c["doc_id"] for c in second["cards"]], ["C2/01"])
        self.assertIsNone(second["next"])

    def test_b_changed(self):
        catalog = serving_catalog()
        # v2 also re-spaces B1/01's reference (same lookup key, so the pinned check passes), so a card read
        # from v2 after the switch differs from the v1 document even though doc_id and the request label agree.
        edited = F.g5_rows("new")
        edited[2]["reference"] = "NIT-04 / 2026-27"
        X.build(catalog, "v2", edited, NEW_OBSERVED, "2026-12-13T02:00:00Z")
        flip = lambda: X.promote(catalog, "v2", F.g5_rows("new"), F.g5_pinned(), "2026-12-13T03:00:00Z")
        first = X.search(catalog, "roof", limit=2, between=flip)
        self.assertEqual(catalog.resolve(), "v2")
        self.assertEqual((first["version"], first["total"]), ("v1", 3))
        v1 = catalog.versions["v1"]["docs"]
        self.assertEqual(first["cards"], [{"doc_id": k, "version": "v1", "reference": v1[k]["reference"]}
                                          for k in ("B1/01", "C1/01")])
        self.assertEqual(first["cards"][0]["reference"], "NIT-04/2026-27")
        second = X.search(catalog, "roof", limit=2, cursor=first["next"])
        self.assertEqual(([c["doc_id"] for c in second["cards"]], second["version"]), (["C2/01"], "v1"))
        fresh = X.search(catalog, "roof", limit=10)
        self.assertEqual((fresh["version"], fresh["total"]), ("v2", 4))
        self.assertIn("B3/01", [c["doc_id"] for c in fresh["cards"]])
        self.assertEqual(fresh["cards"][0], {"doc_id": "B1/01", "version": "v2", "reference": "NIT-04 / 2026-27"})
        with self.assertRaises(Rejected):
            X.search(catalog, "hostel", cursor=first["next"])

    def test_a_replay(self):
        first = X.search(self.staged(), "roof", limit=2)
        self.test_b_changed()
        again = X.search(self.staged(), "roof", limit=2)
        self.assertEqual(digest(again), digest(first))
        self.assertEqual((again["version"], again["total"]), ("v1", 3))


class TestR26_25(unittest.TestCase):
    """R26.25 A rehearsal revert serves the prior set with its own observation time."""

    def test_a_original(self):
        catalog = switched_catalog()
        drill = X.rehearse_revert(catalog, "2026-12-14T09:00:00Z")
        self.assertEqual((drill["rehearsal"], drill["serving"], drill["observed_at"]), ("v1", "v2", OLD_OBSERVED))
        reverted = X.search(catalog, "roof", limit=10, alias="rehearsal")
        self.assertEqual([c["doc_id"] for c in reverted["cards"]], ["B1/01", "C1/01", "C2/01"])
        self.assertEqual(reverted["observed_at"], OLD_OBSERVED)

    def test_b_changed(self):
        catalog = switched_catalog()
        before = X.search(serving_catalog(), "roof", limit=10)
        drill = X.rehearse_revert(catalog, "2026-12-17T09:00:00Z")
        self.assertEqual(drill["drill_clock"], "2026-12-17T09:00:00Z")
        self.assertEqual(drill["observed_at"], OLD_OBSERVED)
        self.assertEqual(drill["disclosure"], f"Showing index v1 observed {OLD_OBSERVED}")
        reverted = X.search(catalog, "roof", limit=10, alias="rehearsal")
        self.assertEqual(reverted, before)
        self.assertEqual(X.search(catalog, "roof", limit=10)["version"], "v2")
        self.assertEqual(catalog.manifest("v2")["observed_at"], NEW_OBSERVED)

    def test_a_replay(self):
        first = X.rehearse_revert(switched_catalog(), "2026-12-14T09:00:00Z")
        self.test_b_changed()
        again = X.rehearse_revert(switched_catalog(), "2026-12-14T09:00:00Z")
        self.assertEqual(again, first)
        self.assertEqual(again["observed_at"], OLD_OBSERVED)


class TestGroupR26_5(unittest.TestCase):
    """R26-5 An interrupted rebuild leaves the serving index answering as before."""

    def test_scenario(self):
        catalog = serving_catalog()
        before = X.search(catalog, "roof", limit=10)
        with self.assertRaises(X.Interrupted):
            X.build(catalog, "v2", F.g5_rows("new"), NEW_OBSERVED, "t", stop_after=5)
        partial = list(catalog.versions["v2"]["docs"].values())
        self.assertEqual(len(partial), 5)
        self.assertNotEqual(X.compare_counts(F.g5_rows("new"), partial), [])
        self.assertEqual(X.promote(catalog, "v2", F.g5_rows("new"), F.g5_pinned(), "t")["reason"], "incomplete_build")
        self.assertEqual(X.search(catalog, "roof", limit=10), before)
        self.assertEqual(X.check_known(list(catalog.versions["v1"]["docs"].values()), F.g5_pinned()), [])
        X.build(catalog, "v3", F.g5_rows("new"), NEW_OBSERVED, "t2")
        self.assertEqual(X.promote(catalog, "v3", F.g5_rows("new"), F.g5_pinned(), "t3")["serving"], "v3")
        drill = X.rehearse_revert(catalog, "2026-12-18T00:00:00Z")
        self.assertEqual((drill["rehearsal"], drill["observed_at"]), ("v1", OLD_OBSERVED))
        self.assertEqual(X.search(catalog, "roof", limit=10, alias="rehearsal"), before)
        replay = serving_catalog()
        self.assertEqual(X.search(replay, "roof", limit=10), before)
        with tempfile.TemporaryDirectory() as private:
            record = Path(private) / "r26-5-review.json"
            record.write_text(json.dumps({"check": "R26-5", "serving_before": before["version"],
                                          "drill": drill, "review": "awaiting independent V3 reviewer",
                                          "synthetic": True}))
            self.assertTrue(record.exists())


if __name__ == "__main__":
    unittest.main()
