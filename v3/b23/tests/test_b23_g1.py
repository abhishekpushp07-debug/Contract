"""B23 group 1 (Rajasthan): A, B and A-prime runs on synthetic SPPP, eProcurement, schedules and boards."""
from v3.b23 import checks as C
from v3.b23 import fixtures as F
from v3.b23 import rajasthan as R
from v3.b23.common import digest
from v3.b23.tests.base import B23Case

D01 = "aeff470503db0146823406da3507e744529e3f2f192696f3ac3bbecf86299022"
D02 = "4d33ad934353ce381fd9dc1b585639f8edfdca7fe8e19f079a66040655e4c97e"
D03 = "015063b726df42ec08812d64559f07071d67c3d662d63afc82909d71a271f272"
D04 = "1f624756b9d8d276392009b5234dbf6d8312ea5ddd772549b71db4dfb98bbe45"
D05 = "bb06c799489cea9e6c1d2343edc7e257b6ed753b8b18381c49802ebc5fbb9efc"
DG1 = "9a256a47509dafcc4b6456382a1b5df623de6848bf61e691789be592c812f113"


def run_01(drop=()):
    return R.sppp_coverage(F.SPPP_ROWS, F.eproc_rows(drop), F.EPROC_DETAILS)


def run_02(third=False):
    return R.district_table(F.WATER_INVITATION, F.water_schedule(third), F.DISTRICTS_RJ)


def run_03(scheme_title=False):
    return [R.agency_buyer(F.mining_tender(scheme_title), F.REGISTRY), R.agency_buyer(F.HOUSING_TENDER, F.REGISTRY)]


def run_04(omit=()):
    return R.city_comparison(F.city_sample(), F.district_index(omit))


def run_05(delay=0):
    return R.extension_history(F.EXT_BASE, F.EXT_REVISIONS, F.ext_observations(delay))


def run_g1():
    return C.group1()


class TestB23_01(B23Case):
    """B23.01 Dropping the eProc match leaves the SPPP row listed, with online bidding not confirmed."""

    def test_a_original(self):
        out = run_01()
        self.assertEqual([r["eproc"] for r in out["rows"]],
                         ["SYN-RJEP-2026-0412", "SYN-RJEP-2026-0419", "SYN-RJEP-2026-0420"])
        self.assertEqual([r["online_submission"] for r in out["rows"]], ["confirmed", "unconfirmed", "confirmed"])
        self.assertEqual(out["rows"][1]["reason"], "no-detail-evidence")
        self.assertEqual(out["coverage"], {"sppp": 3, "matched": 3, "missing": []})
        self.assertEqual(digest(out), D01)

    def test_b_changed(self):
        original = run_01()
        out = run_01(drop=("SYN-RJEP-2026-0412",))
        row = out["rows"][0]
        self.assertEqual((row["row"], row["visible"], row["eproc"], row["online_submission"], row["reason"]),
                         ("SYN-SPPP#1@2026-11-03", True, None, "unconfirmed", "no-eproc-match"))
        self.assertEqual(out["coverage"], {"sppp": 3, "matched": 2, "missing": ["SYN-SPPP#1@2026-11-03"]})
        self.assertEqual(out["rows"][1:], original["rows"][1:])
        undated = [dict(F.SPPP_ROWS[0], published_on="")] + F.SPPP_ROWS[1:]
        err = self.rejected(R.sppp_coverage, undated, F.eproc_rows(), F.EPROC_DETAILS)
        self.assertEqual((err.reason, err.detail), ("undated-sppp-row", {"row": "SYN-SPPP#1"}))

    def test_a_replay(self):
        again = self.assert_replay("b23-01", run_01, D01,
                                   between=lambda: run_01(drop=("SYN-RJEP-2026-0412",)))
        self.assertEqual(again["coverage"]["matched"], 3)


class TestB23_02(B23Case):
    """B23.02 Adding a district to a schedule line adds one table row; the invitation count stays at one."""

    def test_a_original(self):
        out = run_02()
        self.assertEqual(out["invitations"], ["PHED/JDR/2026-27/14"])
        self.assertEqual(out["by_line"], {"1": ["RJ-D-BMR", "RJ-D-JDR"], "2": ["RJ-D-JSM"]})
        self.assertEqual(len(out["table"]), 3)
        self.assertEqual(digest(out), D02)

    def test_b_changed(self):
        original = run_02()
        out = run_02(third=True)
        self.assertEqual(out["invitations"], ["PHED/JDR/2026-27/14"])
        self.assertEqual(out["by_line"]["1"], ["RJ-D-BMR", "RJ-D-JDR", "RJ-D-PAL"])
        self.assertEqual(out["by_line"]["2"], original["by_line"]["2"])
        self.assertEqual([r for r in out["table"] if r["line"] == 2], [r for r in original["table"] if r["line"] == 2])
        self.assertEqual(len(out["table"]), 4)
        schedule = F.water_schedule()
        schedule[0]["districts"].append("Nowhere")
        err = self.rejected(R.district_table, F.WATER_INVITATION, schedule, F.DISTRICTS_RJ)
        self.assertEqual((err.reason, err.detail["name"]), ("unknown-district", "Nowhere"))

    def test_a_replay(self):
        again = self.assert_replay("b23-02", run_02, D02,
                                   between=lambda: run_02(third=True))
        self.assertEqual(len(again["table"]), 3)


class TestB23_03(B23Case):
    """B23.03 The mines corporation keeps the buyer slot when its works are staff quarters with a scheme title."""

    def test_a_original(self):
        mining, housing = run_03()
        self.assertEqual((mining["buyer"], mining["buyer_kind"], mining["subject"], mining["title_mentions"]),
                         ("RJ-MINES", "mineral", "staff-housing", []))
        self.assertEqual((housing["buyer"], housing["subject"]), ("RJ-RHB", "housing"))
        self.assertEqual(digest(run_03()), D03)

    def test_b_changed(self):
        original = run_03()
        mining, housing = run_03(scheme_title=True)
        self.assertEqual((mining["buyer"], mining["buyer_kind"], mining["subject"]),
                         ("RJ-MINES", "mineral", "staff-housing"))
        self.assertEqual(mining["title_mentions"], ["RJ-HOUSING-DEPT"])
        self.assertEqual(housing, original[1])
        err = self.rejected(R.agency_buyer, dict(F.mining_tender(), contracting_party=""), F.REGISTRY)
        self.assertEqual(err.reason, "no-binding-clause")

    def test_a_replay(self):
        again = self.assert_replay("b23-03", run_03, D03,
                                   between=lambda: run_03(scheme_title=True))
        self.assertEqual(again[0]["buyer"], "RJ-MINES")


class TestB23_04(B23Case):
    """B23.04 A board reference the district list lacks is reported as absent by the frozen city check."""

    def test_a_original(self):
        out = run_04()
        self.assertEqual(out["matched"], ["JDA/2026-27/31", "JDA/2026-27/32", "JDA/2026-27/35"])
        self.assertEqual(out["missing_from_district"], [])
        self.assertEqual(digest(out), D04)

    def test_b_changed(self):
        original = run_04()
        out = run_04(omit=("JDA/2026-27/35",))
        self.assertEqual(out["missing_from_district"], ["JDA/2026-27/35"])
        self.assertEqual(out["matched"], ["JDA/2026-27/31", "JDA/2026-27/32"])
        self.assertEqual(out["rows"][2], {"ref": "JDA/2026-27/35", "status": "missing-from-district"})
        self.assertEqual(out["rows"][:2], original["rows"][:2])
        late = dict(F.city_sample(), frozen_at="2026-11-07T09:00:00+05:30")
        err = self.rejected(R.city_comparison, late, F.district_index())
        self.assertEqual(err.reason, "sample-not-frozen-first")

    def test_a_replay(self):
        again = self.assert_replay("b23-04", run_04, D04,
                                   between=lambda: run_04(omit=("JDA/2026-27/35",)))
        self.assertEqual(again["missing_from_district"], [])


class TestB23_05(B23Case):
    """B23.05 A later cutoff is appended after the first one, with separate first sightings per register."""

    def test_a_original(self):
        out = run_05()
        self.assertEqual((out["original_cutoff"], out["current_cutoff"]),
                         ("2026-11-20T15:00:00+05:30", "2026-11-27T15:00:00+05:30"))
        self.assertEqual(out["history"][0]["prior"], "2026-11-20T15:00:00+05:30")
        self.assertEqual(out["first_seen"], {"SYN-EXT-1": {"SPPP": "2026-11-18T12:00:00+05:30",
                                                           "eProc": "2026-11-18T13:00:00+05:30"}})
        self.assertEqual(out["lag_hours_eproc_after_sppp"], {"SYN-EXT-1": 1})
        self.assertEqual(digest(out), D05)

    def test_b_changed(self):
        original = run_05()
        out = run_05(delay=2)
        self.assertEqual(out["first_seen"]["SYN-EXT-1"]["eProc"], "2026-11-20T13:00:00+05:30")
        self.assertEqual(out["lag_hours_eproc_after_sppp"], {"SYN-EXT-1": 49})
        self.assertEqual(out["first_seen"]["SYN-EXT-1"]["SPPP"], original["first_seen"]["SYN-EXT-1"]["SPPP"])
        self.assertEqual((out["history"], out["original_cutoff"]), (original["history"], original["original_cutoff"]))
        wrong = [dict(F.EXT_REVISIONS[0], prior="2026-11-21T15:00:00+05:30")]
        err = self.rejected(R.extension_history, F.EXT_BASE, wrong, F.ext_observations())
        self.assertEqual((err.reason, err.detail["expected"]), ("prior-cutoff-mismatch", "2026-11-20T15:00:00+05:30"))

    def test_a_replay(self):
        again = self.assert_replay("b23-05", run_05, D05,
                                   between=lambda: run_05(delay=2))
        self.assertEqual(again["lag_hours_eproc_after_sppp"], {"SYN-EXT-1": 1})


class TestGroupB23_1(B23Case):
    """B23-1 A water project spanning three districts stays one invitation, one buyer and one history."""

    def test_group_check(self):
        out = run_g1()
        self.assertEqual(out["invitations"], ["PHED/JDR/2026-27/14"])
        self.assertEqual(out["districts"], ["RJ-D-BMR", "RJ-D-JDR", "RJ-D-PAL"])
        self.assertEqual(set(out["presence"].values()), {"in-district"})
        self.assertEqual((out["buyer"], out["online"], out["extensions"]), ("RJ-PHED", "confirmed", 1))
        two = C.group1(schedule=F.water_schedule())
        self.assertEqual((two["invitations"], two["districts"]), (out["invitations"], ["RJ-D-BMR", "RJ-D-JDR"]))
        self.assert_group_replay("B23-1", run_g1, DG1)
