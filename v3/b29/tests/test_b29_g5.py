"""B29 group 5 (close discovery gaps): A, B and A-prime runs on weekly diffs, recovery, regional copies, revalidation."""
from copy import deepcopy

from v3.b29 import fixtures as F
from v3.b29 import gaps as M
from v3.b29.common import diff, digest
from v3.b29.tests.base import B29Case

D21 = "52869146358a30690a2a84bf9b55deb13b0f72b53025ea99fd8364c95856d2f5"
D22 = "91af73f35781cc040e81dd13f3609cfb23d78f53607d3ffc50bf17027803a2f4"
D23 = "a7885e80b16c30c29718575e5941af298d1f67c8b07d3a148ee8642d071ac13b"
D24 = "079e3eb07bfb1bada91e5cd5b10ce1e7f69276661d8f86795c7d8ef86973e429"
D25 = "849a323715b5ed14ee46b2221030780bace19e9009313af572fc2f001b0e8363"
DG5 = "ffaed35f3433b5c16a85d9a26dbe823be55d9c254406956e514b62935beaa818"
ROLE = "SYN reviewer role"


def run_21(moved=False):
    return M.weekly_diff(F.week_snapshot("2026-W46"), F.week_snapshot("2026-W47", moved))


def run_22(after_deadline=False):
    return M.recovery_edition(F.frozen_audit(), F.recovered_rows(after_deadline), "SYN-REC-2026-11")


def run_23(wide=False):
    return M.regional_recovery(F.SHARED_PUBLISHER, F.shared_outage(wide), F.regional_copies(), F.regional_terms(),
                               F.REGIONAL_AT)


def run_24(known_only=False):
    return M.revalidate(F.defects(), F.fresh_windows(), F.fresh_samples(known_only))


def run_25(cleared=None):
    return M.reconcile_registers(F.jurisdiction_edition(), F.registers(cleared), F.CENTRAL, F.RECONCILE_AS_OF,
                                 F.NEXT_CHECK, ROLE)


def run_g5(**kw):
    return M.group_check(F.group5(**kw), F.SHARED_PUBLISHER, F.REGIONAL_AT, F.RECONCILE_AS_OF, F.NEXT_CHECK)


class TestB29_21(B29Case):
    """B29.21 A moved publication URL opens a route investigation and never creates a second buyer."""

    def test_a_original(self):
        out = run_21()
        self.assertEqual((out["buyers"], out["first_seen"]), (5, ["OF-5"]))
        self.assertEqual(out["retired"], [{"office": "OF-2", "on": "2026-11-18"}])
        self.assertEqual(out["delegation_changes"], [{"office": "OF-3", "from": None, "to": "OF-1"}])
        self.assertEqual((out["route_investigations"], out["missing_unexplained"]), ([], []))
        self.assertEqual(digest(out), D21)

    def test_b_changed(self):
        original = run_21()
        out = run_21(moved=True)
        self.assertEqual(out["route_investigations"], [{"office": "OF-4", "from": "https://agri-board.invalid/tenders",
                                                        "to": "https://agri-board-new.invalid/e-tenders",
                                                        "investigation": "open"}])
        self.assertEqual((out["buyers"], out["first_seen"]), (5, ["OF-5"]))
        self.assertEqual(list(diff(original, out)), ["route_investigations"])

    def test_a_replay(self):
        again = self.assert_replay("b29-21", run_21, D21, between=lambda: run_21(moved=True))
        self.assertEqual(again["buyers"], 5)


class TestB29_22(B29Case):
    """B29.22 Recovered notices form a separate dated edition, keep their late status and leave the audit untouched."""

    def test_a_original(self):
        out = run_22()
        self.assertEqual(out["rows"], [{"bid": "B5", "first_seen": "2026-11-20T09:00", "deadline": "2026-11-28T17:00",
                                        "route": "SYN district board", "status": "late",
                                        "deadline_status": "before-deadline"}])
        self.assertEqual((out["incremental"], out["timely_gain"], out["already_in_audit"]), (1, 1, ["B2"]))
        self.assertEqual(out["base_digest"], digest(F.FROZEN_AUDIT))
        self.assertEqual(digest(out), D22)

    def test_b_changed(self):
        original = run_22()
        audit = F.frozen_audit()
        out = M.recovery_edition(audit, F.recovered_rows(True), "SYN-REC-2026-11")
        self.assertEqual(audit, F.FROZEN_AUDIT)
        self.assertEqual(out["base_digest"], original["base_digest"])
        self.assertEqual(out["rows"][1], {"bid": "B6", "first_seen": "2026-11-30T10:00", "deadline": "2026-11-25T17:00",
                                          "route": "SYN district board", "status": "late",
                                          "deadline_status": "after-deadline"})
        self.assertEqual((out["incremental"], out["timely_gain"], out["after_deadline"]), (2, 1, ["B6"]))
        self.assertEqual(out["rows"][0], original["rows"][0])
        self.assertEqual({r["status"] for r in out["rows"]}, {"late"})
        backdated = F.recovered_rows() + [{"bid": "B7", "first_seen": "2026-11-12T08:00", "deadline": "2026-11-20T17:00",
                                           "route": "SYN district board"}]
        err = self.rejected(M.recovery_edition, F.frozen_audit(), backdated, "SYN-REC-2026-11")
        self.assertEqual((err.reason, err.detail), ("first-seen-before-freeze", {"bid": "B7", "audit": "SYN-AUD-2026-11"}))

    def test_a_replay(self):
        again = self.assert_replay("b29-22", run_22, D22, between=lambda: run_22(after_deadline=True))
        self.assertEqual(again["incremental"], 1)


class TestB29_23(B29Case):
    """B29.23 Permitted regional copies stand in with their provenance; the publisher gap stays open, no extra traffic."""

    def test_a_original(self):
        out = run_23()
        self.assertEqual(out["districts"]["D1"], {"primary": "unavailable", "outage": "OUT-77",
                                                  "since": "2026-11-18T06:00", "gap": "open",
                                                  "equivalent": {"copy": "CP-1", "origin": "SYN D1 district board",
                                                                 "provenance": "regional-copy",
                                                                 "captured_at": "2026-11-19"}})
        self.assertEqual({d: v["primary"] for d, v in out["districts"].items()},
                         {"D1": "unavailable", "D2": "available", "D3": "available", "D4": "available"})
        self.assertEqual((out["open_gaps"], out["traffic"]), (["D1"], {"publisher_requests": 0, "copies_replayed": 1}))
        self.assertEqual(digest(out), D23)

    def test_b_changed(self):
        original = run_23()
        out = run_23(wide=True)
        self.assertEqual(out["open_gaps"], ["D1", "D2", "D3"])
        self.assertEqual(out["districts"]["D2"]["equivalent"]["origin"], "SYN D2 district board")
        self.assertEqual({d: out["districts"][d]["gap"] for d in ("D1", "D2", "D3")},
                         {"D1": "open", "D2": "open", "D3": "open"})
        self.assertEqual((out["districts"]["D3"]["equivalent"], out["districts"]["D3"]["reason"], out["districts"]["D3"]["gap"]),
                         (None, "no-permitted-equivalent", "open"))
        self.assertEqual(out["districts"]["D1"], original["districts"]["D1"])
        self.assertEqual(out["districts"]["D4"], original["districts"]["D4"])
        self.assertEqual(out["traffic"], {"publisher_requests": 0, "copies_replayed": 2})

    def test_a_replay(self):
        again = self.assert_replay("b29-23", run_23, D23, between=lambda: run_23(wide=True))
        self.assertEqual(again["open_gaps"], ["D1"])


class TestB29_24(B29Case):
    """B29.24 Only unseen identifiers from a fresh independent window can close a repaired defect."""

    def test_a_original(self):
        out = run_24()
        self.assertEqual(out["DEF-9"], {"status": "closed", "reason": "fresh-window-clean",
                                        "eligible": ["BID-201", "BID-202", "BID-203", "BID-204"],
                                        "excluded_known": [], "missed": []})
        self.assertEqual((out["DEF-4"]["status"], out["DEF-4"]["missed"]), ("open", ["BID-142"]))
        self.assertEqual(digest(out), D24)

    def test_b_changed(self):
        original = run_24()
        out = run_24(known_only=True)
        self.assertEqual(out["DEF-9"], {"status": "open", "reason": "no-unseen-identifiers", "eligible": [],
                                        "excluded_known": ["BID-77"], "missed": []})
        self.assertEqual(out["DEF-4"], original["DEF-4"])
        windows = F.fresh_windows()
        windows["DEF-9"]["start"] = "2026-11-05"
        self.assertEqual(M.revalidate(F.defects(), windows, F.fresh_samples())["DEF-9"]["reason"], "window-not-fresh")
        windows = F.fresh_windows()
        windows["DEF-9"]["selected_by"] = "builder-role"
        self.assertEqual(M.revalidate(F.defects(), windows, F.fresh_samples())["DEF-9"]["reason"],
                         "window-not-independent")

    def test_a_replay(self):
        again = self.assert_replay("b29-24", run_24, D24, between=lambda: run_24(known_only=True))
        self.assertEqual(again["DEF-9"]["status"], "closed")


class TestB29_25(B29Case):
    """B29.25 Every jurisdiction keeps its row in the signed gap log; an unknown denominator withholds the percentage."""

    def test_a_original(self):
        out = run_25()
        self.assertEqual((out["row_count"], out["counts"]), (37, {"State": 28, "UT": 8}))
        self.assertEqual(out["overall"], {"percentage": "96.3", "reason": None, "codes": [], "verified_routes": 1451,
                                          "known_procurers_at_least": 1506})
        self.assertEqual(out["rows"][9], {"code": "10", "name": "Jharkhand", "confirmed_buyers": 30,
                                          "verified_routes": 29, "rate": "29 of 30"})
        self.assertEqual(len(out["gap_log"]["entries"]), 25)
        self.assertEqual(out["gap_log"]["signature"]["role"], ROLE)
        self.assertEqual(digest(out), D25)

    def test_b_changed(self):
        original = run_25()
        out = run_25(cleared="10")
        self.assertEqual(out["row_count"], 37)
        self.assertEqual(out["rows"][9], {"code": "10", "name": "Jharkhand", "confirmed_buyers": None,
                                          "verified_routes": 29, "rate": None})
        self.assertEqual(out["overall"], {"percentage": None, "reason": "unknown-denominator", "codes": ["10"],
                                          "verified_routes": 1451, "known_procurers_at_least": 1476})
        self.assertIn({"code": "10", "gap": "unknown-denominator", "next_check": F.NEXT_CHECK}, out["gap_log"]["entries"])
        self.assertNotEqual(out["gap_log"]["signature"]["digest"], original["gap_log"]["signature"]["digest"])
        self.assertEqual(out["rows"][:9] + out["rows"][10:], original["rows"][:9] + original["rows"][10:])
        regs = F.registers()
        del regs["36"]
        gone = M.reconcile_registers(F.jurisdiction_edition(), regs, F.CENTRAL, F.RECONCILE_AS_OF, F.NEXT_CHECK, ROLE)
        self.assertEqual((gone["row_count"], gone["rows"][35]["code"], gone["overall"]["codes"]), (37, "36", ["36"]))
        self.assertIn({"code": "36", "gap": "missing-register", "next_check": F.NEXT_CHECK}, gone["gap_log"]["entries"])

    def test_a_replay(self):
        again = self.assert_replay("b29-25", run_25, D25, between=lambda: run_25(cleared="10"))
        self.assertEqual(again["overall"]["percentage"], "96.3")


class TestGroupB29_5(B29Case):
    """B29-5 Coverage stays limited while any active public body lacks a verified route."""

    def test_group_check(self):
        original = run_g5()
        self.assertEqual(original["coverage"], "limited")
        self.assertEqual(original["reasons"]["no_verified_route"], ["BU-3"])
        resolved = run_g5(resolved=True)
        self.assertEqual((resolved["coverage"], resolved["reasons"], resolved["percentage"]), ("full-offline", {}, "100.0"))
        fx = F.group5(resolved=True)
        fx["routes"] = [r for r in fx["routes"] if r["buyer"] != "BU-3"]
        one_gap = M.group_check(fx, F.SHARED_PUBLISHER, F.REGIONAL_AT, F.RECONCILE_AS_OF, F.NEXT_CHECK)
        self.assertEqual((one_gap["coverage"], one_gap["reasons"]), ("limited", {"no_verified_route": ["BU-3"]}))
        self.assertEqual(one_gap["percentage"], "100.0")
        stressed = run_g5(stress=True)
        self.assertEqual(stressed["coverage"], "limited")
        self.assertEqual(stressed["reasons"]["route_investigation"], ["OF-4"])
        self.assertEqual(stressed["reasons"]["unknown_denominator"], ["10"])
        self.assertEqual((stressed["percentage"], stressed["rows"]), (None, 37))
        self.assertEqual(sorted(diff(original, stressed)), ["percentage", "reasons", "recovered_late"])
        self.assertEqual(deepcopy(original), run_g5())
        self.assert_replay("b29-g5", run_g5, DG5, between=lambda: run_g5(resolved=True))
