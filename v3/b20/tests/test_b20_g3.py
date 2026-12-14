"""B20 group 3 (Madhya Pradesh): A, B and A-prime runs on synthetic queries, packages, rural notices and schedules."""
from v3.b20 import fixtures as F
from v3.b20 import madhya as M
from v3.b20.common import digest, review_record
from v3.b20.tests.base import B20Case

D11 = "fb1fbcfdec654540d68f6dfb8a42b5724a1e9210f5f08eac79fdbe14e415dab3"
D12 = "ab81d4b22fd5e50316b2ac8ab35027f8a8d05e3488a554fb4af9bd35bc301857"
D13 = "1a146505382ffcd113c6bb158abeb4bb02f68f327805f89e1f5cfc06132731a7"
D14 = "bdff08a17d0c4e76cabeea6ac9e1c03cd0859e2e93fb7f33ac2b7de6d9e967a6"
D15 = "b1471c8cb165d4078296212c5086e51d10e82fa863af6e79ad7c908236a64de9"
DG3 = "1e91d7f4b4b486fed94c10fad96c7aae61be71791e848d9965b74eaa34986a57"
SEHORE = "MP|MP-SEHORE|MP-PWD|05/2026-27"
RAISEN = "MP|MP-RAISEN|MP-PWD|05/2026-27"


def run_11(drop=None):
    return M.mp_inventory(F.MP_SAMPLE, F.mp_queries(drop), F.mp_directory(drop), F.MP_WINDOW)


def run_12(title_end=True):
    return M.road_limits(F.mp_packages(title_end))


def run_13(committee_first=False):
    return M.rural_bodies(F.mp_rural(committee_first), F.MP_BODIES)


def run_14(serial="09/2026-27"):
    return M.mp_records(F.mp_notices(serial))


def run_15(opening="19-12-2026 11:00"):
    return M.apply_schedule(F.MP_SCHEDULE, F.mp_amendment(opening))


def run_g3(amend_sehore=True):
    amendments = {SEHORE: {"id": "MP-AMD-SEH", "cells": {"Technical bid opening": "19-12-2026 12:00"}}}
    return M.district_scope(F.mp_notices("05/2026-27"), {SEHORE: F.MP_SCHEDULE, RAISEN: F.MP_SCHEDULE},
                            amendments if amend_sehore else {})


class TestB20_11(B20Case):
    """B20.11 Each sampled MP department has a dated window outcome independent of the historic directory."""

    def test_a_original(self):
        out = run_11()
        self.assertEqual(out["dated"], F.MP_SAMPLE)
        self.assertEqual(out["departments"]["MP-RES"], {"outcome": "access-failure", "at": "2026-12-08T10:30",
                                                        "rows": None, "error": "HTTP 503",
                                                        "in_historic_directory": False})
        self.assertEqual(out["departments"]["MP-PWD"]["rows"], 31)
        self.assertEqual(digest(out), D11)

    def test_b_changed(self):
        original = run_11()
        out = run_11("MP-WRD")
        self.assertEqual(out["departments"]["MP-WRD"], {"outcome": "no-window-query", "at": None, "rows": None,
                                                        "error": None, "in_historic_directory": True})
        self.assertEqual(out["undated"], ["MP-WRD"])
        for dept in F.MP_SAMPLE:
            if dept != "MP-WRD":
                self.assertEqual(out["departments"][dept], original["departments"][dept])

    def test_a_replay(self):
        again = self.assert_replay("b20-11", run_11, D11, between=lambda: run_11("MP-WRD"))
        self.assertEqual(again["undated"], [])


class TestB20_12(B20Case):
    """B20.12 A road package keeps both chainage limits from its schedule even when the title names one."""

    def test_a_original(self):
        out = run_12()
        self.assertEqual(out["MP-RD-PKG-07"]["start"], {"source": "Ch. 12+400", "metres": 12400})
        self.assertEqual(out["MP-RD-PKG-07"]["end"], {"source": "Ch. 18+050", "metres": 18050})
        self.assertEqual((out["MP-RD-PKG-07"]["length_m"], out["MP-RD-PKG-07"]["title_partial"]), (5650, False))
        self.assertEqual(digest(out), D12)

    def test_b_changed(self):
        original = run_12()
        out = run_12(title_end=False)
        self.assertEqual(out["MP-RD-PKG-07"]["end"], {"source": "Ch. 18+050", "metres": 18050})
        self.assertEqual((out["MP-RD-PKG-07"]["title_limits"], out["MP-RD-PKG-07"]["title_partial"]),
                         (["Ch. 12+400"], True))
        self.assertEqual(out["MP-RD-PKG-08"], original["MP-RD-PKG-08"])
        bad = [dict(F.mp_packages()[0], schedule_chainage="Ch. 12+400")]
        self.assertEqual(self.rejected(M.road_limits, bad).reason, "missing-end-chainage")

    def test_a_replay(self):
        again = self.assert_replay("b20-12", run_12, D12, between=lambda: run_12(title_end=False))
        self.assertEqual(again["MP-RD-PKG-08"]["length_m"], 7250)


class TestB20_13(B20Case):
    """B20.13 A rural water scheme follows the signing body; the village committee is the beneficiary."""

    def test_a_original(self):
        out = run_13()
        self.assertEqual(out["MPW-01"]["contracting_body"], "PHED Division Sehore")
        self.assertEqual(out["MPW-01"]["beneficiary"], "Gram Jal evam Swachhata Samiti, Khajuri")
        self.assertEqual(out["MPW-02"]["contracting_body"], "RES Division Vidisha")
        self.assertEqual(digest(out), D13)

    def test_b_changed(self):
        original = run_13()
        out = run_13(committee_first=True)
        self.assertEqual(out["MPW-01"]["heading_first"], "Gram Jal evam Swachhata Samiti Khajuri")
        self.assertEqual((out["MPW-01"]["contracting_body"], out["MPW-01"]["beneficiary"]),
                         ("PHED Division Sehore", "Gram Jal evam Swachhata Samiti, Khajuri"))
        self.assertEqual(out["MPW-02"], original["MPW-02"])

    def test_a_replay(self):
        again = self.assert_replay("b20-13", run_13, D13, between=lambda: run_13(committee_first=True))
        self.assertEqual(again["MPW-01"]["contracting_body"], "PHED Division Sehore")


class TestB20_14(B20Case):
    """B20.14 Two MP districts using the same department and serial keep separate tenders."""

    def test_a_original(self):
        out = run_14()
        self.assertEqual(out["count"], 2)
        self.assertEqual(out["records"][SEHORE]["hosts"], ["district-site", "mp-state"])
        self.assertIn("MP|MP-RAISEN|MP-PWD|09/2026-27", out["records"])
        self.assertEqual(digest(out), D14)

    def test_b_changed(self):
        original = run_14()
        out = run_14("05/2026-27")
        self.assertEqual(out["count"], 2)
        self.assertEqual(sorted(out["records"]), [RAISEN, SEHORE])
        self.assertEqual(out["records"][SEHORE], original["records"][SEHORE])
        self.assertEqual(out["records"][RAISEN]["title"], "Boundary wall of rest house (synthetic)")

    def test_a_replay(self):
        again = self.assert_replay("b20-14", run_14, D14, between=lambda: run_14("05/2026-27"))
        self.assertEqual(again["count"], 2)


class TestB20_15(B20Case):
    """B20.15 A revised MP opening time leaves the submission deadline unchanged."""

    def test_a_original(self):
        out = run_15()
        self.assertEqual(out["schedule"], {"Bid submission end": "2026-12-18T17:30",
                                           "Document download end": "2026-12-18T17:00",
                                           "Technical bid opening": "2026-12-19T11:00"})
        self.assertEqual((out["changed"], out["history"]), ([], []))
        self.assertEqual(digest(out), D15)

    def test_b_changed(self):
        original = run_15()
        out = run_15("19-12-2026 12:00")
        self.assertEqual(out["schedule"]["Technical bid opening"], "2026-12-19T12:00")
        self.assertEqual(out["schedule"]["Bid submission end"], original["schedule"]["Bid submission end"])
        self.assertEqual(out["schedule"]["Document download end"], "2026-12-18T17:00")
        self.assertEqual(out["changed"], ["Technical bid opening"])
        self.assertEqual(out["history"], [{"milestone": "Technical bid opening", "old": "2026-12-19T11:00",
                                           "new": "2026-12-19T12:00", "amendment": "MP-AMD-1"}])
        self.assertEqual(self.rejected(M.apply_schedule, F.MP_SCHEDULE,
                                       {"id": "X", "cells": {"Pre-bid meeting": "10-12-2026 11:00"}}).reason,
                         "unknown-milestone")

    def test_a_replay(self):
        again = self.assert_replay("b20-15", run_15, D15, between=lambda: run_15("19-12-2026 12:00"))
        self.assertEqual(again["changed"], [])


class TestGroupB20_3(B20Case):
    """B20-3 A common department name cannot merge two district tenders or share their amendments."""

    def test_group_check(self):
        out = run_g3()
        self.assertEqual((out["count"], out["departments"]), (2, ["Public Works Department (B&R)"]))
        self.assertEqual(out["schedules"][SEHORE]["schedule"]["Technical bid opening"], "2026-12-19T12:00")
        self.assertEqual(out["schedules"][RAISEN]["schedule"]["Technical bid opening"], "2026-12-19T11:00")
        self.assertEqual(out["schedules"][RAISEN]["changed"], [])
        stray = {"MP|MP-VIDISHA|MP-PWD|05/2026-27": {"id": "Y", "cells": {}}}
        err = self.rejected(M.district_scope, F.mp_notices("05/2026-27"),
                            {SEHORE: F.MP_SCHEDULE, RAISEN: F.MP_SCHEDULE}, stray)
        self.assertEqual(err.reason, "amendment-without-record")
        record = review_record("B20-3", out, run_g3())
        self.assertEqual((record["diff"], record["review"]), ([], "pending-private-review"))
        ledger = self.ledger()
        self.assertEqual(ledger.put("b20-g3", record), "written")
        self.assertEqual(ledger.put("b20-g3", review_record("B20-3", out, run_g3())), "duplicate")
        self.assertEqual(review_record("B20-3", out, run_g3(False))["diff"],
                         [f"/schedules/{SEHORE}/carried", f"/schedules/{SEHORE}/changed",
                          f"/schedules/{SEHORE}/history", f"/schedules/{SEHORE}/schedule/Technical bid opening"])
        self.assertEqual(digest(out), DG3)
