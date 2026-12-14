"""B19 group 4 (event attribution): A, B and A-prime runs on synthetic training NITs, corrigenda and utility files."""
from v3.b19 import events as E
from v3.b19 import fixtures as F
from v3.b19.common import Ledger, digest
from v3.b19.tests.base import B19Case

D16 = "1a302711af582979fe537326e26117bcc2727a9f740125114b3449b32034b1c5"
D17 = "6e5cf78a8b87a3cac5719deab6aa3bbdb06896a59c9354f4045f530eb5fba59f"
D18 = "8b98da75a5346ef1493d6a7f9a84258bd2bfb7fb3984bc45d076b402f5b77c66"
D19 = "a2d1b0febfa30b475d733bddf37146c5ddccd2b95205edddf918002e682a8541"
D20 = "2413b5d336b07bd7863f0bb668e0e330d6b35ad13314505824398bcc3e2d36d9"
DG4 = "5a830d7c4f8fd66fcfec58afb6184b6aa78769d14f6c78b118742cd899616017"
ORIGINAL = {"submission": "2026-08-13T18:00", "technical_opening": "2026-08-16T11:00"}
REVISED = {"submission": "2026-08-31T18:00", "technical_opening": "2026-09-02T12:00"}


def store():
    s = E.TenderStore()
    s.add(E.event_dates(F.training_nit(), F.bulletin_listing()))
    s.add(E.event_dates(F.TRAINING_B_NIT, F.bulletin_listing(F.TRAINING_B_ID)))
    return s


def run_16(posted="24.07.2026 10:15"):
    return E.event_dates(F.training_nit(), F.bulletin_listing(posted=posted))


def run_17(opening_row_first=False):
    s = store()
    outcome = s.apply(F.corrigendum(F.NSTIAM_ID, opening_row_first))
    return {"outcome": outcome, "records": {t: s.view(t) for t in sorted(s.records)}}


def run_18(target=F.NSTIAM_ID):
    s = store()
    try:
        s.apply(F.corrigendum(with_id=False))
        review = None
    except E.Rejected as exc:
        review = exc.reason
    outcome = s.apply(F.corrigendum(target))
    return {"outcome": outcome, "review": review, "records": {t: s.view(t) for t in sorted(s.records)}}


def run_19(reverse=False):
    r = E.Rounds()
    first = r.run(F.utility_events(reverse))
    replay = [r.apply(e) for e in F.utility_events() if "/ext-" in e["url"]]
    return dict(r.view(), outcomes=first, replay=replay)


def run_20(truncate=False):
    return E.resolve_references(F.publications(truncate), F.UTILITY_TENDERS)


def run_g4():
    return E.common_schedule([F.training_nit(), F.TRAINING_B_NIT],
                             [F.bulletin_listing(), F.bulletin_listing(F.TRAINING_B_ID)],
                             [F.corrigendum(), F.corrigendum(F.TRAINING_B_ID)])


class TestB19_16(B19Case):
    """B19.16 The NSTIAM NIT dated 21 Jul and listed 24 Jul keeps its 13 Aug 18:00 deadline; posting is separate."""

    def test_a_original(self):
        out = run_16()
        self.assertEqual({k: v for k, v in out.items() if k != "listing"},
                         {"tender_id": F.NSTIAM_ID, "issued": "2026-07-21", "posted": "2026-07-24T10:15",
                          "submission": "2026-08-13T18:00", "technical_opening": "2026-08-16T11:00", "flags": []})
        self.assertEqual(digest(out), D16)

    def test_b_changed(self):
        original = run_16()
        out = run_16(posted="04.08.2026 09:30")
        self.assertEqual(out["posted"], "2026-08-04T09:30")
        self.assertEqual({k: v for k, v in out.items() if k != "posted"},
                         {k: v for k, v in original.items() if k != "posted"})
        self.assertEqual(out["submission"], "2026-08-13T18:00")
        sibling = E.event_dates(F.TRAINING_B_NIT, F.bulletin_listing(F.TRAINING_B_ID))
        self.assertEqual((sibling["tender_id"], sibling["posted"], sibling["submission"]),
                         (F.TRAINING_B_ID, "2026-07-24T10:15", "2026-08-13T18:00"))

    def test_a_replay(self):
        again = self.assert_replay("b19-16", run_16, D16)
        self.assertEqual(again["issued"], "2026-07-21")


class TestB19_17(B19Case):
    """B19.17 2026_WBSMB_1033580_1 shows 31 Aug 18:00 and 2 Sep noon with its original values kept."""

    def test_a_original(self):
        out = run_17()
        rec = out["records"][F.NSTIAM_ID]
        self.assertEqual((rec["original"], rec["current"]), (ORIGINAL, REVISED))
        self.assertEqual([(h["field"], h["old"], h["new"], h["dated"]) for h in rec["history"]],
                         [("submission", "2026-08-13T18:00", "2026-08-31T18:00", "2026-08-10"),
                          ("technical_opening", "2026-08-16T11:00", "2026-09-02T12:00", "2026-08-10")])
        self.assertEqual(out["records"][F.TRAINING_B_ID], {"original": ORIGINAL, "current": ORIGINAL, "history": []})
        self.assertEqual(digest(out), D17)

    def test_b_changed(self):
        original = run_17()
        out = run_17(opening_row_first=True)
        self.assertEqual(out["records"][F.NSTIAM_ID], original["records"][F.NSTIAM_ID])
        self.assertEqual(out["outcome"]["fields"], ["submission", "technical_opening"])
        self.assertEqual(out["records"][F.TRAINING_B_ID], original["records"][F.TRAINING_B_ID])

    def test_a_replay(self):
        again = self.assert_replay("b19-17", run_17, D17)
        s = store()
        self.assertEqual([s.apply(F.corrigendum())["outcome"], s.apply(F.corrigendum())["outcome"]],
                         ["applied", "duplicate"])
        self.assertEqual(len(s.view(F.NSTIAM_ID)["history"]), 2)
        self.assertEqual(again["records"][F.NSTIAM_ID]["current"], REVISED)


class TestB19_18(B19Case):
    """B19.18 An amendment for 2026_WBSMB_1034792_1 never changes 2026_WBSMB_1033580_1, whatever its text and dates."""

    def test_a_original(self):
        out = run_18()
        self.assertEqual((out["outcome"]["tender_id"], out["outcome"]["outcome"], out["review"]),
                         (F.NSTIAM_ID, "applied", "absent-target"))
        self.assertEqual(out["records"][F.TRAINING_B_ID]["history"], [])
        self.assertEqual(digest(out), D18)

    def test_b_changed(self):
        s = store()
        s.apply(F.corrigendum(F.NSTIAM_ID))
        before = s.view(F.NSTIAM_ID)
        out = s.apply(F.corrigendum(F.TRAINING_B_ID))  # otherwise identical text, description and dates
        self.assertEqual((out["tender_id"], out["outcome"]), (F.TRAINING_B_ID, "applied"))
        self.assertEqual(s.view(F.NSTIAM_ID), before)
        self.assertEqual([h["corrigendum"] for h in s.view(F.TRAINING_B_ID)["history"]],
                         [F.TRAINING_B_ID + "/C1"] * 2)
        fresh = run_18(target=F.TRAINING_B_ID)
        self.assertEqual(fresh["records"][F.NSTIAM_ID], {"original": ORIGINAL, "current": ORIGINAL, "history": []})
        unknown = self.rejected(s.apply, F.corrigendum("2026_WBSMB_1039999_1"))
        self.assertEqual(unknown.reason, "unknown-target")

    def test_a_replay(self):
        again = self.assert_replay("b19-18", run_18, D18)
        self.assertEqual(again["records"][F.NSTIAM_ID]["current"], REVISED)


class TestB19_19(B19Case):
    """B19.19 WBSEDCL /706 cancels /644 and /705 cancels /643; replaying an earlier extension leaves both cancelled."""

    def test_a_original(self):
        out = run_19()
        self.assertEqual(out["cancellations"], {"WBSEDCL/KKD/705": "WBSEDCL/KKD/643",
                                                "WBSEDCL/KKD/706": "WBSEDCL/KKD/644"})
        self.assertEqual({k: (v["state"], v["extensions"]) for k, v in out["rounds"].items()},
                         {"WBSEDCL/KKD/643": ("cancelled", ["WBSEDCL/KKD/690"]),
                          "WBSEDCL/KKD/644": ("cancelled", ["WBSEDCL/KKD/691"])})
        self.assertEqual(out["replay"], ["ignored-after-cancellation"] * 2)
        self.assertEqual(out["unresolved"], [])
        self.assertEqual(digest(out), D19)

    def test_b_changed(self):
        original = run_19()
        out = run_19(reverse=True)
        self.assertEqual(out["cancellations"], original["cancellations"])
        self.assertEqual(out["rounds"], original["rounds"])
        self.assertEqual(out["outcomes"], original["outcomes"])
        self.assertEqual(out["rounds"]["WBSEDCL/KKD/644"]["cancelled_by"], "WBSEDCL/KKD/706")

    def test_a_replay(self):
        again = self.assert_replay("b19-19", run_19, D19)
        self.assertEqual({v["state"] for v in again["rounds"].values()}, {"cancelled"})


class TestB19_20(B19Case):
    """B19.20 Complete IDs and references match with every source link kept; fragments and ties wait for review."""

    def test_a_original(self):
        out = run_20()
        self.assertEqual([(m["pub"], m["basis"]) for m in out["matches"]["2026_WBSED_1029644_1"]],
                         [("UTIL-644", "buyer+reference"), ("BULL-644", "buyer+reference"), ("PORTAL-644", "full-id")])
        self.assertEqual([m["pub"] for m in out["matches"]["2026_WBSED_1029643_1"]], ["UTIL-643"])
        self.assertEqual(out["pending"], [{"pub": "DIST-RPHD-38", "url": "https://birbhum.district.invalid/tenders/rphd-38",
                                           "reason": "tie",
                                           "candidates": ["2026_WBHFW_1031138_1", "2026_WBHFW_1032238_1"]}])
        self.assertEqual(digest(out), D20)

    def test_b_changed(self):
        original = run_20()
        out = run_20(truncate=True)
        self.assertEqual([m["pub"] for m in out["matches"]["2026_WBSED_1029644_1"]], ["UTIL-644", "PORTAL-644"])
        self.assertEqual(out["pending"][0], {"pub": "BULL-644", "url": F.BULLETIN + "/bulletin?page=1#644",
                                             "reason": "incomplete-reference", "candidates": ["2026_WBSED_1029644_1"]})
        self.assertEqual(out["pending"][1:], original["pending"])
        self.assertEqual(out["matches"]["2026_WBSED_1029643_1"], original["matches"]["2026_WBSED_1029643_1"])

    def test_a_replay(self):
        again = self.assert_replay("b19-20", run_20, D20)
        self.assertEqual(len(again["matches"]["2026_WBSED_1029644_1"]), 3)


class TestGroupB19_4(B19Case):
    """B19-4 Two training IDs with one schedule and same-day corrigenda stay two records; replay is unchanged."""

    def test_group_check(self):
        out = run_g4()
        self.assertEqual(sorted(out["records"]), [F.NSTIAM_ID, F.TRAINING_B_ID])
        for tid, rec in out["records"].items():
            self.assertEqual((rec["original"], rec["current"]), (ORIGINAL, REVISED))
            self.assertEqual({h["corrigendum"] for h in rec["history"]}, {tid + "/C1"})
        self.assertEqual(out["same_schedule_pairs"], [[F.NSTIAM_ID, F.TRAINING_B_ID]])
        self.assertEqual((out["merged"], out["kept_apart_because"]), ([], "different full tender IDs"))
        self.assertNotEqual(out["digests"][F.NSTIAM_ID], out["digests"][F.TRAINING_B_ID])
        self.assertEqual(digest(out), DG4)
        ledger = Ledger(self.tmpdir() / "g4.jsonl")
        self.assertEqual(ledger.put("b19-g4", out), "written")
        before = ledger.bytes()
        self.assertEqual(ledger.put("b19-g4", run_g4()), "duplicate")
        self.assertEqual(ledger.bytes(), before)
