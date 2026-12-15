"""B03 group 5 (coverage sample): A, B and A-prime runs on synthetic audit sets, AAI IDs, traces and windows."""
from v3.b03 import coverage as C
from v3.b03 import fixtures as F
from v3.b03.common import Rejected, digest
from v3.b03.tests.base import B03Case

D21 = "161983ad81ed7ce19578f4c7e38d946351bdc32251a369e01a364ffad4e8575e"
D22 = "268abf75af0785fc7539cbbfae324ffcf667bdad13133a896db7bdd9505ce304"
D23 = "f68c3f8a93a3e16196b02c694c2ce197b6412e382e9740aeacbf9b534ac0431c"
D24 = "4ccbbf047f68bc9d38fc8ba1a137eb65b07e2406841875d9ecd4c54abf966d43"
D25 = "64e83d99465cb1ec59721d697453456a961440e39c380bd278426df32aa2ea87"
DG5 = "2ecf78079e4289aacf2134257ee6501838abebe0e2a9c86ef8d5f6f4c23604b7"


def frozen_sets():
    return (C.freeze_set("official-ledger", F.ledger_items(), F.CUTOFF, F.FROZEN_AT, "synthetic ledger export, desk L",
                         "ledger-export"),
            C.freeze_set("buyer-first", F.buyer_items(), F.CUTOFF, F.FROZEN_AT, "synthetic district board walk, desk B",
                         "district-board"))


def run_21(later=()):
    ledger, buyer = frozen_sets()
    return C.audit(ledger, buyer, F.search_output(), F.VIEWED_AT, later)


def run_22():
    aai = C.validate_aai(F.aai_rows())
    return {"set": aai["digest"], "with_history": C.compare_aai(aai, F.aai_history(F.aai_rows())),
            "without_history": C.compare_aai(aai, None)}


def run_23(traces=None, search=("M4",)):
    traces = traces or F.miss_traces()
    return C.classify_misses(sorted(traces), traces, list(search), F.AUDIT_CUTOFF)


def run_24(extra=()):
    scored = C.score_window(F.scored_week())
    return {"window": scored, "recovery": C.recovery_run(scored, F.rescan(extra), "REC-W10-1")}


def run_25(records=None):
    return C.report(records or F.revision_records(), F.ORIGINAL_MISSES)


class TestB03_21(B03Case):
    """B03.21 A local notice absent from the portal stays in the separately frozen buyer-first audit."""

    def test_a_original(self):
        out = run_21()
        self.assertEqual((out["ledger"]["size"], out["ledger"]["found"], out["ledger"]["missing"]), (8, 6, ["LED-04", "LED-07"]))
        self.assertEqual((out["buyer_first"]["size"], out["buyer_first"]["missing"]), (3, ["DIST-B-03"]))
        self.assertEqual(out["buyer_first"]["not_on_portal"], ["DIST-B-03"])
        self.assertEqual(out["post_cutoff"], [])
        self.assertEqual(digest(out), D21)

    def test_b_changed(self):
        original = run_21()
        late = F.late_district_notice()
        with self.assertRaises(Rejected) as caught:
            C.freeze_set("buyer-first", F.buyer_items() + [late], F.CUTOFF, F.FROZEN_AT, "synthetic district board walk, desk B",
                         "district-board")
        self.assertEqual(caught.exception.detail, {"ids": ["DIST-B-09"], "cutoff": F.CUTOFF})
        out = run_21([late])
        self.assertEqual(out["post_cutoff"], ["DIST-B-09"])
        self.assertEqual(out["buyer_first"], original["buyer_first"])
        self.assertIn("DIST-B-03", out["buyer_first"]["missing"])
        self.assertEqual(out["ledger"], original["ledger"])
        ledger, buyer = frozen_sets()
        with self.assertRaises(Rejected) as viewed:
            C.audit(ledger, dict(buyer, frozen_at="2026-04-03T00:00"), F.search_output(), F.VIEWED_AT)
        self.assertEqual(viewed.exception.reason, "set-altered")
        refrozen = C.freeze_set("buyer-first", F.buyer_items(), F.CUTOFF, "2026-04-03T00:00", "synthetic district board walk, desk B",
                                "district-board")
        with self.assertRaises(Rejected) as after:
            C.audit(ledger, refrozen, F.search_output(), F.VIEWED_AT)
        self.assertEqual(after.exception.reason, "frozen-after-viewing")

    def test_a_replay(self):
        self.assert_replay("b03-21", run_21, D21)


class TestB03_22(B03Case):
    """B03.22 All 145 March AAI IDs are compared to dated independent history or marked unavailable."""

    def test_a_original(self):
        out = run_22()
        self.assertEqual({k: out["with_history"][k] for k in ("status", "of", "compared", "matched", "match_rate")},
                         {"status": "compared", "of": 145, "compared": 145, "matched": 143, "match_rate": "143/145"})
        self.assertEqual(out["with_history"]["absent_in_history"], ["2026_AAI_900007_1", "2026_AAI_900099_1"])
        self.assertEqual((out["without_history"]["status"], out["without_history"]["match_rate"]), ("unavailable", None))
        self.assertEqual(digest(out), D22)

    def test_b_changed(self):
        original = run_22()
        frozen = C.validate_aai(F.aai_rows())
        rows = F.aai_rows()
        rows[10] = dict(rows[11])
        with self.assertRaises(Rejected) as caught:
            C.validate_aai(rows, frozen)
        self.assertEqual(caught.exception.detail, {"rows": 145, "distinct": 144, "duplicates": ["2026_AAI_900011_1"],
                                                   "outside": [], "dropped": ["2026_AAI_900010_1"]})
        with self.assertRaises(Rejected):
            C.validate_aai(rows)
        self.assertEqual(frozen["digest"], original["set"])
        undated = C.compare_aai(frozen, dict(F.aai_history(F.aai_rows()), as_of=None))
        self.assertEqual((undated["status"], undated["reason"]), ("unavailable", "independent-history-undated"))

    def test_a_replay(self):
        self.assert_replay("b03-22", run_22, D22)


class TestB03_23(B03Case):
    """B03.23 A captured notice absent from search is an indexing miss when upstream stages passed."""

    def test_a_original(self):
        out = run_23()
        self.assertEqual(out["hits"], ["M4"])
        self.assertEqual(out["misses"], {"M1": "discovery", "M2": "rights", "M3": "parsing", "M5": "timing"})
        self.assertEqual(out["late_arrivals"], ["M6"])
        self.assertEqual(digest(out), D23)

    def test_b_changed(self):
        original = run_23()
        traces = F.miss_traces()
        traces["M4"]["index"]["at"] = "2026-04-01T00:00"
        out = run_23(traces, search=())
        self.assertEqual(out["misses"]["M4"], "index")
        self.assertEqual(out["hits"], [])
        self.assertEqual({k: v for k, v in out["misses"].items() if k != "M4"}, original["misses"])
        self.assertEqual(out["late_arrivals"], original["late_arrivals"])
        self.assertEqual(out["by_stage"]["index"], 1)
        # Every recorded stage, index included, passed before the cutoff, yet M4 is absent from search.
        upstream_ok = run_23(F.miss_traces(), search=())
        self.assertEqual(upstream_ok["misses"]["M4"], "index")
        self.assertEqual(upstream_ok["hits"], [])
        self.assertEqual({k: v for k, v in upstream_ok["misses"].items() if k != "M4"}, original["misses"])

    def test_a_replay(self):
        self.assert_replay("b03-23", run_23, D23)


class TestB03_24(B03Case):
    """B03.24 A backdated late insertion lands in recovery totals and never lifts the original recall."""

    def test_a_original(self):
        out = run_24()
        self.assertEqual((out["window"]["recall"], out["window"]["missed"]), ("19/20", ["W10-N07"]))
        self.assertEqual(out["recovery"]["totals"], {"recovered-miss": 1, "late-insertion": 0})
        self.assertEqual(digest(out), D24)

    def test_b_changed(self):
        original = run_24()
        out = run_24([F.BACKDATED])
        self.assertEqual(out["recovery"]["totals"], {"recovered-miss": 1, "late-insertion": 1})
        self.assertIn({"id": "W10-N21", "kind": "late-insertion", "first_visible": "2026-03-25T08:00"},
                      out["recovery"]["detections"])
        self.assertEqual(out["window"], original["window"])
        self.assertEqual(out["recovery"]["original_recall"], "19/20")
        self.assertEqual(out["recovery"]["window_digest"], original["window"]["digest"])
        with self.assertRaises(Rejected) as caught:
            C.recovery_run(dict(original["window"], recall="20/20"), F.rescan([F.BACKDATED]), "REC-W10-2")
        self.assertEqual(caught.exception.reason, "window-altered")

    def test_a_replay(self):
        self.assert_replay("b03-24", run_24, D24)


class TestB03_25(B03Case):
    """B03.25 One two-lot invitation with one material revision is one unique opportunity."""

    def test_a_original(self):
        out = run_25()
        self.assertEqual((out["unique_opportunities"], out["material_revisions"], out["lots"]), (2, 1, 3))
        self.assertEqual(out["per_invitation"]["INV-A"], {"opportunities": 1, "lots": 2, "material_revisions": 1})
        self.assertEqual((out["recovered_misses"], out["open_misses"]), (["INV-A"], ["INV-C"]))
        self.assertEqual(digest(out), D25)

    def test_b_changed(self):
        original = run_25()
        replay = dict(F.revision_records()[2], observed=4, title="DEPOT  Lighting ")
        out = run_25(F.revision_records() + [replay])
        self.assertEqual(out, original)
        material = dict(F.revision_records()[2], observed=5, deadline="2026-05-26T15:00")
        moved = run_25(F.revision_records() + [replay, material])
        self.assertEqual((moved["unique_opportunities"], moved["material_revisions"], moved["lots"]), (2, 2, 3))
        self.assertEqual(moved["per_invitation"]["INV-B"], original["per_invitation"]["INV-B"])

    def test_a_replay(self):
        self.assert_replay("b03-25", run_25, D25)


def g5_sets():
    page = C.freeze_set("official-ledger", F.first_page_items(), F.CUTOFF, F.FROZEN_AT, "synthetic SYN-STATE listing, page 1",
                        "first-page")
    roster = C.freeze_set("buyer-first", F.roster_items(), F.CUTOFF, F.FROZEN_AT, "synthetic SYN-STATE buyer roster draw",
                          "statewide-roster")
    return page, roster


def run_g5():
    page, roster = g5_sets()
    scores = C.audit(page, roster, F.sample_output(), F.VIEWED_AT)
    return {"allowed": C.describe_claim(page, scores["ledger"], "first-page"),
            "statewide": C.describe_claim(roster, scores["buyer_first"], "statewide")}


class TestGroupB03_5(B03Case):
    """B03-5 A recall figure from a frozen page-1 set keeps its page-1 wording, however the caller asks."""

    def test_group_check(self):
        out = run_g5()
        page_label = "first-page of synthetic SYN-STATE listing, page 1: 10/10"
        self.assertEqual(out["allowed"], {"label": page_label, "scope": "first-page", "rate": "10/10"})
        self.assertEqual(out["statewide"], {"label": "statewide-roster of synthetic SYN-STATE buyer roster draw: 96/100",
                                            "scope": "statewide", "rate": "96/100"})
        page, roster = g5_sets()
        scores = C.audit(page, roster, F.sample_output(), F.VIEWED_AT)
        with self.assertRaises(Rejected) as caught:
            C.describe_claim(page, scores["ledger"], "statewide")
        self.assertEqual((caught.exception.reason, caught.exception.detail),
                         ("scope-overclaim", {"frame": "first-page", "allowed": page_label}))
        relabelled = dict(page, frame="statewide-roster")
        with self.assertRaises(Rejected) as edited:
            C.describe_claim(relabelled, scores["ledger"], "statewide")
        self.assertEqual(edited.exception.reason, "set-altered")
        with self.assertRaises(Rejected) as audited:
            C.audit(relabelled, roster, F.sample_output(), F.VIEWED_AT)
        self.assertEqual(audited.exception.reason, "set-altered")
        with self.assertRaises(Rejected) as borrowed:
            C.describe_claim(page, scores["buyer_first"], "statewide")
        self.assertEqual(borrowed.exception.reason, "score-not-from-set")
        with self.assertRaises(Rejected) as unknown:
            C.freeze_set("official-ledger", F.first_page_items(), F.CUTOFF, F.FROZEN_AT, "x", "frozen statewide frame")
        self.assertEqual(unknown.exception.reason, "unknown-frame")
        self.assertEqual(C.describe_claim(roster, scores["buyer_first"], "statewide"), out["statewide"])
        self.assert_replay("b03-g5", run_g5, DG5)
