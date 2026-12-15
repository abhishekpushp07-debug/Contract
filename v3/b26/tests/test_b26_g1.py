"""B26 group 1 (Tamil Nadu): A, B and A-prime runs on synthetic coverage, chainage, buyers, copies and amendments."""
from v3.b26 import fixtures as F
from v3.b26 import tamilnadu as T
from v3.b26.common import diff, digest
from v3.b26.tests.base import B26Case

D01 = "df68c180ada84d9aa5d60214ca81f85c420cac7980804fb11a1a3c10696edf46"
D02 = "298d6dc0238a8be4b345cf8a7afa8630213b6b7c6f8d96475fd79c803bace784"
D03 = "87bd683155410ae5d434595ceb71dfb32a12559fe49f0a18869f9eed3c4ed2e6"
D04 = "188c26887e49e34219af1d26365308dc9ebbe3a949d4ede64c7b8e7b1da7bfb1"
D05 = "afd20ba4f2aa09402ea90209f8c53bba9afe1292b230e0d1cc9342df800eda34"
DG1 = "772d69a74c0ba45e36b66800e8b0857d2460c5ffbb756001c14baac85cf21694"
POWER = "SYN-TN-POWER-CORP"
ENERGY = "SYN-TN-ENERGY-DEPT"


def run_01(second=False):
    return T.coverage(F.tn_observations(), F.tn_roster(second))


def run_02(final="Km 18/200", row2_end="Km 6/800"):
    return T.read_highway(F.tn_highway(final, row2_end), F.TN_ROUTE_DISTRICTS)


def run_03(one_board=False):
    return T.sector_buyers(F.tn_sector_notices(one_board))


def run_04(district_file=False, issued_on="2026-11-04"):
    held = T.board_opportunities(F.tn_chennai_board())
    return T.opportunity_view(T.add_district_copy(held, F.tn_district_copy(district_file, issued_on)))


def run_05(threshold="2.00", clauses=None):
    return T.apply_corrigendum(clauses or F.tn_clauses(), F.tn_corrigendum(threshold))


def run_g1(drop_board_posting=False):
    return T.group_check(F.tn_group_observations(drop_board_posting), F.tn_roster(True), F.tn_sector_notices(True))


class TestB26_01(B26Case):
    """B26.01 An enterprise posting covers that enterprise only; the department is audited on its own entries."""

    def test_a_original(self):
        out = run_01()
        self.assertEqual({k: (v["status"], v["postings"]) for k, v in out["entities"].items()},
                         {ENERGY: ("no-own-posting", []), POWER: ("covered", ["OBS-TN-3"]),
                          F.TN_WATER: ("covered", ["OBS-TN-1"]), F.TN_DEPT: ("covered", ["OBS-TN-2"])})
        self.assertEqual(out["gaps"], [ENERGY])
        self.assertEqual(out["unmatched"], [])
        self.assertEqual(digest(out), D01)

    def test_b_changed(self):
        original = run_01()
        out = run_01(second=True)
        self.assertEqual(out["entities"][F.TN_SEWER], {"kind": "enterprise", "parent": F.TN_DEPT, "postings": [],
                                                       "status": "no-own-posting"})
        self.assertEqual(out["gaps"], [ENERGY, F.TN_SEWER])
        for sibling in (F.TN_WATER, F.TN_DEPT, POWER, ENERGY):
            self.assertEqual(out["entities"][sibling], original["entities"][sibling])
        self.assertEqual(out["unmatched"], original["unmatched"])
        roster = F.tn_roster(True)
        roster[F.TN_SEWER]["legal_name"] = roster[F.TN_WATER]["legal_name"]
        err = self.rejected(T.coverage, F.tn_observations(), roster)
        self.assertEqual((err.reason, err.detail), ("legal-name-shared", {"ids": [F.TN_SEWER, F.TN_WATER]}))

    def test_a_replay(self):
        again = self.assert_replay("b26-01", run_01, D01, between=lambda: run_01(second=True))
        self.assertEqual(again["entities"][F.TN_WATER]["status"], "covered")


class TestB26_02(B26Case):
    """B26.02 The highway invitation keeps its division and printed chainage when the span crosses a district line."""

    def test_a_original(self):
        out = run_02()
        self.assertEqual(out["division"], "SYN Highways Construction and Maintenance Division, Chengalpattu")
        self.assertEqual([(r["printed"], r["from_m"], r["to_m"], r["districts"]) for r in out["rows"]],
                         [(["Km 12/400", "Km 18/200"], 12400, 18200, ["Chengalpattu"]),
                          (["Km 4/050", "Km 6/800"], 4050, 6800, ["Chengalpattu"])])
        self.assertEqual(out["locations"], ["Chengalpattu"])
        self.assertEqual(digest(out), D02)

    def test_b_changed(self):
        original = run_02()
        out = run_02(final="Km 21/600")
        row = out["rows"][0]
        self.assertEqual((row["printed"], row["from_m"], row["to_m"], row["length_m"]),
                         (["Km 12/400", "Km 21/600"], 12400, 21600, 9200))
        self.assertEqual(row["districts"], ["Chengalpattu", "Kancheepuram"])
        self.assertEqual(out["locations"], ["Chengalpattu", "Kancheepuram"])
        self.assertEqual((out["division"], out["route_id"], out["ref"]),
                         (original["division"], original["route_id"], original["ref"]))
        self.assertEqual(out["rows"][1], original["rows"][1])
        err = self.rejected(run_02, "Km 10/000")
        self.assertEqual((err.reason, err.detail), ("chainage-reversed", {"ref": out["ref"], "row": 1}))
        err = self.rejected(run_02, "18.2 km")
        self.assertEqual((err.reason, err.detail), ("chainage-unreadable", {"marker": "18.2 km"}))

    def test_a_replay(self):
        again = self.assert_replay("b26-02", run_02, D02, between=lambda: run_02(final="Km 21/600"))
        self.assertEqual(again["rows"][0]["districts"], ["Chengalpattu"])


class TestB26_03(B26Case):
    """B26.03 Water, housing and power enterprises stay three buyers when one department board republishes them."""

    def test_a_original(self):
        out = run_03()
        self.assertEqual(out["buyer_count"], 3)
        self.assertEqual(sorted((v["legal_name"], v["sectors"]) for v in out["buyers"].values()),
                         [("SYN Tamil Nadu Housing Board", ["housing"]),
                          ("SYN Tamil Nadu Power Generation Corporation", ["power"]),
                          ("SYN Tamil Nadu Water Supply Board", ["water"])])
        self.assertEqual(len(out["publishers"]), 3)
        self.assertEqual(digest(out), D03)

    def test_b_changed(self):
        original = run_03()
        out = run_03(one_board=True)
        self.assertEqual(out["buyers"], original["buyers"])
        self.assertEqual(out["buyer_count"], 3)
        self.assertEqual(out["publishers"], [{"url": F.TN_PORTAL + "/org/housing-urban-dept",
                                              "notices": ["N-H", "N-P", "N-W"]}])
        notices = F.tn_sector_notices(True)
        notices[1]["legal_name"] = ""
        err = self.rejected(T.sector_buyers, notices)
        self.assertEqual((err.reason, err.detail), ("legal-name-missing", {"notice": "N-H"}))

    def test_a_replay(self):
        again = self.assert_replay("b26-03", run_03, D03, between=lambda: run_03(one_board=True))
        self.assertEqual(again["buyer_count"], 3)


class TestB26_04(B26Case):
    """B26.04 A district copy of a Chennai board notice adds a source link, never a second opportunity."""

    def test_a_original(self):
        out = run_04()
        self.assertEqual(out["count"], 2)
        first, second = out["rows"]
        self.assertEqual([(s["role"], s["printed_ref"]) for s in first["sources"]],
                         [("board", "SYN-GCC/ZONE9/RD/112/2026-27"), ("district-copy", "SYN-GCC/ZONE9/RD/112/2026-27")])
        self.assertEqual(len(second["sources"]), 1)
        self.assertEqual(digest(out), D04)

    def test_b_changed(self):
        original = run_04()
        out = run_04(district_file=True)
        self.assertEqual(out["count"], 2)
        first = out["rows"][0]
        self.assertEqual(first["key"], original["rows"][0]["key"])
        self.assertEqual([(s["role"], s["printed_ref"]) for s in first["sources"]],
                         [("board", "SYN-GCC/ZONE9/RD/112/2026-27"), ("district-copy", "SYN-CPT/DRDA/F-2231/2026")])
        self.assertEqual(out["rows"][1], original["rows"][1])
        err = self.rejected(run_04, True, "2026-11-05")
        self.assertEqual((err.reason, err.detail), ("copy-does-not-match-board",
                                                    {"cites": "SYN-GCC/ZONE9/RD/112/2026-27", "issued_on": "2026-11-05"}))

    def test_a_replay(self):
        again = self.assert_replay("b26-04", run_04, D04, between=lambda: run_04(district_file=True))
        held = T.board_opportunities(F.tn_chennai_board())
        twice = T.add_district_copy(T.add_district_copy(held, F.tn_district_copy()), F.tn_district_copy())
        self.assertEqual(T.opportunity_view(twice), again)


class TestB26_05(B26Case):
    """B26.05 A Tamil turnover change supersedes the English clause of the same section while both versions are kept."""

    def test_a_original(self):
        out = run_05()
        self.assertEqual(out["outcome"], "no-material-change")
        self.assertEqual(out["current"]["4.2"], {"version": "EN-4.2-v1", "lang": "en", "turnover": 20_000_000})
        self.assertEqual([h["version"] for h in out["history"]], ["EN-4.1-v1", "TA-4.1-v1", "EN-4.2-v1", "TA-4.2-v1"])
        self.assertEqual(out["superseded"], {})
        self.assertEqual(digest(out), D05)

    def test_b_changed(self):
        original = run_05()
        out = run_05("1.50")
        self.assertEqual(out["outcome"], "eligibility-amended")
        self.assertEqual(out["current"]["4.2"], {"version": "TA-4.2-v2", "lang": "ta", "turnover": 15_000_000})
        self.assertEqual(out["superseded"], {"EN-4.2-v1": "TA-4.2-v2", "TA-4.2-v1": "TA-4.2-v2"})
        self.assertEqual(out["history"][:4], original["history"])
        self.assertEqual(out["history"][4]["supersedes"], ["EN-4.2-v1", "TA-4.2-v1"])
        self.assertIn("ரூ. 1.50 கோடி", out["history"][4]["text"])
        self.assertEqual(out["current"]["4.1"], original["current"]["4.1"])
        class_two = dict(F.tn_corrigendum(), section="4.1",
                         text="இரண்டாம் வகுப்பு அல்லது அதற்கு மேல் பதிவு பெற்ற ஒப்பந்ததாரர்.")
        amended = T.apply_corrigendum(F.tn_clauses(), class_two)
        self.assertEqual(amended["outcome"], "eligibility-amended")
        self.assertEqual(amended["superseded"], {"EN-4.1-v1": "TA-4.1-v2", "TA-4.1-v1": "TA-4.1-v2"})
        self.assertEqual(amended["current"]["4.2"], original["current"]["4.2"])
        same = F.tn_corrigendum("2.00")
        five_years = dict(same, text=same["text"].replace("மூன்று", "ஐந்து"))
        self.assertEqual(T.apply_corrigendum(F.tn_clauses(), five_years)["superseded"],
                         {"EN-4.2-v1": "TA-4.2-v2", "TA-4.2-v1": "TA-4.2-v2"})
        clauses = [c for c in F.tn_clauses() if c["version"] != "TA-4.1-v1"]
        err = self.rejected(run_05, "1.50", clauses)
        self.assertEqual((err.reason, err.detail), ("unaligned-section", {"section": "4.1", "langs": ["en"]}))

    def test_a_replay(self):
        again = self.assert_replay("b26-05", run_05, D05, between=lambda: run_05("1.50"))
        self.assertEqual(again["outcome"], "no-material-change")


class TestGroupB26_1(B26Case):
    """B26-1 Department postings never count for its enterprises, nor the reverse."""

    def test_group_check(self):
        out = run_g1()
        self.assertEqual([(p["enterprise"], p["department"], p["enterprise_status"], p["department_status"],
                           p["department_is_buyer"]) for p in out["pairs"]],
                         [(POWER, ENERGY, "covered", "no-own-posting", False),
                          (F.TN_SEWER, F.TN_DEPT, "no-own-posting", "covered", False),
                          (F.TN_WATER, F.TN_DEPT, "covered", "covered", False)])
        self.assertEqual(out["refused_substitutions"],
                         [{"observation": "OBS-TN-2", "claimed": F.TN_SEWER, "reason": "entity-not-interchangeable"},
                          {"observation": "OBS-TN-2", "claimed": F.TN_WATER, "reason": "entity-not-interchangeable"}])
        self.assertEqual((out["buyer_count"], len(out["publishers"])), (3, 1))
        changed = run_g1(drop_board_posting=True)
        water = [p for p in changed["pairs"] if p["enterprise"] == F.TN_WATER][0]
        self.assertEqual((water["enterprise_status"], water["department_status"]), ("no-own-posting", "covered"))
        self.assertEqual(changed["coverage"]["entities"][F.TN_DEPT], out["coverage"]["entities"][F.TN_DEPT])
        self.assertEqual(sorted(diff(out, changed)), ["coverage", "pairs"])
        self.assertEqual(changed["refused_substitutions"], out["refused_substitutions"])
        again = self.assert_replay("b26-g1", run_g1, DG1, between=lambda: run_g1(drop_board_posting=True))
        self.assertEqual(again["buyer_count"], 3)
