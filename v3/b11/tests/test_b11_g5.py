"""B11 group 5 (Bihar holdout): A, B and A-prime runs on a synthetic division draw, channel results, scans and table."""
from v3.b11 import census as C
from v3.b11 import fixtures as F
from v3.b11 import holdout as H
from v3.b11.common import digest
from v3.b11.tests.base import B11Case

D21 = "b3cc7bdd99878a027cf1bf76459fe77719059db24ee372a71b8110f8783dbe44"
D22 = "2f28f62733a3def7ab72d880a1e1155260846ef0078f199c9e6648f1066dee1c"
D23 = "510db875ee2e5169657b349764b2ef9f1ba28df49a7a87ead49b948c0c7d782e"
D24 = "bd23a6064bc5facf61df5def6b52b24c7e71a8c65c223eb6f9e25d53d188a1dd"
D25 = "3dfa0d14f7f599035ab51daa9392525dc1493d7a818c424862f08d708bfe227a"
DG5 = "483e8bb7028d3ed13fb5dfdcebaf354f26ef7a3cb5a1390f336cdb2e9fdf6146"
FULL = [i for n in (1, 2, 3, 4) for i in F.SCAN_PAGES[n]]
DEPTS = sorted(C.reconcile_menu(F.menu(), F.allocation(), F.grants())["departments"])


def run_21(drop_rural_division=None):
    return H.freeze_holdout(F.DIVISIONS, F.holdout_candidates(drop_rural_division), F.HOLDOUT_SEED, F.HOLDOUT_START)


def run_22(late_portal=False):
    return H.credit_channels(F.frozen(), F.PRESS, F.repairs(late_portal), F.COMPARED_AT)


def run_23(strip_time=False):
    return H.correction_elapsed(F.corrections(strip_time))


def run_24(first_pages=(1, 2, 3, 4), resume_pages=None):
    state = H.scan_window(F.scan_state(), "W2", F.pages(first_pages), 4)
    if resume_pages:
        state = H.scan_window(state, "W2", F.pages(resume_pages), 4, resume=True)
    return state


def run_25(drop_direct=False):
    return H.department_table(DEPTS, F.CALLS, F.revisions(drop_direct), F.LOCAL_CHECKS, F.MISSED)


def run_g5(first_sample=F.FIRST_SAMPLE):
    credit = H.credit_channels(F.holdout_frozen(), F.holdout_press(), [], F.COMPARED_AT)
    return H.holdout_verify(run_21(), first_sample, F.holdout_records(), credit)


class TestB11_21(B11Case):
    """B11.21 Every division gives a dated urban and rural draw or an explicit missing-evidence item."""

    def test_a_original(self):
        out = run_21()
        self.assertEqual((len(out["draws"]), out["missing"]), (18, []))
        self.assertEqual(out["draws"][:2], [
            {"division": "Bhagalpur", "kind": "urban", "office": "ULB Bhagalpur", "date": "2026-12-15"},
            {"division": "Bhagalpur", "kind": "rural", "office": "Block HQ Banka", "date": "2026-12-16"}])
        self.assertEqual(sorted({d["division"] for d in out["draws"]}), sorted(F.DIVISIONS))
        self.assertEqual(digest(out), D21)

    def test_b_changed(self):
        original = run_21()
        out = run_21(drop_rural_division="Kosi")
        self.assertEqual(out["missing"], [{"division": "Kosi", "kind": "rural", "date": "2026-12-20",
                                           "reason": "no-candidates"}])
        self.assertEqual(len(out["draws"]), 17)
        self.assertEqual([d for d in original["draws"] if d not in out["draws"]],
                         [{"division": "Kosi", "kind": "rural", "office": "Block HQ Supaul", "date": "2026-12-20"}])
        kosi_urban = [d for d in out["draws"] if d["division"] == "Kosi"]
        self.assertEqual(kosi_urban, [d for d in original["draws"] if d["division"] == "Kosi" and d["kind"] == "urban"])

    def test_a_replay(self):
        again = self.assert_replay("b11-21", run_21, D21)
        self.assertEqual(again["digest"], run_21()["digest"])


class TestB11_22(B11Case):
    """B11.22 A portal ID added after the press comparison is logged as a repair and never credited to eProc2."""

    def test_a_original(self):
        out = run_22()
        self.assertEqual(out["recall"], {"district": "2/6", "eproc2": "3/6", "offline": "1/6", "utility": "1/6"})
        self.assertEqual((out["found_by"]["012348|PKG-01"], out["missed"]), (["district"], ["012350|PKG-01"]))
        self.assertEqual(digest(out), D22)

    def test_b_changed(self):
        original = run_22()
        out = run_22(late_portal=True)
        self.assertEqual((out["recall"], out["found_by"]), (original["recall"], original["found_by"]))
        self.assertEqual(out["repairs"], [{"channel": "eproc2", "pr": "012348", "package": "PKG-01",
                                           "at": "2026-12-11T12:00", "credited": False, "after_comparison": True}])
        late = F.frozen()
        late["eproc2"]["frozen_at"] = "2026-12-11T11:00"
        self.assertEqual(self.rejected(H.credit_channels, late, F.PRESS, [], F.COMPARED_AT).reason,
                         "not-frozen-before-review")

    def test_a_replay(self):
        again = self.assert_replay("b11-22", run_22, D22)
        self.assertEqual(again["repairs"], [])


class TestB11_23(B11Case):
    """B11.23 A date-only eProc2 correction shows local-day bounds, never minute-level elapsed time."""

    def test_a_original(self):
        out = run_23()
        self.assertEqual((out["eproc2"]["minute_level"], out["bsptcl-board"]["minute_level"]), ([20, 90], [20]))
        self.assertEqual(out["eproc2"]["bounded"], [])
        self.assertEqual(digest(out), D23)

    def test_b_changed(self):
        original = run_23()
        out = run_23(strip_time=True)
        row = out["eproc2"]["rows"][1]
        self.assertEqual(row, {"id": "C-EP2-35-1", "precision": "date", "minutes": None, "bounds": [0, 750]})
        self.assertEqual((out["eproc2"]["minute_level"], out["eproc2"]["bounded"]), ([20], ["C-EP2-35-1"]))
        self.assertEqual(out["eproc2"]["rows"][0], original["eproc2"]["rows"][0])
        self.assertEqual(out["bsptcl-board"], original["bsptcl-board"])

    def test_a_replay(self):
        again = self.assert_replay("b11-23", run_23, D23)
        self.assertEqual(again["eproc2"]["minute_level"], [20, 90])


class TestB11_24(B11Case):
    """B11.24 An interrupted scan stays open, resumes with overlap and loses, duplicates or cancels nothing."""

    def test_a_original(self):
        out = run_24()
        self.assertEqual((out["alerts"], out["windows"]["W2"]["state"]), (["A05", "A12", "A17", "A18"], "complete"))
        self.assertEqual(H.compare_full(out, FULL), {"lost": [], "duplicate_alerts": 0, "cancelled": []})
        self.assertEqual(digest(out), D24)

    def test_b_changed(self):
        cut = run_24(first_pages=(1, 2))
        window = cut["windows"]["W2"]
        self.assertEqual((window["state"], window["resume_from"], cut["alerts"], cut["cancelled"]),
                         ("partial", 2, ["A05"], []))
        self.assertEqual(H.compare_full(cut, FULL)["lost"], ["A12", "A17", "A18"])
        self.assertEqual(cut["windows"]["W1"], F.scan_state()["windows"]["W1"])
        healed = run_24(first_pages=(1, 2), resume_pages=(2, 3, 4))
        self.assertEqual((healed["windows"]["W2"]["state"], healed["alerts"]), ("complete", ["A05", "A12", "A17", "A18"]))
        self.assertEqual(H.compare_full(healed, FULL), {"lost": [], "duplicate_alerts": 0, "cancelled": []})
        middle = run_24(first_pages=(1, 2, 4), resume_pages=(2, 3, 4))
        self.assertEqual(sorted(middle["alerts"]), ["A05", "A12", "A17", "A18"])
        self.assertEqual(H.compare_full(middle, FULL), {"lost": [], "duplicate_alerts": 0, "cancelled": []})
        self.assertEqual(self.rejected(run_24, first_pages=(1, 2), resume_pages=(3, 4)).reason, "resume-without-overlap")

    def test_a_replay(self):
        again = self.assert_replay("b11-24", run_24, D24)
        self.assertEqual(len(again["alerts"]), 4)


class TestB11_25(B11Case):
    """B11.25 Without the direct eProc2 revision a department with only a district copy stays limited."""

    def test_a_original(self):
        out = run_25()
        self.assertEqual((out["full"], out["limited"], len(out["no-evidence"]), out["phase_chain"]),
                         (["ENERGY"], ["BCD", "RWD"], 43, True))
        self.assertEqual(out["rows"]["RCD"]["missed_files"], ["BOQ-02.xls"])
        self.assertEqual(len(out["rows"]), 46)
        self.assertEqual(digest(out), D25)

    def test_b_changed(self):
        original = run_25()
        out = run_25(drop_direct=True)
        energy = out["rows"]["ENERGY"]
        self.assertEqual((energy["status"], energy["flags"], energy["district_copies"]),
                         ("limited", ["missing-eproc2-revision"], ["REV-46-1-D"]))
        self.assertEqual((out["full"], out["phase_chain"]), ([], False))
        self.assertEqual(out["rows"]["BCD"], original["rows"]["BCD"])
        self.assertEqual(out["rows"]["RCD"], original["rows"]["RCD"])

    def test_a_replay(self):
        again = self.assert_replay("b11-25", run_25, D25)
        self.assertTrue(again["phase_chain"])


class TestGroupB11_5(B11Case):
    """B11-5 One rural and one city record from drawn offices outside the first sample are checked independently."""

    def test_group_check(self):
        out = run_g5()
        self.assertEqual(out["picks"]["urban"], {"record": "HR-U-05", "office": "ULB Bhagalpur", "date": "2026-12-15",
                                                 "found_by": ["district"], "verified": True})
        self.assertEqual(out["picks"]["rural"], {"record": "HR-R-03", "office": "Block HQ Banka", "date": "2026-12-16",
                                                 "found_by": ["offline"], "verified": True})
        for pick in out["picks"].values():
            self.assertNotIn(pick["office"], F.FIRST_SAMPLE)
        wider = run_g5(F.FIRST_SAMPLE + ["ULB Bhagalpur", "Block HQ Banka"])
        self.assertEqual({k: (v["office"], v["verified"]) for k, v in wider["picks"].items()},
                         {"rural": ("Block HQ Supaul", False), "urban": ("ULB Madhubani", False)})
        everyone = [r["office"] for r in F.holdout_records() if r["kind"] == "rural"]
        self.assertEqual(run_g5(everyone)["missing"], [{"kind": "rural", "reason": "no-record-outside-first-sample"}])
        self.assert_replay("b11-g5", run_g5, DG5)
