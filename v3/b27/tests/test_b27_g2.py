"""B27 group 2 (Arunachal Pradesh): A, B and A-prime runs on channels, roads, schemes, boards and extensions."""
from v3.b27 import arunachal as R
from v3.b27 import checks as C
from v3.b27 import fixtures as F
from v3.b27.common import digest
from v3.b27.tests.base import B27Case

D06 = "b16ac69c9831caefa898addddc9954e57a8c8f5d1222562a7ac2a3300c63469a"
D07 = "86c215ea872b7b9d9bcd36ee81ac04bc023520d5608e60f7988ed5544bc0070d"
D08 = "1dadc82f01a903be904d669fcbf991723b069c161dc122cb60abf08ad7fc57cf"
D09 = "11035e7c533ee1a23e8e2f8db9a3cdb0b27d0bd97827c9062830b23739a3e115"
D10 = "09cce1d5ca2adb30452e688faae237028fc39c81cd09994e88001498b2dbd966"
DG2 = "05de1240f1a697f0e38a2ae0598da8644be480c4de400a0db2e2ab8c719a3024"


def run_06(index=True):
    return R.channel_checks(F.AR_ROUTES, F.AR_SAMPLED, F.ar_observations(index), F.WINDOW)


def run_07(segment=True):
    return [R.road_worksite(F.road_invitation(segment), F.ROUTE_MAP), R.road_worksite(F.ROAD_SIBLING, F.ROUTE_MAP)]


def run_08(operator="Synthetic Siang Hydro Power Company"):
    return [R.scheme_parties(F.RE_AWARD, F.re_supply(operator), F.AR_REGISTER),
            R.scheme_parties(F.RE_SIBLING_AWARD, F.RE_SIBLING_SUPPLY, F.AR_REGISTER)]


def run_09(later=False):
    return [R.board_timeline("AR-DB-NEW", F.new_board_entries(later), F.MONTHS),
            R.board_timeline("AR-DB-PARENT", F.OLD_BOARD_ENTRIES, F.MONTHS)]


def run_10(new_close="2026-11-20T15:00:00+05:30"):
    return R.reconcile_extension(F.AR_TENDER, F.ar_extension(new_close))


def run_g2():
    return C.group2()


class TestB27_06(B27Case):
    """B27.06 A department hit proves that department's route only; the state index needs a check of its own."""

    def test_a_original(self):
        out = run_06()
        self.assertEqual({r: v["status"] for r, v in out["routes"].items()},
                         {"AR-IDX": "verified", "AR-PWD": "verified", "AR-RWD": "verified", "AR-WRD": "not-sampled"})
        self.assertEqual((out["statewide_listing"], out["departments_verified"]), ("verified", ["AR-PWD", "AR-RWD"]))
        self.assertEqual(digest(out), D06)

    def test_b_changed(self):
        original = run_06()
        out = run_06(index=False)
        self.assertEqual(out["routes"]["AR-IDX"], {"kind": "state-index", "status": "unverified", "checked_on": None,
                                                   "evidence": None})
        self.assertEqual(out["statewide_listing"], "not-established")
        self.assertEqual(out["routes"]["AR-PWD"], original["routes"]["AR-PWD"])
        self.assertEqual(out["routes"]["AR-PWD"]["evidence"], "SYN/AR-PWD/EE-ITN/2026-27/14")
        self.assertEqual(out["departments_verified"], original["departments_verified"])
        stray = F.ar_observations(False) + [{"route": "AR-WRD", "checked_on": "2026-11-07", "found": "SYN/X/1"}]
        err = self.rejected(R.channel_checks, F.AR_ROUTES, F.AR_SAMPLED, stray, F.WINDOW)
        self.assertEqual((err.reason, err.detail), ("unsampled-route", {"route": "AR-WRD"}))

    def test_a_replay(self):
        again = self.assert_replay("b27-06", run_06, D06, between=lambda: run_06(index=False))
        self.assertEqual(again["statewide_listing"], "verified")


class TestB27_07(B27Case):
    """B27.07 Without chainage on a dated map, a cross-district road keeps only candidate districts."""

    def test_a_original(self):
        out, sibling = run_07()
        self.assertEqual((out["status"], out["district"], out["map"]),
                         ("assigned", "AR-D-NEW", "SYN-AR-ROUTEMAP-2026-10"))
        self.assertEqual((sibling["status"], sibling["district"]), ("assigned", "AR-D-PARENT"))
        self.assertEqual(digest(run_07()), D07)

    def test_b_changed(self):
        original = run_07()
        out, sibling = run_07(segment=False)
        self.assertEqual(out, {"invitation": "SYN/AR-PWD/HWY-DIV/2026-27/14", "road": "SYN-AR-RD-27",
                               "division": "AR-PWD-DIV-HWY", "candidates": ["AR-D-NEW", "AR-D-PARENT"],
                               "district": None, "status": "unresolved", "reason": "no-route-evidence"})
        self.assertEqual(sibling, original[1])
        straddle = dict(F.road_invitation(), segment={"from_km": 18, "to_km": 26})
        self.assertEqual(R.road_worksite(straddle, F.ROUTE_MAP)["reason"], "ambiguous-segment")
        early = dict(F.road_invitation(), published_on="2026-09-15")
        self.assertEqual(R.road_worksite(early, F.ROUTE_MAP)["reason"], "route-map-after-notice")

    def test_a_replay(self):
        again = self.assert_replay("b27-07", run_07, D07, between=lambda: run_07(segment=False))
        self.assertEqual(again[0]["district"], "AR-D-NEW")


class TestB27_08(B27Case):
    """B27.08 The scheme award names the buyer; the power operator is linked only as the energy supplier."""

    def test_a_original(self):
        out, sibling = run_08()
        self.assertEqual((out["contracting_body"], out["contracting_kind"], out["supplier"], out["supplier_kind"]),
                         ("AR-RWD", "rural-works", "AR-HYD-SIANG", "hydropower"))
        self.assertEqual(out["supply_link"], {"arrangement": "SYN-SUPPLY-RE-07", "station": "SYN-SHP-11"})
        self.assertEqual(sibling["contracting_body"], "AR-DOP")
        self.assertEqual(digest(run_08()), D08)

    def test_b_changed(self):
        original = run_08()
        out, sibling = run_08("Synthetic Kameng Hydro Power Company")
        self.assertEqual((out["contracting_body"], out["award"], out["supplier"]),
                         ("AR-RWD", "SYN/AR-RWD/RE/2026-27/07", "AR-HYD-KAMENG"))
        self.assertEqual(sibling, original[1])
        other = dict(F.re_supply(), scheme="SYN-AR-RE-2026-99")
        err = self.rejected(R.scheme_parties, F.RE_AWARD, other, F.AR_REGISTER)
        self.assertEqual(err.reason, "supply-scheme-mismatch")
        unsigned = dict(F.RE_AWARD, signatory=None)
        self.assertEqual(self.rejected(R.scheme_parties, unsigned, F.re_supply(), F.AR_REGISTER).reason, "no-signatory")

    def test_a_replay(self):
        again = self.assert_replay("b27-08", run_08, D08,
                                   between=lambda: run_08("Synthetic Kameng Hydro Power Company"))
        self.assertEqual(again[0]["supplier"], "AR-HYD-SIANG")


class TestB27_09(B27Case):
    """B27.09 Months before a new board's earliest verified entry stay unknown, not quiet."""

    def test_a_original(self):
        new, old = run_09()
        self.assertEqual(new["months"], {"2026-06": "unknown", "2026-07": "unknown", "2026-08": "notice",
                                         "2026-09": "notice", "2026-10": "no-notice-observed", "2026-11": "notice"})
        self.assertEqual((new["anchor"], new["covered_from"]), ("2026-08-14", "2026-08"))
        self.assertEqual(old["unknown"], [])
        self.assertEqual(digest(run_09()), D09)

    def test_b_changed(self):
        original = run_09()
        new, old = run_09(later=True)
        self.assertEqual((new["anchor"], new["covered_from"]), ("2026-09-02", "2026-09"))
        self.assertEqual(new["unknown"], ["2026-06", "2026-07", "2026-08"])
        self.assertEqual(new["months"]["2026-08"], "unknown")
        self.assertEqual({m: s for m, s in new["months"].items() if m >= "2026-09"},
                         {m: s for m, s in original[0]["months"].items() if m >= "2026-09"})
        self.assertEqual(old, original[1])
        self.assertEqual(F.new_board_entries()[0], {"id": "NB-0", "published_on": "2026-06-20", "verified": False})

    def test_a_replay(self):
        again = self.assert_replay("b27-09", run_09, D09, between=lambda: run_09(later=True))
        self.assertEqual(again[0]["covered_from"], "2026-08")


class TestB27_10(B27Case):
    """B27.10 Closing times compare as full IST instants, so a two-hour slip leaves the calendar date alone."""

    def test_a_original(self):
        out = run_10()
        self.assertEqual((out["kind"], out["delta_minutes"], out["submission_date"], out["date_changed"]),
                         ("unchanged", 0, "2026-11-20", False))
        self.assertEqual(digest(out), D10)

    def test_b_changed(self):
        original = run_10()
        out = run_10("2026-11-20T17:00:00+05:30")
        self.assertEqual((out["kind"], out["delta_minutes"], out["deadline"], out["submission_date"]),
                         ("time-only", 120, "2026-11-20T17:00:00+05:30", "2026-11-20"))
        self.assertEqual(out["previous"], original["previous"])
        utc = run_10("2026-11-20T11:30:00+00:00")
        self.assertEqual({k: utc[k] for k in ("kind", "deadline", "submission_date")},
                         {"kind": "time-only", "deadline": "2026-11-20T17:00:00+05:30",
                          "submission_date": "2026-11-20"})
        late = R.reconcile_extension(F.LATE_TENDER, dict(F.ar_extension("2026-11-20T19:30:00+00:00"),
                                                         tender=F.LATE_TENDER["id"]))
        self.assertEqual((late["kind"], late["delta_minutes"], late["submission_date"]),
                         ("date-changed", 120, "2026-11-21"))
        self.assertEqual(self.rejected(run_10, "2026-11-20T17:00:00").reason, "naive-timestamp")

    def test_a_replay(self):
        again = self.assert_replay("b27-10", run_10, D10, between=lambda: run_10("2026-11-20T17:00:00+05:30"))
        self.assertEqual(again["kind"], "unchanged")


class TestGroupB27_2(B27Case):
    """B27-2 A verified division channel still leaves a cross-district road's site district open."""

    def test_group_check(self):
        out = run_g2()
        self.assertEqual(out, {"division_channel": "verified", "worksite": "unresolved", "district": None,
                               "reason": "no-route-evidence", "candidates": ["AR-D-NEW", "AR-D-PARENT"],
                               "scheme_body": "AR-RWD", "new_board_unknown": ["2026-06", "2026-07"],
                               "submission_date": "2026-11-20"})
        located = C.group2(segment=True)
        self.assertEqual((located["worksite"], located["district"]), ("assigned", "AR-D-NEW"))
        self.assertEqual(located["division_channel"], out["division_channel"])
        self.assert_group_replay("B27-2", run_g2, DG2, between=lambda: C.group2(segment=True))
