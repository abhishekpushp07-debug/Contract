"""R30 group 5 (search acceptance): A, B and A-prime runs on statement, field checks, paging, latency, pilot."""
import copy
import unittest

from v3.r30 import acceptance as P
from v3.r30 import fixtures as F
from v3.r30 import relevance as R
from v3.r30.core import Rejected, digest

PWD = ["diu-heritage-5098", "karaikal-roads-26", "karaikal-schools-25", "meghalaya-crif-61"]


def manifest():
    return R.freeze_sample(F.queries(), F.SELECTED_ON, "v1")


def statement(executions=None, day=F.EXECUTED_ON):
    runs = executions or [{"qid": q["qid"]} for q in F.queries()]
    return P.sample_statement(manifest(), runs, day)


class TestR30_21(unittest.TestCase):
    """R30.21 The assessment states how many queries were selected and on which date."""

    def test_a_original(self):
        s = statement()
        self.assertEqual((s["selected"], s["selected_on"], s["executed_on"], s["duplicate_executions"]),
                         (9, "2026-12-01", "2026-12-14", []))
        self.assertEqual(s["statement"], "9 queries selected on 2026-12-01; run on 2026-12-14")

    def test_b_changed(self):
        runs = [{"qid": q["qid"]} for q in F.queries()] + [{"qid": "Q05"}]
        s = statement(runs, F.REPLAYED_ON)
        self.assertEqual((s["selected"], s["selected_on"], s["executed_on"], s["executions"],
                          s["duplicate_executions"]), (9, "2026-12-01", "2026-12-15", 10, ["Q05"]))
        self.assertEqual(s["sample_digest"], manifest()["digest"])  # the frozen sample is unchanged
        with self.assertRaises(Rejected) as refused:
            statement(runs + [{"qid": "Q99"}], F.REPLAYED_ON)
        self.assertEqual(refused.exception.reason, "unsampled_query")

    def test_a_replay(self):
        first = statement()
        runs = [{"qid": q["qid"]} for q in F.queries()] + [{"qid": "Q05"}]
        self.assertEqual(statement(runs, F.REPLAYED_ON)["duplicate_executions"], ["Q05"])  # B between runs
        again = statement()
        self.assertEqual(digest(again), digest(first))
        self.assertEqual((again["executions"], again["executed_on"]), (9, "2026-12-14"))


class TestR30_22(unittest.TestCase):
    """R30.22 A deadline that differs from official evidence fails even when card and API agree."""

    def test_a_original(self):
        result = P.compare_fields(F.official_clause(), F.shown(), F.shown("2026-06-22T09:30", "UTC"))
        self.assertEqual((result["card"]["ok"], result["api"]["ok"], result["passed"]), (True, True, True))
        self.assertTrue(result["card_api_agree"])  # same instant, different time zone

    def test_b_changed(self):
        obsolete = F.shown("2026-06-15T15:00")
        result = P.compare_fields(F.official_clause(), obsolete, copy.deepcopy(obsolete))
        self.assertTrue(result["card_api_agree"])
        self.assertEqual(result["card"], {"ok": False, "reason": "deadline_differs_from_official",
                                          "shown": "2026-06-15T15:00", "official": "2026-06-22T15:00"})
        self.assertEqual(result["api"]["reason"], "deadline_differs_from_official")
        self.assertFalse(result["passed"])
        self.assertEqual(F.official_clause()["closing"], "2026-06-22T15:00")
        other_lot = dict(F.shown(), lot_key="bsbccl-nit04-2026/01")
        self.assertEqual(P.compare_fields(F.official_clause(), other_lot, F.shown())["card"]["reason"],
                         "not_comparable")

    def test_a_replay(self):
        first = P.compare_fields(F.official_clause(), F.shown(), F.shown())
        obsolete = F.shown("2026-06-15T15:00")
        self.assertFalse(P.compare_fields(F.official_clause(), obsolete, dict(obsolete))["passed"])  # B between runs
        again = P.compare_fields(F.official_clause(), F.shown(), F.shown())
        self.assertEqual(digest(again), digest(first))
        self.assertTrue(again["passed"])


class TestR30_23(unittest.TestCase):
    """R30.23 An insertion between pages leaves the original results complete and duplicate-free."""

    def ids(self, docs):
        return [h["doc_id"] for h in R.rank(docs, "PWD", F.short())]

    def test_a_original(self):
        snapshot = self.ids(F.paging_docs())
        page1, cursor = P.start_walk(snapshot, 2)
        page2, _, added = P.next_page(cursor, snapshot)
        self.assertEqual((page1, page2, added), (PWD[:2], PWD[2:], []))
        self.assertEqual(P.walk_report([page1, page2], snapshot), {"complete": True, "duplicates": [], "missing": []})

    def test_b_changed(self):
        snapshot = self.ids(F.paging_docs())
        page1, cursor = P.start_walk(snapshot, 2)
        serving = self.ids(F.paging_docs() + [F.pwd_insert()])  # index changes between requests
        self.assertEqual(serving[0], "syn-pwd-new")
        page2, _, added = P.next_page(cursor, serving)
        self.assertEqual((page2, added), (PWD[2:], ["syn-pwd-new"]))
        self.assertEqual(P.walk_report([page1, page2], snapshot), {"complete": True, "duplicates": [], "missing": []})
        naive = P.walk_report([page1, serving[2:4]], snapshot)  # plain offset paging on the live index
        self.assertEqual(naive, {"complete": False, "duplicates": ["karaikal-roads-26"],
                                 "missing": ["meghalaya-crif-61"]})
        self.assertEqual(page1, PWD[:2])
        tampered = dict(cursor, ids=list(reversed(cursor["ids"])))
        self.assertRaises(Rejected, P.next_page, tampered, serving)

    def walk(self, inserted=False):
        snapshot = self.ids(F.paging_docs())
        page1, cursor = P.start_walk(snapshot, 2)
        serving = self.ids(F.paging_docs() + [F.pwd_insert()]) if inserted else snapshot
        page2, _, added = P.next_page(cursor, serving)
        return {"pages": [page1, page2], "added": added, "report": P.walk_report([page1, page2], snapshot)}

    def test_a_replay(self):
        first = self.walk()
        self.assertEqual(self.walk(inserted=True)["added"], ["syn-pwd-new"])  # B between the two walks
        again = self.walk()
        self.assertEqual(digest([again["pages"], again["report"]]), digest([first["pages"], first["report"]]))
        self.assertEqual((again["pages"], again["added"]), ([PWD[:2], PWD[2:]], []))


class TestR30_24(unittest.TestCase):
    """R30.24 Median and p95 cover the whole interval from submission to usable results."""

    def test_a_original(self):
        result = P.latency(F.latency_trials())
        self.assertEqual((result["n"], result["median"], result["p95"]), (10, 465.0, 510.0))

    def test_b_changed(self):
        trials = F.latency_trials(slow_render=True)
        result = P.latency(trials)
        self.assertEqual((result["median"], result["p95"], result["max"]), (465.0, 2900.0, 2900.0))
        network_only = sorted(t["response_end_ms"] - t["submit_ms"] for t in trials)
        self.assertEqual(network_only[-1], 390.0)  # response timing alone would hide the slow render
        self.assertEqual([t for i, t in enumerate(trials) if i != 6],
                         [t for i, t in enumerate(F.latency_trials()) if i != 6])

    def test_a_replay(self):
        first = P.latency(F.latency_trials())
        self.assertEqual(P.latency(F.latency_trials(slow_render=True))["p95"], 2900.0)  # B between the two runs
        again = P.latency(F.latency_trials())
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(again["p95"], 510.0)


class TestR30_25(unittest.TestCase):
    """R30.25 The pilot assessment lists unresolved defects and outstanding contractor trials."""

    def assess(self, open_items=False):
        return P.pilot_assessment(statement(), F.issues(open_items), F.trials(open_items),
                                  P.latency(F.latency_trials()))

    def test_a_original(self):
        result = self.assess()
        self.assertEqual((result["status"], result["unresolved_defects"], result["outstanding_contractor_trials"]),
                         ("ready_for_owner_decision", [], []))
        self.assertEqual(result["sample"], "9 queries selected on 2026-12-01; run on 2026-12-14")

    def test_b_changed(self):
        before = self.assess()
        result = self.assess(open_items=True)
        self.assertEqual(result["status"], "limited_preview")
        self.assertEqual(result["unresolved_defects"], ["I-02"])
        self.assertEqual(result["contractor_trials"], {"passed": ["C-01"], "pending": ["C-02"]})
        self.assertEqual(result["outstanding_contractor_trials"], ["C-02"])
        self.assertEqual((result["desktop_sample"], result["latency"]), (before["desktop_sample"], before["latency"]))

    def test_a_replay(self):
        first = self.assess()
        self.assertEqual(self.assess(open_items=True)["status"], "limited_preview")  # B between the two runs
        again = self.assess()
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(again["status"], "ready_for_owner_decision")


class TestGroupR30_5(unittest.TestCase):
    """R30-5 A passing desktop sample cannot stand in for contractor trials."""

    def scenario(self):
        desktop_only = [t for t in F.trials() if t["kind"] == "desktop_sample"]
        result = P.pilot_assessment(statement(), F.issues(), desktop_only, P.latency(F.latency_trials()))
        relabelled = [dict(desktop_only[0], kind="contractor", participant="staff", setting="desktop")]
        try:
            P.pilot_assessment(statement(), F.issues(), relabelled, P.latency(F.latency_trials()))
            refused = None
        except Rejected as error:
            refused = error.reason
        return {"result": result, "refused": refused}

    def test_group(self):
        first = self.scenario()
        self.assertEqual(first["result"]["desktop_sample"], {"trials": 2, "passed": 2})
        self.assertEqual((first["result"]["status"], first["result"]["contractor_trials_recorded"]),
                         ("limited_preview", 0))
        self.assertEqual(first["refused"], "desktop_sample_not_contractor_trial")
        self.assertEqual(digest(self.scenario()), digest(first))


if __name__ == "__main__":
    unittest.main()
