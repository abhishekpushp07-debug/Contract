"""R06 group 1 (regression record): A, B and A-prime runs on a synthetic decision register."""
import json
import tempfile
import unittest
from pathlib import Path

from v3.r06 import regression as R

CUTOFF = "2026-12-01T00:00:00Z"
FIXTURES = {f"C{i}": f"synthetic fixture C{i}\n".encode() for i in range(1, 7)}
OUTCOMES = {"C1": "accept", "C2": "reject", "C3": "accept", "C4": "reject", "C5": "accept"}


def register():
    return [
        {"case": "C1", "seq": 1, "at": "2026-10-01T09:00:00Z", "decision": "approved"},
        {"case": "C2", "seq": 2, "at": "2026-10-02T09:00:00Z", "decision": "approved"},
        {"case": "C3", "seq": 3, "at": "2026-10-03T09:00:00Z", "decision": "approved"},
        {"case": "C4", "seq": 4, "at": "2026-10-04T09:00:00Z", "decision": "pending"},
        {"case": "C3", "seq": 5, "at": "2026-12-05T09:00:00Z", "decision": "pending"},  # after the cutoff
    ]


def five_approved():
    return {"approved": [{"case": f"C{i}", "approval_seq": i, "fixture_digest": ""} for i in (3, 1, 5, 2, 4)]}


class TestR06_01(unittest.TestCase):
    """R06.01 The refreshed baseline keeps approved cases and drops a case whose latest decision is pending."""

    def test_a_original(self):
        base = R.refresh_baseline(register(), FIXTURES, CUTOFF)
        self.assertEqual([r["case"] for r in base["approved"]], ["C1", "C2", "C3"])
        self.assertEqual(base["excluded"], {"C4": "latest-pending"})
        self.assertEqual(base["approved"][0]["fixture_digest"],
                         "3cf38aa642a2ad055890dfdc5471ba47f24d863a8ef8faaeaaf98b8db29ff4f8")
        self.assertEqual(base["digest"], A01_DIGEST)

    def test_b_changed(self):
        before = R.refresh_baseline(register(), FIXTURES, CUTOFF)
        rows = register() + [{"case": "C1", "seq": 6, "at": "2026-11-20T09:00:00Z", "decision": "pending"}]
        base = R.refresh_baseline(rows, FIXTURES, CUTOFF)
        self.assertEqual([r["case"] for r in base["approved"]], ["C2", "C3"])
        self.assertEqual(base["excluded"], {"C1": "latest-pending", "C4": "latest-pending"})
        # Unaffected siblings: C2 and C3 rows are byte-identical to the original export.
        self.assertEqual(base["approved"], before["approved"][1:])
        self.assertNotEqual(base["digest"], before["digest"])

    def test_a_replay(self):
        rows = register()
        first = R.refresh_baseline(rows, FIXTURES, CUTOFF)
        R.refresh_baseline(rows + [{"case": "C1", "seq": 6, "at": "2026-11-20T09:00:00Z",
                                    "decision": "pending"}], FIXTURES, CUTOFF)
        again = R.refresh_baseline(register(), FIXTURES, CUTOFF)
        self.assertEqual(again, first)
        self.assertEqual(again["digest"], A01_DIGEST)
        self.assertEqual(len(rows), 5)  # the register was not appended to by the control


def runner(fail=()):
    def run(case):
        if case in fail:
            raise AssertionError(f"synthetic failure in {case}")
        return OUTCOMES[case]
    return run


class TestR06_02(unittest.TestCase):
    """R06.02 Replay follows the original approval order and records a failing middle case without skipping."""

    def test_a_original(self):
        out = R.replay_in_order(five_approved(), runner())
        self.assertEqual([r["seq"] for r in out["results"]], [1, 2, 3, 4, 5])
        self.assertTrue(all(r["ok"] for r in out["results"]))
        self.assertEqual(out["digest"], A02_DIGEST)

    def test_b_changed(self):
        good = R.replay_in_order(five_approved(), runner())
        out = R.replay_in_order(five_approved(), runner(fail={"C3"}))
        self.assertEqual([r["seq"] for r in out["results"]], [1, 2, 3, 4, 5])
        middle, following = out["results"][2], out["results"][3]
        self.assertEqual((middle["case"], middle["ok"], middle["error"]),
                         ("C3", False, "AssertionError: synthetic failure in C3"))
        self.assertEqual((following["seq"], following["case"], following["ok"]), (4, "C4", True))
        # Siblings: every other case has the identical record it had in the clean run.
        for i in (0, 1, 3, 4):
            self.assertEqual(out["results"][i], good["results"][i])
        # Approval order that differs from case-ID order: C3 was approved first, C4 last.
        shuffled = {"approved": [{"case": c, "approval_seq": n, "fixture_digest": ""}
                                 for c, n in (("C1", 2), ("C2", 4), ("C3", 1), ("C4", 5), ("C5", 3))]}
        out = R.replay_in_order(shuffled, runner(fail={"C5"}))
        self.assertEqual([(r["seq"], r["case"], r["ok"]) for r in out["results"]],
                         [(1, "C3", True), (2, "C1", True), (3, "C5", False), (4, "C2", True), (5, "C4", True)])

    def test_a_replay(self):
        first = R.replay_in_order(five_approved(), runner())
        R.replay_in_order(five_approved(), runner(fail={"C3"}))
        again = R.replay_in_order(five_approved(), runner())
        self.assertEqual(again, first)
        self.assertEqual(len(again["results"]), 5)


class TestR06_03(unittest.TestCase):
    """R06.03 A pending case that passes every private check keeps its pending status and register hash."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "register.json"
        rows = [{"case": "C1", "decision": "approved"}, {"case": "C4", "decision": "pending"},
                {"case": "C6", "decision": "pending"}]
        self.path.write_text(json.dumps(rows, sort_keys=True))
        self.path.chmod(0o444)

    def test_a_original(self):
        out = R.run_private_pending(self.path, {"C4": {"schema": True, "rights": False}})
        self.assertEqual(out["decision"], "unchanged")
        self.assertEqual(out["results"]["C4"]["passed"], False)
        self.assertEqual(out["status"], {"C4": "pending"})
        self.assertEqual(out["register_hash"], REGISTER_HASH)

    def test_b_changed(self):
        out = R.run_private_pending(self.path, {"C4": {"schema": True, "rights": True, "replay": True},
                                                "C6": {"schema": True, "rights": False}})
        self.assertEqual(out["results"]["C4"]["passed"], True)
        self.assertEqual(out["status"], {"C4": "pending", "C6": "pending"})
        self.assertEqual(out["register_hash"], REGISTER_HASH)
        rows = {r["case"]: r["decision"] for r in json.loads(self.path.read_text())}
        self.assertEqual(rows, {"C1": "approved", "C4": "pending", "C6": "pending"})  # sibling C1 unchanged

        def promote(path):  # a harness that promotes a passing case must be caught by the hash guard
            path.chmod(0o644)
            data = json.loads(path.read_text())
            data[1]["decision"] = "approved"
            path.write_text(json.dumps(data, sort_keys=True))
        bad = R.run_private_pending(self.path, {"C4": {"schema": True}}, after_hook=promote)
        self.assertEqual((bad["decision"], bad["reason"], bad["before"]), ("rejected", "register-modified",
                                                                            REGISTER_HASH))

    def test_a_replay(self):
        first = R.run_private_pending(self.path, {"C4": {"schema": True, "rights": False}})
        R.run_private_pending(self.path, {"C4": {"schema": True, "rights": True}})
        again = R.run_private_pending(self.path, {"C4": {"schema": True, "rights": False}})
        self.assertEqual(again, first)
        self.assertEqual(len(json.loads(self.path.read_text())), 3)


NOTICE = {"id": "2026_NHAI_295749_1", "synthetic": True, "lots": [{"id": "L1"}, {"id": "L2"}]}


class TestR06_04(unittest.TestCase):
    """R06.04 A fixture without a lot ID runs the changed guard lines and fails with no write."""

    def test_a_original(self):
        out = R.exercise_changed_path({"name": "lot-ok", "notice": NOTICE, "lot_id": "L2"})
        self.assertEqual((out["lot"], out["error"], out["writes"], out["safe"]), ("L2", None, 1, True))
        self.assertEqual((out["changed_lines"], out["changed_covered"]), (2, 1))

    def test_b_changed(self):
        out = R.exercise_changed_path({"name": "lot-missing", "notice": NOTICE, "negative": True})
        self.assertEqual((out["lot"], out["error"], out["writes"], out["safe"]),
                         (None, "missing-lot-id", 0, True))
        self.assertEqual((out["changed_lines"], out["changed_covered"]), (2, 2))
        sibling = R.exercise_changed_path({"name": "lot-one", "notice": NOTICE, "lot_id": "L1"})
        self.assertEqual((sibling["lot"], sibling["writes"], sibling["error"]), ("L1", 1, None))

    def test_a_replay(self):
        first = R.exercise_changed_path({"name": "lot-ok", "notice": NOTICE, "lot_id": "L2"})
        R.exercise_changed_path({"name": "lot-missing", "notice": NOTICE, "negative": True})
        again = R.exercise_changed_path({"name": "lot-ok", "notice": NOTICE, "lot_id": "L2"})
        self.assertEqual(again, first)
        self.assertEqual(NOTICE["lots"], [{"id": "L1"}, {"id": "L2"}])


HISTORICAL = {"C1": "accept", "C2": "reject", "C3": "accept"}


class TestR06_05(unittest.TestCase):
    """R06.05 An inverted outcome with no explanation blocks the comparison and names the case."""

    def test_a_original(self):
        out = R.compare_with_baseline(HISTORICAL, dict(HISTORICAL), {})
        self.assertEqual((out["decision"], out["differences"], out["unexplained"]), ("accepted", [], []))
        self.assertEqual(out["digest"], A05_DIGEST)

    def test_b_changed(self):
        replayed = dict(HISTORICAL, C2="accept")
        out = R.compare_with_baseline(HISTORICAL, replayed, {})
        self.assertEqual((out["decision"], out["unexplained"]), ("blocked", ["C2"]))
        self.assertEqual([d["case"] for d in out["differences"]], ["C2"])  # C1 and C3 are untouched
        wrong = R.compare_with_baseline(HISTORICAL, replayed, {"C2": {"case": "C3", "change_ref": "CHG-1",
                                                                      "rationale": "synthetic"}})
        self.assertEqual(wrong["unexplained"], ["C2"])  # an explanation must name the affected case
        fixed = R.compare_with_baseline(HISTORICAL, replayed, {"C2": {"case": "C2", "change_ref": "CHG-1",
                                                                      "rationale": "synthetic"}})
        self.assertEqual((fixed["decision"], fixed["differences"][0]["change_ref"]), ("accepted", "CHG-1"))

    def test_a_replay(self):
        first = R.compare_with_baseline(HISTORICAL, dict(HISTORICAL), {})
        R.compare_with_baseline(HISTORICAL, dict(HISTORICAL, C2="accept"), {})
        self.assertEqual(R.compare_with_baseline(HISTORICAL, dict(HISTORICAL), {}), first)


class TestGroupR06_1(unittest.TestCase):
    """R06-1 One changed historical result blocks the record until an explanation names that case."""

    def test_group(self):
        rows = register()
        hist = {"C1": "accept", "C2": "reject", "C3": "accept"}
        first = R.regression_record(rows, FIXTURES, CUTOFF, runner(), hist, {})
        self.assertEqual(first["comparison"]["decision"], "accepted")
        changed = dict(OUTCOMES, C2="accept")
        blocked = R.regression_record(rows, FIXTURES, CUTOFF, changed.__getitem__, hist, {})
        self.assertEqual((blocked["comparison"]["decision"], blocked["comparison"]["unexplained"]),
                         ("blocked", ["C2"]))
        note = {"C2": {"case": "C2", "change_ref": "CHG-0007 (synthetic)", "rationale": "rule revised"}}
        explained = R.regression_record(rows, FIXTURES, CUTOFF, changed.__getitem__, hist, note)
        self.assertEqual(explained["comparison"]["decision"], "accepted")
        self.assertEqual(explained["baseline"], first["baseline"])
        again = R.regression_record(register(), FIXTURES, CUTOFF, runner(), hist, {})
        self.assertEqual(again, first)


A01_DIGEST = "9000d26ec405dfc96f08efd9bd821a2255fd7447213e80494d02998c9d4537cf"
A02_DIGEST = "eec7dac9ff328a0eec11f996525b79444e008aa2eaf7f2ec8c68038026ffe878"
A05_DIGEST = "2054dd04a8ad869ddf0cdaa8fd1ffca6bf763c4116423fbd588981eb41cafa9e"
REGISTER_HASH = "a313128f6d2792b7fe8a9b275b61993949b4796cf3e762af9fdcc4b71a676569"

if __name__ == "__main__":
    unittest.main()
