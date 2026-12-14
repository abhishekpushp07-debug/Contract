"""R04 group 2 (offline packages): A, B and A-prime runs on synthetic packages, snapshots and candidates."""
import json
import tempfile
import unittest
from pathlib import Path

from v3.r04 import main_packages as P
from v3.r04.main_common import read_jsonl, sha256, tree_digest, tree_listing
from v3.r04.main_fixtures import write_json


class _Tmp(unittest.TestCase):
    def fresh(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return Path(tmp.name)


def _check_fixtures(root):
    write_json(root / "journey/steps.json", [{"steps": 3}, {"steps": 4}])
    write_json(root / "capacity/slots.json", [{"slots": 10}, {"slots": 5}])
    write_json(root / "journey/manifest.json", {"check": "journey", "inputs": ["steps.json"], "synthetic": True})
    write_json(root / "capacity/manifest.json", {"check": "capacity", "inputs": ["slots.json"], "synthetic": True})
    return root


class TestR04_06(_Tmp):
    """R04.06 Journey and capacity checks each name their own missing input."""

    def both(self, root):
        return [P.run_check(n, root / n / "manifest.json") for n in ("journey", "capacity")]

    def test_a_original(self):
        journey, capacity = self.both(_check_fixtures(self.fresh()))
        self.assertEqual((journey["exit"], journey["stdout"]), (0, '{"check":"journey","total":7}\n'))
        self.assertEqual((capacity["exit"], capacity["stdout"]), (0, '{"check":"capacity","total":15}\n'))
        self.assertEqual(journey["stderr"] + capacity["stderr"], "")

    def test_b_changed(self):
        root = _check_fixtures(self.fresh())
        journey_before = self.both(root)[0]
        (root / "capacity/slots.json").unlink()
        journey, capacity = self.both(root)
        self.assertEqual((capacity["exit"], capacity["missing"]), (2, ["slots.json"]))
        self.assertEqual(capacity["stderr"], "capacity: missing test input slots.json\n")
        self.assertNotIn(str(root), capacity["stderr"])
        self.assertEqual((journey["exit"], journey["stdout_digest"], journey["missing"]),
                         (0, journey_before["stdout_digest"], []))
        (root / "journey/steps.json").unlink()
        self.assertEqual(P.run_check("journey", root / "journey/manifest.json")["missing"], ["steps.json"])
        wrong = P.run_check("journey", root / "capacity/manifest.json")
        self.assertEqual((wrong["exit"], wrong["stderr"]), (2, "journey: fixture manifest belongs to another check\n"))

    def test_a_replay(self):
        first = [r["stdout_digest"] for r in self.both(_check_fixtures(self.fresh()))]
        root = _check_fixtures(self.fresh())
        listing = tree_listing(root)
        again = [r["stdout_digest"] for r in self.both(root)]
        self.assertEqual(again, first)
        self.assertEqual(tree_listing(root), listing)


def _package(root, schedule):
    active = root / "active"
    write_json(active / "schedule.json", {"cron": "15 2 * * *"})
    write_json(active / "sources.json", {"sources": ["synthetic-a", "synthetic-b"], "synthetic": True})
    write_json(root / "sample/package.json", {"name": "rehearsal-sample", "schedule": schedule, "synthetic": True})
    return active, root / "sample"


class TestR04_07(_Tmp):
    """R04.07 A sample package is rehearsed on a configuration copy; active hashes are unchanged."""

    def test_a_original(self):
        root = self.fresh()
        active, sample = _package(root, "15 2 * * *")
        before = tree_listing(active)
        result = P.rehearse_package(sample, active, root / "scratch")
        self.assertEqual((result["accepted"], result["schedule_differs"]), (True, False))
        self.assertEqual(tree_listing(active), before)

    def test_b_changed(self):
        root = self.fresh()
        active, sample = _package(root, "45 23 * * 0")
        schedule = (active / "schedule.json").read_bytes()
        sources = (active / "sources.json").read_bytes()
        result = P.rehearse_package(sample, active, root / "scratch")
        self.assertTrue(result["accepted"])
        self.assertEqual(result["schedule"], {"active": "15 2 * * *", "sample": "45 23 * * 0"})
        self.assertEqual((active / "schedule.json").read_bytes(), schedule)
        self.assertEqual((active / "sources.json").read_bytes(), sources)

        def careless(package_dir, config_dir):
            return P.default_reader(package_dir, active)
        refused = P.rehearse_package(sample, active, root / "scratch2", reader=careless)
        self.assertEqual((refused["accepted"], refused["reason"], refused["changed"]),
                         (False, "active-config-changed", ["schedule.json"]))

    def test_a_replay(self):
        runs = []
        for _ in range(2):
            root = self.fresh()
            active, sample = _package(root, "15 2 * * *")
            runs.append(P.rehearse_package(sample, active, root / "scratch"))
        self.assertEqual(runs[0], runs[1])


SNAPSHOT = [{"notice_id": "2026_NHAI_295749_1", "district_code": "D-101", "synthetic": True},
            {"notice_id": "GEM/2026/B/7987573", "district_code": "D-202", "synthetic": True}]


class TestR04_08(_Tmp):
    """R04.08 A swapped district code appears in a separate mismatch report; sources stay unchanged."""

    def snapshots(self, right_rows):
        root = self.fresh()
        return root, write_json(root / "left.json", SNAPSHOT), write_json(root / "right.json", right_rows)

    def test_a_original(self):
        root, left, right = self.snapshots(SNAPSHOT)
        result = P.compare_districts(left, right, root / "mismatch.json")
        self.assertEqual((result["write"], result["report"]["mismatches"], result["report"]["joined"]),
                         ("written", [], 2))

    def test_b_changed(self):
        swapped = [dict(SNAPSHOT[0], district_code="D-303"), SNAPSHOT[1]]
        root, left, right = self.snapshots(swapped)
        shas = [sha256(left.read_bytes()), sha256(right.read_bytes())]
        result = P.compare_districts(left, right, root / "mismatch.json")
        self.assertEqual(result["report"]["mismatches"],
                         [{"notice_id": "2026_NHAI_295749_1", "left": "D-101", "right": "D-303"}])
        self.assertEqual([sha256(left.read_bytes()), sha256(right.read_bytes())], shas)
        self.assertNotIn("GEM/2026/B/7987573", [r["notice_id"] for r in result["report"]["mismatches"]])
        self.assertEqual(json.loads((root / "mismatch.json").read_text())["mismatches"][0]["right"], "D-303")

    def test_a_replay(self):
        root, left, right = self.snapshots(SNAPSHOT)
        first = P.compare_districts(left, right, root / "mismatch.json")
        again = P.compare_districts(left, right, root / "mismatch.json")
        self.assertEqual((again["digest"], again["write"]), (first["digest"], "identical"))
        self.assertEqual(len(list(root.glob("mismatch*.json"))), 1)


def _tree(root, version):
    write_json(root / "app.json", {"version": version, "synthetic": True})
    write_json(root / "tools.json", {"tools": 8, "synthetic": True})
    return root


class TestR04_09(_Tmp):
    """R04.09 A rejected promotion leaves the previous candidate available for rollback."""

    def store_with_current(self):
        root = self.fresh()
        store = P.CandidateStore(root / "store")
        first = _tree(root / "v1", 1)
        self.assertEqual(P.promote(store, first, {"checksum": tree_digest(first)})["decision"], "promoted")
        return root, store, tree_digest(first)

    def test_a_original(self):
        root, store, v1 = self.store_with_current()
        v2 = _tree(root / "v2", 2)
        result = P.promote(store, v2, {"checksum": tree_digest(v2)})
        self.assertEqual((result["decision"], result["rollback"]), ("promoted", v1))
        self.assertEqual(tree_digest(P.rollback_target(store)), v1)

    def test_b_changed(self):
        root, store, v1 = self.store_with_current()
        v2 = _tree(root / "v2", 2)
        result = P.promote(store, v2, {"checksum": "0" * 64})
        self.assertEqual((result["decision"], result["reason"], result["current"]),
                         ("rejected", "manifest-checksum-mismatch", v1))
        target = P.rollback_target(store)
        self.assertEqual(tree_digest(target), v1)
        self.assertEqual(json.loads((target / "app.json").read_text())["version"], 1)
        self.assertEqual(sorted(p.name for p in (store.root / "candidates").iterdir()), [v1])

    def test_a_replay(self):
        outcomes = []
        for _ in range(2):
            root, store, v1 = self.store_with_current()
            v2 = _tree(root / "v2", 2)
            outcomes.append(P.promote(store, v2, {"checksum": tree_digest(v2)}))
            self.assertEqual(P.promote(store, v2, {"checksum": tree_digest(v2)})["decision"], "already-current")
            self.assertEqual(len(read_jsonl(store.root / "rollback.jsonl")), 2)
            self.assertEqual(tree_digest(P.rollback_target(store)), v1)
        self.assertEqual(outcomes[0], outcomes[1])


NOTICE = {"issuer": "Synthetic Works Division", "reference": "SWD/NIT-04/2026-27", "issued": "2026-11-20",
          "synthetic": True}


class TestR04_10(_Tmp):
    """R04.10 Two copies of one missed notice yield one review item."""

    def test_a_original(self):
        queue = self.fresh() / "queue.jsonl"
        result = P.intake(queue, NOTICE)
        self.assertEqual(result["decision"], "queued")
        self.assertEqual(len(read_jsonl(queue)), 1)

    def test_b_changed(self):
        queue = self.fresh() / "queue.jsonl"
        sibling = P.intake(queue, dict(NOTICE, reference="SWD/NIT-05/2026-27"))
        first = P.intake(queue, NOTICE)
        spaced = P.intake(queue, dict(NOTICE, reference="   SWD/NIT-04/2026-27  "))
        self.assertEqual((spaced["decision"], spaced["review_id"]), ("duplicate", first["review_id"]))
        rows = read_jsonl(queue)
        self.assertEqual(len({r["review_id"] for r in rows}), 2)
        self.assertEqual(rows[0]["review_id"], sibling["review_id"])
        self.assertEqual(P.intake(queue, dict(NOTICE, issued="2027-01-05"))["decision"], "queued")

    def test_a_replay(self):
        ids = []
        for _ in range(2):
            queue = self.fresh() / "queue.jsonl"
            ids.append(P.intake(queue, NOTICE)["review_id"])
            self.assertEqual(P.intake(queue, NOTICE)["decision"], "duplicate")
            self.assertEqual(len(read_jsonl(queue)), 1)
        self.assertEqual(ids[0], ids[1])


if __name__ == "__main__":
    unittest.main()
