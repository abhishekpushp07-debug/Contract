"""B03 group 1 (scan boundaries): A, B and A-prime runs on synthetic rosters, listings and page chains."""
from pathlib import Path

from v3.b03 import fixtures as F
from v3.b03 import scan as S
from v3.b03.common import Rejected, digest
from v3.b03.tests.base import B03Case

D01 = "4e09efca3bad3bc7c6a82aeb3cbb974d3d61207f664277043056580639fb5ab0"
D02 = "566534f88d602271dec25bb1bd57103c99b4be9ef471ee8e736a2d403f8df786"
D03 = "a9a3aeaab64aff25444fcc3fc32257669ec4818b9275b36e02a3f9f1129c8e64"
D04 = "30b165ce6b0240b7ec8e15be7940bcc9a0290bc993d6028c1de0c89429380d80"
D05 = "b14d109b59df184655a390b931ac11a91e79d322dc2b1c81291231d6ad03040c"
DG1 = "5a3a856f566242bea4f50af1c06365c66b53bcc5a13f6c69a99dfd7f9aa58016"


def plan():
    return S.freeze_partitions(F.roster(), F.BINS, F.CATEGORIES, F.earlier_history(), F.PERIOD_START, F.LOW_MAX)


def run_01(extra=()):
    return S.assign(plan(), F.period_observations() + list(extra))


def run_02():
    return {p: S.page_edges("SYN-LISTING", p, "published-desc", "2026-03-05T10:00Z", F.listing_page(p)) for p in (1, 2)}


def run_03(listing=None, overlap=30):
    return S.traverse(listing or F.windowed_listing(), S.date_windows("2026-03-01", 3), overlap, F.BUDGETS, F.PAGE_SIZE)


def run_04():
    return S.follow(F.chain(), "t1")


def run_05():
    return S.resume_scan(F.resume_listing(), 5, {})


class TestB03_01(B03Case):
    """B03.01 A quiet office keeps its predetermined stratum and zero-count cells."""

    def test_a_original(self):
        out = run_01()
        self.assertEqual(len(out["counts"]), 42)
        self.assertEqual(out["offices"]["OFF-Q2"], {"stratum": "low", "cells": 12, "observed": 0})
        self.assertEqual(out["offices"]["OFF-Q1"], {"stratum": "low", "cells": 12, "observed": 1})
        self.assertEqual(out["offices"]["OFF-HQ"]["stratum"], "high")
        self.assertEqual(out["offices"]["OFF-NEW"]["cells"], 6)
        self.assertEqual(out["outside"], [])
        self.assertEqual(digest(out), D01)

    def test_b_changed(self):
        original = run_01()
        busy = run_01(F.busy_week())
        self.assertEqual(busy["offices"]["OFF-Q1"], {"stratum": "low", "cells": 12, "observed": 10})
        self.assertEqual(busy["counts"]["OFF-Q1|W3|works"], 9)
        self.assertEqual(busy["plan"], original["plan"])
        q2 = {c: n for c, n in busy["counts"].items() if c.startswith("OFF-Q2|")}
        self.assertEqual((len(q2), sum(q2.values())), (12, 0))
        self.assertIn("OFF-Q2|W3|works", busy["counts"])
        self.assertEqual(busy["offices"]["OFF-HQ"], original["offices"]["OFF-HQ"])
        with self.assertRaises(Rejected) as caught:
            S.freeze_partitions(F.roster(), F.BINS, F.CATEGORIES, F.earlier_history() + [
                {"office_id": o["office_id"], "date": o["date"]} for o in F.busy_week()], F.PERIOD_START, F.LOW_MAX)
        self.assertEqual((caught.exception.reason, caught.exception.detail["offices"]), ("history-not-earlier", ["OFF-Q1"]))

    def test_a_replay(self):
        again = self.assert_replay("b03-01", run_01, D01)
        self.assertEqual(again["offices"]["OFF-Q2"]["observed"], 0)


class TestB03_02(B03Case):
    """B03.02 A changed edge reference flags possible movement across the saved boundary."""

    def test_a_original(self):
        out = run_02()
        self.assertEqual((out[1]["first"], out[1]["last"]), ("SYN/2026/NIT/0030", "SYN/2026/NIT/0021"))
        self.assertEqual((out[2]["first"], out[2]["last"], out[2]["size"]), ("SYN/2026/NIT/0020", "SYN/2026/NIT/0011", 10))
        same = S.compare_edges(out[2], S.page_edges("SYN-LISTING", 2, "published-desc", "2026-03-05T11:00Z", F.listing_page(2)))
        self.assertEqual((same["flag"], same["edges"]), ("stable", {}))
        self.assertEqual(digest(out), D02)

    def test_b_changed(self):
        ledger = self.ledger()
        saved = run_02()
        self.assertEqual(ledger.put("edges-p2", saved[2]), "written")
        receipt = ledger.bytes()
        revisit = S.page_edges("SYN-LISTING", 2, "published-desc", "2026-03-05T11:00Z",
                               F.listing_page(2, replace_last="SYN/2026/NIT/0031"))
        moved = S.compare_edges(saved[2], revisit)
        self.assertEqual(moved["flag"], "possible-boundary-movement")
        self.assertEqual(moved["edges"], {"last": ["SYN/2026/NIT/0011", "SYN/2026/NIT/0031"]})
        self.assertEqual(moved["size"], [10, 10])
        page1 = S.compare_edges(saved[1], S.page_edges("SYN-LISTING", 1, "published-desc", "2026-03-05T11:00Z",
                                                       F.listing_page(1)))
        self.assertEqual(page1["flag"], "stable")
        with self.assertRaises(Rejected) as caught:
            S.compare_edges(saved[2], dict(revisit, sort="title-asc"))
        self.assertEqual(caught.exception.detail, {"fields": ["sort"]})
        self.assertEqual(ledger.bytes(), receipt)

    def test_a_replay(self):
        self.assert_replay("b03-02", run_02, D02)


class TestB03_03(B03Case):
    """B03.03 Overlapping windows catch a midnight insertion once and record host-deferred pages."""

    def test_a_original(self):
        out = run_03()
        self.assertEqual(out["event_count"], 10)
        self.assertEqual(out["requests"], {F.HOST_A: 3, F.HOST_B: 3})
        self.assertEqual(out["deferred"], [{"host": F.HOST_A, "window": "W3", "page": 1}])
        self.assertFalse(out["complete"])
        self.assertEqual(digest(out), D03)

    def test_b_changed(self):
        original = run_03()
        inserted = F.midnight_insert(F.windowed_listing())
        out = run_03(inserted)
        mid = [e for e in out["events"] if e["ref"] == "A-MID"]
        self.assertEqual(len(mid), 1)
        self.assertEqual((mid[0]["at"], mid[0]["windows"]), (F.MIDNIGHT, ["W1", "W2"]))
        self.assertEqual(out["event_count"], 11)
        self.assertEqual(out["deferred"], original["deferred"])
        no_overlap = run_03(inserted, overlap=0)
        self.assertNotIn("A-MID", [e["ref"] for e in no_overlap["events"]])
        host_b = lambda r: [e for e in r["events"] if e["issuer"] == "SYN-ISS-B"]  # noqa: E731
        self.assertEqual(host_b(out), host_b(original))
        self.assertEqual([p for p in out["pages"] if p["host"] == F.HOST_B],
                         [p for p in original["pages"] if p["host"] == F.HOST_B])

    def test_a_replay(self):
        again = self.assert_replay("b03-03", run_03, D03)
        self.assertEqual(len({e["ref"] for e in again["events"]}), again["event_count"])


class TestB03_04(B03Case):
    """B03.04 A fresh token serving identical rows stops traversal with an incomplete range."""

    def test_a_original(self):
        out = run_04()
        self.assertEqual((out["complete"], out["gap"], out["pages"]), (True, None, ["t1", "t2", "t3"]))
        self.assertEqual(len(out["accepted"]), 15)
        self.assertEqual(digest(out), D04)

    def test_b_changed(self):
        original = run_04()
        out = S.follow(F.fresh_token_repeat(F.chain()), "t1")
        self.assertFalse(out["complete"])
        self.assertEqual(out["gap"], {"reason": "repeated-rows", "token": "t3-fresh-91c", "after_page": "t3",
                                      "after_ref": "R-015", "range": "unconfirmed", "same_as": "t3"})
        self.assertEqual(out["accepted"], original["accepted"])
        looped = F.chain()
        looped["t3"]["next"] = "t2"
        cycle = S.follow(looped, "t1")
        self.assertEqual((cycle["complete"], cycle["gap"]["reason"], cycle["gap"]["token"]), (False, "cycle", "t2"))

    def test_a_replay(self):
        self.assert_replay("b03-04", run_04, D04)


class TestB03_05(B03Case):
    """B03.05 Re-reading the last confirmed page after a crash recovers an inserted row without duplicates."""

    def test_a_original(self):
        out = run_05()
        self.assertEqual((out["status"], out["count"]), ("finished", 12))
        self.assertEqual(sum(1 for entry in out["log"] if entry["write"] == "inserted"), 12)
        self.assertEqual(digest(out), D05)

    def test_b_changed(self):
        ledger = self.ledger()
        state = {}
        crashed = S.resume_scan(F.resume_listing(), 5, state, crash_after=2)
        self.assertEqual(crashed["cursor"]["page"], 2)
        self.assertEqual(crashed["cursor"]["last_ref"], "INV-003")
        for ref in sorted(state["store"]):
            self.assertEqual(ledger.put(ref, {"ref": ref}), "written")
        page1 = [ref for ref, v in state["store"].items() if v["first_page"] == 1]
        saved = Path(self.ledger().path).with_name("cursor.json")
        S.save_state(saved, state)
        state = S.load_state(saved)
        moved = F.insert_before(F.resume_listing(), "INV-003", "INV-X")
        state["run"] = 2
        out = S.resume_scan(moved, 5, state)
        self.assertEqual(out["count"], 13)
        self.assertIn("INV-X", out["ids"])
        self.assertEqual(len(out["ids"]), len(set(out["ids"])))
        self.assertEqual(out["log"][0]["page"], 2)
        self.assertEqual([e["ref"] for e in out["log"] if e["write"] == "inserted"], ["INV-X", "INV-002", "INV-001"])
        self.assertEqual(state["store"]["INV-X"], {"first_page": 2, "run": 2})
        self.assertEqual(sorted(ref for ref, v in state["store"].items() if v["first_page"] == 1), sorted(page1))
        writes = [ledger.put(ref, {"ref": ref}) for ref in out["ids"]]
        self.assertEqual(writes.count("written"), 3)
        self.assertEqual(writes.count("duplicate"), 10)
        self.assertEqual(len(ledger.rows()), 13)

    def test_a_replay(self):
        self.assert_replay("b03-05", run_05, D05)


def run_g1():
    plan_ = plan()
    chains = {"W1": (F.chain(), "t1"), "W2": (F.fresh_token_repeat(F.chain()), "t1"), "W3": (F.chain(2), "t1")}
    scan = S.scan_windows(chains)
    held = sorted(c["cell"] for c in plan_["cells"] if c["bin"] in {g["window"] for g in scan["gaps"]})
    return {"scan": scan, "plan": plan_["digest"], "held_cells": held}


class TestGroupB03_1(B03Case):
    """B03-1 A repeating next-page link stops safely with an explicit gap; other windows stay complete."""

    def test_group_check(self):
        out = run_g1()
        self.assertFalse(out["scan"]["complete"])
        self.assertEqual(out["scan"]["gaps"], [{"reason": "repeated-rows", "token": "t3-fresh-91c", "after_page": "t3",
                                                "after_ref": "R-015", "range": "unconfirmed", "same_as": "t3",
                                                "window": "W2"}])
        self.assertEqual(out["scan"]["windows"]["W1"], {"complete": True, "accepted": 15, "last_ref": "R-015"})
        self.assertEqual(out["scan"]["windows"]["W3"], {"complete": True, "accepted": 10, "last_ref": "R-010"})
        self.assertEqual(len(out["held_cells"]), 9)
        self.assertIn("OFF-Q2|W2|works", out["held_cells"])
        self.assertFalse([c for c in out["held_cells"] if c.startswith("OFF-NEW|")])
        self.assert_replay("b03-g1", run_g1, DG1)
