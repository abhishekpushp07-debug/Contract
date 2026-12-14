"""B17 group 4 (online and paper terms): A, B and A-prime runs on synthetic versions, copies, amendments and listings."""
import tempfile
from pathlib import Path

from v3.b17 import fixtures as F
from v3.b17 import tenants as T
from v3.b17 import terms as TM
from v3.b17.common import Ledger, digest
from v3.b17.tests.base import B17Case

D16 = "ab7e586c6068644dab12eef47d800438e14b7dcf78fbbbf4f78fe54aff2e16c0"
D17 = "bd9ad9f576880bcd076de35bc5601745e88eaa1c19047857890dcf8aeaaf682f"
D18 = "b7d90eacee8c264b97db3b0201d9ce82c2007584cf5de649220e8cc422b94a54"
D19 = "e3241c91f503ea78e3d419491b8ce26aef80915415c263046af05a154dc2e3a1"
D20 = "20ba3c4dff6f8bb47f07bd4c89631cb493436c4a31996055c9c97e4d0699894d"
DG4 = "7a4fcc64dc2c9fd5047eaffbf8ed88adb7007ad4e68a7fc5c47e4ba508a986ea"
WIND = {"online_submission": "2026-12-17", "opening": "2026-12-21", "paper_submission": "2026-12-19"}


def run_16(reuse_for_work4=False):
    return TM.version_notices(F.surat_versions(reuse_for_work4))


def run_17(buyer="GUVNL", phase="XII"):
    return TM.link_copies(F.copies(buyer, phase))


def run_18(order=("I", "II", "III")):
    with tempfile.TemporaryDirectory() as tmp:
        schedule = TM.Schedule(F.GMDC_RFP, Path(tmp) / "alerts.jsonl")
        by_no = {a["number"]: a for a in F.GMDC_AMENDMENTS}
        deliveries = [schedule.deliver(by_no[n]) for n in order]
        return {"deliveries": deliveries, "view": schedule.view()}


def run_19(append_listing_end=False):
    return TM.wind_milestones(F.wind_amendment(append_listing_end), F.WIND_META, F.WIND_PRIOR)


def run_20(drop_live=False):
    tracker = TM.StatusTracker()
    events = [tracker.observe(f) for f in F.status_fetches(drop_live)]
    return {"events": events, "view": tracker.view()}


def run_g4():
    wind = run_19(append_listing_end=True)
    rows = T.envelope_rows(F.gmdc_fms3())
    return {"plan": TM.reminder_plan(wind, rows), "excluded": wind["excluded"], "meta": wind["meta"],
            "wind_sources": run_17()["opportunities"][F.WIND_ID]["sources"]}


class TestB17_16(B17Case):
    """B17.16 Surat works 3, 4 and 5 stay distinct even with matching dates; work 5's new attempt links to its predecessor."""

    def test_a_original(self):
        out = run_16()
        self.assertEqual({w: len(k) for w, k in out["works"].items()}, {"SMC/work-3": 1, "SMC/work-4": 1,
                                                                         "SMC/work-5": 2})
        w3, w5 = out["versions"][out["works"]["SMC/work-3"][0]], out["versions"][out["works"]["SMC/work-5"][0]]
        self.assertEqual((w3["ref"], w3["date"]), (w5["ref"], w5["date"]))  # same NIT and date, different works
        self.assertEqual(out["links"], [{"requirement": "REQ-SMC-W5", "attempt": 2, "key": out["works"]["SMC/work-5"][1],
                                         "predecessor": out["works"]["SMC/work-5"][0]}])
        self.assertEqual((len(out["versions"]), out["review"], out["duplicates"]), (4, [], 0))
        self.assertEqual(digest(out), D16)

    def test_b_changed(self):
        original = run_16()
        out = run_16(reuse_for_work4=True)
        self.assertEqual(len(out["versions"]), 4)
        w4 = out["versions"][out["works"]["SMC/work-4"][0]]
        self.assertEqual((w4["ref"], w4["date"], w4["work"]), ("SMC/SYN/ENG/12/2026-27", "2026-12-01", "4"))
        self.assertNotEqual(out["works"]["SMC/work-4"], out["works"]["SMC/work-3"])
        for w in ("SMC/work-3", "SMC/work-5"):
            self.assertEqual(out["works"][w], original["works"][w])
        self.assertEqual((out["links"], out["review"]), (original["links"], []))

    def test_a_replay(self):
        again = self.assert_replay("b17-16", run_16, D16)
        self.assertEqual(len(again["works"]), 3)


class TestB17_17(B17Case):
    """B17.17 Matching copies give one opportunity with both sources; a conflicting buyer or phase goes to review."""

    def test_a_original(self):
        out = run_17()
        self.assertEqual({k: len(v["sources"]) for k, v in out["opportunities"].items()},
                         {F.GMDC_REF: 2, F.WIND_ID: 2})
        self.assertEqual(out["review"], [])
        phase = run_17(phase="XI")
        self.assertEqual(phase["review"][0]["fields"], ["phase"])
        self.assertEqual(digest(out), D17)

    def test_b_changed(self):
        original = run_17()
        out = run_17(buyer="GSECL")
        self.assertEqual(out["review"], [{"tender_id": F.WIND_ID, "source": F.BET_SITE + "/tenders/guvnl/xii",
                                          "reason": "conflicting-copy", "fields": ["buyer"]}])
        self.assertEqual(out["opportunities"][F.WIND_ID]["sources"], [F.WIND_PAGE])
        self.assertEqual(out["opportunities"][F.GMDC_REF], original["opportunities"][F.GMDC_REF])

    def test_a_replay(self):
        again = self.assert_replay("b17-17", run_17, D17)
        self.assertEqual(len(again["opportunities"]), 2)


class TestB17_18(B17Case):
    """B17.18 Corrigendum III moves 11 Dec to 12 Jan and opening to 13 Jan; a replayed II neither undoes it nor alerts."""

    def test_a_original(self):
        out = run_18()
        view = out["view"]
        self.assertEqual((view["fields"]["bid_due"], view["fields"]["opening"], view["applied"]),
                         ("2027-01-12T18:00:00+05:30", "2027-01-13T15:00:00+05:30", 3))
        self.assertIn({"field": "bid_due", "old": "2026-12-11T18:00", "new": "2027-01-12T18:00", "by": "III"},
                      view["history"])
        self.assertIn({"field": "opening", "old": "2026-12-12T15:00", "new": "2027-01-13T15:00", "by": "III"},
                      view["history"])
        self.assertEqual(len(view["alerts"]), 5)
        held = run_18(order=("I", "III", "II"))
        self.assertEqual([d["status"] for d in held["deliveries"]], ["applied", "held-gap", "applied"])
        self.assertEqual(held["view"]["fields"], view["fields"])
        self.assertEqual(digest(out), D18)

    def test_b_changed(self):
        original = run_18()
        schedule = TM.Schedule(F.GMDC_RFP, self.tmpdir() / "alerts.jsonl")
        for a in F.GMDC_AMENDMENTS:
            schedule.deliver(a)
        ledger_bytes = schedule.alerts.bytes()
        again = schedule.deliver(F.GMDC_AMENDMENTS[1])
        self.assertEqual(again, {"number": "II", "status": "stale-ignored", "alerts": []})
        self.assertEqual(schedule.view()["fields"], original["view"]["fields"])
        self.assertEqual(schedule.alerts.bytes(), ledger_bytes)
        self.assertEqual(schedule.view()["alerts"], original["view"]["alerts"])
        self.assertEqual(schedule.view()["history"], original["view"]["history"])

    def test_a_replay(self):
        again = self.assert_replay("b17-18", run_18, D18)
        self.assertEqual(again["view"]["applied"], 3)


class TestB17_19(B17Case):
    """B17.19 Wind XII yields 17 Dec online, 19 Dec paper and 21 Dec opening; the 2028 list end is not a milestone."""

    def test_a_original(self):
        out = run_19()
        self.assertEqual(out["milestones"], WIND)
        self.assertEqual(out["superseded"], {"online_submission": ["2026-12-03"], "opening": ["2026-12-07"],
                                             "paper_submission": ["2026-12-05"]})
        self.assertEqual((out["meta"]["listing_expiry"], out["excluded"], out["review"]), ("2028-03-31", [], []))
        self.assertEqual(digest(out), D19)

    def test_b_changed(self):
        original = run_19()
        out = run_19(append_listing_end=True)
        self.assertEqual(out["milestones"], WIND)
        self.assertNotIn("2028-03-31", out["milestones"].values())
        self.assertEqual(out["excluded"], [{"line": 6, "dates": ["2028-03-31"], "reason": "listing-end"}])
        self.assertEqual((out["superseded"], out["lines"]), (original["superseded"], original["lines"]))

    def test_a_replay(self):
        again = self.assert_replay("b17-19", run_19, D19)
        self.assertEqual(again["milestones"]["paper_submission"], "2026-12-19")


class TestB17_20(B17Case):
    """B17.20 A new hash prompts comparison, a cancellation stops reminders with evidence kept, disappearance is unresolved."""

    def test_a_original(self):
        out = run_20()
        second = out["events"][1]
        self.assertEqual([(e["tender"], e["event"]) for e in second],
                         [("T-101", "compare-files"), ("T-102", "cancelled"), ("T-104", "awarded"),
                          ("T-105", "fresh-invitation")])
        view = out["view"]
        self.assertEqual((view["T-102"]["status"], view["T-102"]["reminders"], len(view["T-102"]["versions"])),
                         ("cancelled", False, 2))
        self.assertEqual((view["T-101"]["status"], view["T-101"]["reminders"]), ("live", True))
        self.assertEqual(view["T-105"]["predecessor"], "T-102")
        self.assertEqual((view["T-103"]["status"], view["T-103"]["resolution"]), ("live", "observed"))
        self.assertEqual(digest(out), D20)

    def test_b_changed(self):
        original = run_20()
        out = run_20(drop_live=True)
        t103 = out["view"]["T-103"]
        self.assertEqual((t103["status"], t103["resolution"], t103["reminders"], len(t103["versions"])),
                         ("live", "unresolved", True, 1))
        self.assertEqual(out["events"][1][-1], {"tender": "T-103", "event": "listing-disappeared", "at": "2026-12-15"})
        self.assertEqual({k: v for k, v in out["view"].items() if k != "T-103"},
                         {k: v for k, v in original["view"].items() if k != "T-103"})

    def test_a_replay(self):
        again = self.assert_replay("b17-20", run_20, D20)
        self.assertEqual(again["view"]["T-102"]["status"], "cancelled")


class TestGroupB17_4(B17Case):
    """B17-4 Bid, paper and opening reminders stay separate despite a later listing end; replay is unchanged."""

    def test_group_check(self):
        out = run_g4()
        self.assertEqual(out["plan"], [
            {"key": "Wind XII|online_submission", "on": "2026-12-17"},
            {"key": "Wind XII|opening", "on": "2026-12-21"},
            {"key": "Wind XII|paper_submission", "on": "2026-12-19"},
            {"key": F.GMDC_REF + "|price/online", "on": "2027-01-12T18:00:00+05:30"},
            {"key": F.GMDC_REF + "|technical/physical", "on": "2027-01-12T18:00:00+05:30"}])
        self.assertFalse(any(p["on"].startswith("2028") for p in out["plan"]))
        self.assertEqual((out["meta"]["listing_expiry"], out["excluded"][0]["reason"]), ("2028-03-31", "listing-end"))
        self.assertEqual(len(out["wind_sources"]), 2)
        self.assertEqual(digest(out), DG4)
        ledger = Ledger(self.tmpdir() / "g4.jsonl")
        self.assertEqual(ledger.put("b17-g4", out), "written")
        before = ledger.bytes()
        self.assertEqual(ledger.put("b17-g4", run_g4()), "duplicate")
        self.assertEqual(ledger.bytes(), before)
