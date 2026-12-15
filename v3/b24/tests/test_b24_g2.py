"""B24 group 2 (Odisha): A, B and A-prime runs on synthetic samples, schedules, buyers, board copies and annexures."""
from v3.b24 import fixtures as F
from v3.b24 import odisha as O
from v3.b24.common import diff, digest
from v3.b24.tests.base import B24Case

D06 = "3b59ddb35115cb376f3e70d72f00d8eba03d5998c15a6ef20ca6440b798711fa"
D07 = "e4b4aeccebf129f74a0891f5d3d276d8c94e48b3201e063077e026123001f5d1"
D08 = "a092d3938546f2b9684e6b891075bc3b5c9c4b2f3b765a4cb097283c435c20d9"
D09 = "1aefb321dfe2d4201d96eada20a11611ab64df5f228a58cd637653dbeef075cf"
D10 = "d91161125ddb2a0022e51a0b84fea49ea2ab17cd301fccb7fe1e7a4cec1061eb"
DG2 = "1b8286846809b52e65aced5f0e4f8544f2224fe31ba1f9bec8ce0863086a804e"
WRD15 = "SYN-WRD-OD/15/2026-27"


def run_06(replace=False):
    return O.compare_samples(O.freeze_samples(F.od_samples()), F.od_portal(replace), F.WINDOW)


def run_07(town="Cuttack", drop=False):
    return O.read_water_schedule(F.od_water(town, drop))


def run_08(countersigned=False):
    return [O.read_equipment_buyer(inv, F.OD_REGISTRY) for inv in F.od_equipment(countersigned)]


def run_09(short_title=False):
    return O.merge_board_copies(F.od_board_posts(short_title), F.OD_SIGNATORIES)


def run_10(refresh=False):
    record = O.apply_revision(O.open_record(F.OD_LISTING_1), O.transcribe_annexure(F.od_annexure()))
    return O.observe_listing(record, F.OD_LISTING_2) if refresh else record


def run_g2(annexure=None):
    return O.group_check([F.OD_LISTING_1, F.OD_LISTING_2], annexure or F.od_annexure(), F.od_samples(),
                         F.od_portal(), F.WINDOW)


class TestB24_06(B24Case):
    """B24.06 A department sample exposes a missing notice while the statewide listing still shows activity."""

    def test_a_original(self):
        out = run_06()
        self.assertEqual(out["statewide"], {"records": 4, "latest": "2026-11-12"})
        self.assertEqual(out["departments"]["SYN-OD-WRD"]["found"], [F.WRD14, WRD15])
        self.assertEqual(out["departments"]["SYN-OD-WRD"]["missing"], [])
        self.assertEqual(out["missing_total"], 0)
        self.assertEqual(digest(out), D06)

    def test_b_changed(self):
        original = run_06()
        out = run_06(replace=True)
        self.assertEqual(out["statewide"], {"records": 4, "latest": "2026-11-28"})
        self.assertEqual(out["departments"]["SYN-OD-WRD"]["missing"], [F.WRD14])
        self.assertEqual(out["departments"]["SYN-OD-WRD"]["found"], [WRD15])
        self.assertEqual(out["missing_total"], 1)
        self.assertEqual(out["departments"]["SYN-OD-HUDD"], original["departments"]["SYN-OD-HUDD"])
        frozen = O.freeze_samples(F.od_samples())
        frozen["SYN-OD-WRD"]["refs"] = ["SYN-HUDD-OD/31/2026-27", WRD15]
        err = self.rejected(O.compare_samples, frozen, F.od_portal(True), F.WINDOW)
        self.assertEqual((err.reason, err.detail), ("sample-changed-after-freeze", {"dept": "SYN-OD-WRD"}))

    def test_a_replay(self):
        again = self.assert_replay("b24-06", run_06, D06, between=lambda: run_06(replace=True))
        self.assertEqual(again["missing_total"], 0)


class TestB24_07(B24Case):
    """B24.07 A water works schedule keeps locality and quantities independent of the engineer's address."""

    def test_a_original(self):
        out = run_07()
        self.assertEqual([(r["locality"], r["quantity"], r["unit"]) for r in out["rows"]],
                         [("Banki (Cuttack)", "4850", "Rmt"), ("Baramba (Cuttack)", "1", "No")])
        self.assertEqual(out["contact"], {"office": "SYN Executive Engineer, RWSS Division", "town": "Cuttack"})
        self.assertEqual(digest(out), D07)

    def test_b_changed(self):
        original = run_07()
        out = run_07(town="Sambalpur")
        self.assertEqual(out["contact"]["town"], "Sambalpur")
        self.assertEqual(out["contact"]["office"], original["contact"]["office"])
        self.assertEqual(out["rows"], original["rows"])
        self.assertEqual(out["rows_digest"], original["rows_digest"])
        self.assertEqual(out["localities"], ["Banki (Cuttack)", "Baramba (Cuttack)"])
        err = self.rejected(run_07, "Sambalpur", True)
        self.assertEqual((err.reason, err.detail), ("row-locality-missing", {"ref": "SYN-RWSS-CTC/09/2026-27", "row": 2}))

    def test_a_replay(self):
        again = self.assert_replay("b24-07", run_07, D07, between=lambda: run_07(town="Sambalpur"))
        self.assertEqual(again["contact"]["town"], "Cuttack")


class TestB24_08(B24Case):
    """B24.08 A mining corporation buying equipment keeps its identity apart from the supervising department."""

    def test_a_original(self):
        mining, industrial = run_08()
        self.assertEqual((mining["buyer"], mining["buyer_kind"]), ("SYN-OD-MINCORP", "state-mining-corporation"))
        self.assertEqual(mining["parent_link"], {"org": "SYN-OD-STEEL-MINES-DEPT", "relation": "supervised-by"})
        self.assertEqual(mining["endorsements"], [])
        self.assertEqual(industrial["buyer"], "SYN-OD-INDCORP")
        self.assertEqual(digest([mining, industrial]), D08)

    def test_b_changed(self):
        original = run_08()
        mining, industrial = run_08(countersigned=True)
        self.assertEqual(mining["buyer"], "SYN-OD-MINCORP")
        self.assertEqual(mining["parent_link"], original[0]["parent_link"])
        self.assertEqual(mining["endorsements"], ["SYN-OD-STEEL-MINES-DEPT"])
        self.assertEqual(industrial, original[1])
        bare = F.od_equipment(True)[0]
        bare["signatures"] = bare["signatures"][1:]
        err = self.rejected(O.read_equipment_buyer, bare, F.OD_REGISTRY)
        self.assertEqual((err.reason, err.detail),
                         ("issuer-signature-unresolved", {"ref": "SYN-OMC/PUR/EQ/22/2026-27", "issuers": 0}))

    def test_a_replay(self):
        again = self.assert_replay("b24-08", run_08, D08, between=lambda: run_08(countersigned=True))
        self.assertEqual(again[0]["buyer"], "SYN-OD-MINCORP")


class TestB24_09(B24Case):
    """B24.09 A municipal notice copied to a district board keeps both sources under one local buyer."""

    def test_a_original(self):
        out = run_09()
        self.assertEqual([(i["ref"], i["issue_year"], i["buyer"], len(i["sources"])) for i in out],
                         [("SYN-CMC/ENGG/112", 2025, "SYN-OD-CUTTACK-MC", 1),
                          ("SYN-CMC/ENGG/112", 2026, "SYN-OD-CUTTACK-MC", 2),
                          ("SYN-DC-CTC/GEN/41", 2026, "SYN-OD-CUTTACK-DISTRICT", 1)])
        self.assertEqual(out[1]["sources"], [{"board": "district", "url": "https://cuttack-od.invalid/tenders/8812"},
                                             {"board": "municipal", "url": "https://cmc-od.invalid/notices/2026/112"}])
        self.assertEqual(digest(out), D09)

    def test_b_changed(self):
        original = run_09()
        out = run_09(short_title=True)
        self.assertEqual(len(out), 3)
        self.assertEqual(out[1]["key"], original[1]["key"])
        self.assertEqual(out[1]["buyer"], "SYN-OD-CUTTACK-MC")
        self.assertEqual(out[1]["sources"], original[1]["sources"])
        self.assertEqual(out[1]["titles"], ["SYN CMC", "SYN Cuttack Municipal Corporation"])
        self.assertEqual(out[0], original[0])
        self.assertEqual(out[2], original[2])

    def test_a_replay(self):
        again = self.assert_replay("b24-09", run_09, D09, between=lambda: run_09(short_title=True))
        self.assertEqual(len(again[1]["sources"]), 2)


class TestB24_10(B24Case):
    """B24.10 An Odia annexure's effective date supersedes an older listing and the original date is kept."""

    def test_a_original(self):
        out = run_10()
        self.assertEqual(out["current"], {"effective_date": "2026-12-15", "closing_date": "2026-12-20"})
        self.assertEqual(out["original"], {"effective_date": "2026-12-01", "closing_date": "2026-12-20"})
        self.assertEqual(out["revisions"], [{"seq": 1, "field": "effective_date", "from": "2026-12-01",
                                             "to": "2026-12-15", "links_to": "listing:OD-L1",
                                             "source": "SYN-OD-ANNEX-A1", "page": 2, "source_glyphs": "୧୫.୧୨.୨୦୨୬",
                                             "takes_effect": "2026-11-20"}])
        self.assertEqual(O.apply_revision(out, O.transcribe_annexure(F.od_annexure())), out)
        self.assertEqual(digest(out), D10)

    def test_b_changed(self):
        original = run_10()
        out = run_10(refresh=True)
        self.assertEqual(out["current"]["effective_date"], "2026-12-15")
        self.assertEqual(out["original"], original["original"])
        self.assertEqual(out["revisions"], original["revisions"])
        self.assertEqual(out["stale_listings"], [{"listing": "OD-L2", "field": "effective_date", "shows": "2026-12-01",
                                                  "kept": "2026-12-15", "revision": 1,
                                                  "reason": "observed-after-revision"}])
        self.assertEqual(out["current"]["closing_date"], original["current"]["closing_date"])
        self.assertEqual(out["observations"], ["OD-L1", "OD-L2"])
        self.assertEqual(O.observe_listing(out, F.OD_LISTING_2), out)
        older = dict(F.OD_LISTING_2, id="OD-L0", observed_on="2026-11-15")
        late = O.observe_listing(original, older)
        self.assertEqual(late["current"]["effective_date"], "2026-12-15")
        self.assertEqual(late["revisions"], original["revisions"])
        self.assertEqual(late["stale_listings"], [{"listing": "OD-L0", "field": "effective_date", "shows": "2026-12-01",
                                                   "kept": "2026-12-15", "revision": 1,
                                                   "reason": "observed-before-revision"}])
        err = self.rejected(O.transcribe_annexure, F.od_annexure(page=None))
        self.assertEqual((err.reason, err.detail), ("page-evidence-missing", {"annexure": "SYN-OD-ANNEX-A1"}))

    def test_a_replay(self):
        again = self.assert_replay("b24-10", run_10, D10, between=lambda: run_10(refresh=True))
        self.assertEqual(again["current"]["effective_date"], "2026-12-15")


class TestGroupB24_2(B24Case):
    """B24-2 Odia annexure dates carry into the record and no earlier listing restores the old date."""

    def test_group_check(self):
        out = run_g2()
        self.assertEqual((out["effective_date"], out["original_effective_date"]), ("2026-12-15", "2026-12-01"))
        self.assertEqual(out["revisions"], [(1, "2026-12-01", "2026-12-15", "SYN-OD-ANNEX-A1")])
        self.assertEqual(out["stale_listings"], ["OD-L2"])
        self.assertEqual(out["annexure_glyphs"], "୧୫.୧୨.୨୦୨୬")
        self.assertEqual((out["missing_total"], out["statewide_records"]), (0, 4))
        ascii_annexure = dict(F.od_annexure(), clause_date="15.12.2026", issued_on="20.11.2026")
        latin = run_g2(ascii_annexure)
        self.assertEqual(sorted(diff(out, latin)), ["annexure_glyphs"])
        again = self.assert_replay("b24-g2", run_g2, DG2, between=lambda: run_g2(ascii_annexure))
        self.assertEqual(again["effective_date"], "2026-12-15")
