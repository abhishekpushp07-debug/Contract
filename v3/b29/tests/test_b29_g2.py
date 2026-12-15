"""B29 group 2 (local authority changes): A, B and A-prime runs on LGD successions, owners, packages, matrix, statuses."""
from v3.b29 import fixtures as F
from v3.b29 import local as M
from v3.b29.common import diff, digest
from v3.b29.tests.base import B29Case

D06 = "baec1aaadaa0459f8d0b765e9d6c2a1492e49e6035cc87efffcb5c0c9c488d96"
D07 = "a7782318992204f2299acd9ffca11f43d8809b6fb138c71b8f2418f7b72e224b"
D08 = "8a33680affd2e69e984c744deeba1148b617ecb5bac7179c480717121a9c203c"
D09 = "196937b5da5080cd7ac704c081164106d65c6cf36ca3b54792dc192898eeb1d8"
D10 = "cfbde79b6e8c72625e80b60c28b6d0654ad60344cc3878bdb73e166317037d0a"
DG2 = "65da00b7796fc3255e60288c9bbf4fd1031074dacae0cd0e27a6a65db695e1e0"
AUTHORITIES = ("A1", "A2", "A3", "A4")


def run_06(new_code=False):
    return M.lgd_history(F.lgd_units(new_code), F.lgd_changes(new_code), F.lgd_publications())


def run_07(hospital=False):
    return M.procurement_owner(F.board_notices(hospital), F.LOCAL_OFFICES, F.LOCAL_HOSTS, F.delegations())


def run_08(state_copy=False):
    return M.pmgsy_opportunities(F.pmgsy_rows(state_copy))


def run_09(drop_regional=False):
    return M.jurisdiction_matrix(F.matrix_requirements(), F.matrix_observations(drop_regional), F.MATRIX_AS_OF)


def run_10(clear_a1=False):
    return M.authority_status(F.prior_status(), F.authority_notices(clear_a1), F.status_evidence(), F.STATUS_AS_OF,
                              AUTHORITIES)


def run_g2(stress=False):
    return M.group_check(F.group2(stress))


class TestB29_06(B29Case):
    """B29.06 Retired LGD units keep their history; a new code activates only on a dated successor decision."""

    def test_a_original(self):
        out = run_06()
        d101 = out["units"]["D-101"]
        self.assertEqual((d101["from"], d101["to"], d101["successors"]), ("1990-01-01", "2025-08-15", ["D-145", "D-146"]))
        self.assertEqual(d101["decisions"], [{"change": "CH-1", "notice": "SYN Gazette notification LG/2025/77",
                                              "effective": "2025-08-15"}])
        self.assertEqual((out["units"]["D-145"]["from"], out["units"]["M-501"]["from"]), ("2025-08-15", "2024-04-01"))
        self.assertEqual(out["retired"], ["D-101", "NP-301"])
        self.assertEqual({k: v["status"] for k, v in out["publications"].items()},
                         {"P1": "active", "P2": "retired-at-publication", "P3": "active", "P4": "retired-at-publication",
                          "P5": "active", "P6": "unknown-code"})
        self.assertEqual(out["publications"]["P2"]["successors"], ["D-145", "D-146"])
        self.assertEqual(out["pending"], [])
        self.assertEqual(digest(out), D06)

    def test_b_changed(self):
        original = run_06()
        out = run_06(new_code=True)
        self.assertEqual(out["pending"], [{"code": "D-147", "change": "CH-3", "reason": "successor-undated"}])
        self.assertIsNone(out["units"]["D-147"]["from"])
        self.assertEqual(out["publications"]["P6"], {"code": "D-147", "status": "pending-decision"})
        self.assertEqual((out["units"]["D-146"]["to"], out["units"]["D-146"]["successors"]), (None, []))
        for code in ("D-101", "D-145", "D-146", "NP-301", "M-501", "GP-701", "TB-901"):
            self.assertEqual(out["units"][code], original["units"][code])
        for pid in ("P1", "P2", "P3", "P4", "P5"):
            self.assertEqual(out["publications"][pid], original["publications"][pid])
        self.assertEqual(out["retired"], original["retired"])
        units = F.lgd_units(True)
        err = self.rejected(M.lgd_history, units, F.lgd_changes() + [dict(F.lgd_changes(True)[2], successors=["D-999"])],
                            F.lgd_publications())
        self.assertEqual((err.reason, err.detail), ("unknown-code", {"code": "D-999", "change": "CH-3"}))
        no_change = M.lgd_history(units, F.lgd_changes(), F.lgd_publications())
        self.assertEqual(no_change["pending"], [{"code": "D-147", "change": None, "reason": "new-code-without-decision"}])

    def test_a_replay(self):
        again = self.assert_replay("b29-06", run_06, D06, between=lambda: run_06(new_code=True))
        self.assertEqual(again["retired"], ["D-101", "NP-301"])


class TestB29_07(B29Case):
    """B29.07 The signing office with delegated power owns a notice; the district board only hosts it."""

    def test_a_original(self):
        out = run_07()
        self.assertEqual(out["OG-N1"], {"host": F.OG_BOARD, "host_district": "SYN Oldganj", "host_operator": "OFF-EE-PWD-OG",
                                        "signatory": "OFF-EE-PWD-OG", "owner": "OFF-EE-PWD-OG", "owner_dept": "SYN-PWD",
                                        "basis": "SYN PWD delegation order 2024/7", "status": "owned",
                                        "host_owns": True})
        self.assertEqual(digest(out), D07)

    def test_b_changed(self):
        original = run_07()
        out = run_07(hospital=True)
        n2 = out["OG-N2"]
        self.assertEqual((n2["owner"], n2["owner_dept"], n2["basis"]),
                         ("OFF-MS-DH-OG", "SYN-HFW", "SYN HFW delegation order 2025/2"))
        self.assertEqual((n2["host"], n2["host_operator"], n2["host_owns"]), (F.OG_BOARD, "OFF-EE-PWD-OG", False))
        self.assertEqual(out["OG-N1"], original["OG-N1"])
        notices = F.board_notices(True)
        notices[1]["signed_by"] = "SYN District Magistrate Oldganj"
        held = M.procurement_owner(notices, F.LOCAL_OFFICES, F.LOCAL_HOSTS, F.delegations())["OG-N2"]
        self.assertEqual((held["owner"], held["status"], held["reason"], held["host_owns"]),
                         (None, "review", "signatory-without-delegation", False))

    def test_a_replay(self):
        again = self.assert_replay("b29-07", run_07, D07, between=lambda: run_07(hospital=True))
        self.assertEqual(list(again), ["OG-N1"])


class TestB29_08(B29Case):
    """B29.08 A package in both the national and state index is one confirmed opportunity with both sources."""

    def test_a_original(self):
        out = run_08()
        self.assertEqual(out["confirmed"], 3)
        self.assertEqual([(o["package"], len(o["sources"])) for o in out["opportunities"]],
                         [("SYN-UP/12/034", 1), ("SYN-UP/12/035", 1), ("SYN-UP/14/007", 1)])
        self.assertEqual(digest(out), D08)

    def test_b_changed(self):
        original = run_08()
        out = run_08(state_copy=True)
        self.assertEqual(out["confirmed"], 3)
        self.assertEqual([s["index"] for s in out["opportunities"][0]["sources"]], ["national", "state"])
        self.assertEqual(out["opportunities"][0]["sources"][1]["printed"], "SYN-UP / 12 / 034")
        self.assertEqual(out["opportunities"][1:], original["opportunities"][1:])
        rows = F.pmgsy_rows(True)
        rows[3]["agency"] = "SYN-UP-PIU-XX"
        self.assertEqual(M.pmgsy_opportunities(rows)["confirmed"], 4)
        rows = F.pmgsy_rows(True)
        rows[3]["code_verified"] = False
        unverified = M.pmgsy_opportunities(rows)
        self.assertEqual((unverified["confirmed"], [u["index"] for u in unverified["unverified"]]), (3, ["state"]))

    def test_a_replay(self):
        again = self.assert_replay("b29-08", run_08, D08, between=lambda: run_08(state_copy=True))
        self.assertEqual(again["confirmed"], 3)


class TestB29_09(B29Case):
    """B29.09 A missing regional-language edition stays exposed even when every English feed is healthy."""

    def test_a_original(self):
        out = run_09()
        self.assertEqual({j: (r["required"], r["status"], r["english_healthy"]) for j, r in out.items()},
                         {"SYN-KA": (4, "complete", True), "SYN-OD": (2, "complete", True)})
        self.assertEqual(digest(out), D09)

    def test_b_changed(self):
        original = run_09()
        out = run_09(drop_regional=True)
        self.assertEqual(out["SYN-KA"]["exposed"], [{"cell": "kn/works/physical", "channel": "ka-kannada-print-bengaluru",
                                                     "reason": "no-fresh-observation"}])
        self.assertEqual((out["SYN-KA"]["status"], out["SYN-KA"]["english_healthy"]), ("gap", True))
        self.assertEqual(out["SYN-KA"]["satisfied"], ["en/works/online", "en/goods/online", "en/works/physical"])
        self.assertEqual(out["SYN-OD"], original["SYN-OD"])
        stale = F.matrix_observations()
        stale[2]["observed_on"] = "2026-11-10"
        self.assertEqual(M.jurisdiction_matrix(F.matrix_requirements(), stale, F.MATRIX_AS_OF)["SYN-KA"]["status"], "gap")

    def test_a_replay(self):
        again = self.assert_replay("b29-09", run_09, D09, between=lambda: run_09(drop_regional=True))
        self.assertEqual(again["SYN-KA"]["status"], "complete")


class TestB29_10(B29Case):
    """B29.10 Status changes are dated with reason and source; an empty sample never makes a buyer non-procuring."""

    def test_a_original(self):
        out = run_10()
        self.assertEqual({a: s["status"] for a, s in out["status"].items()},
                         {"A1": "active", "A2": "delegated", "A3": "non-procuring", "A4": "unknown"})
        self.assertEqual(out["status"]["A1"], {"status": "active", "reason": "recent-notices", "source": "A1-N8"})
        self.assertEqual(out["transitions"], [{"authority": "A4", "from": None, "to": "unknown", "on": "2026-12-01",
                                               "reason": "no-dated-evidence", "source": None}])
        self.assertEqual(digest(out), D10)

    def test_b_changed(self):
        original = run_10()
        out = run_10(clear_a1=True)
        self.assertEqual(out["status"]["A1"], {"status": "dormant", "reason": "no-recent-notices",
                                               "source": "sample to 2026-12-01"})
        self.assertEqual(out["transitions"][0], {"authority": "A1", "from": "active", "to": "dormant", "on": "2026-12-01",
                                                 "reason": "no-recent-notices", "source": "sample to 2026-12-01"})
        for a in ("A2", "A3", "A4"):
            self.assertEqual(out["status"][a], original["status"][a])
        err = self.rejected(M.propose_transition, out["status"], {"authority": "A1", "to": "non-procuring",
                                                                  "reason": "no-recent-notices"})
        self.assertEqual((err.reason, err.detail), ("mandate-evidence-missing",
                                                    {"authority": "A1", "claimed": "no-recent-notices"}))
        moved = M.propose_transition(out["status"], {"authority": "A1", "to": "non-procuring", "reason": "mandate",
                                                     "mandate_document": "SYN order abolishing purchase wing"})
        self.assertEqual(moved["A1"]["status"], "non-procuring")
        self.assertEqual(out["status"]["A1"]["status"], "dormant")

    def test_a_replay(self):
        again = self.assert_replay("b29-10", run_10, D10, between=lambda: run_10(clear_a1=True))
        self.assertEqual(again["status"]["A1"]["status"], "active")


class TestGroupB29_2(B29Case):
    """B29-2 A retired code neither erases its buyer nor adds a second tender; issue and publication dates differ."""

    def test_group_check(self):
        original = run_g2()
        self.assertEqual(original["tenders"], 1)
        self.assertEqual(original["tender_rows"][0]["listings"], [
            {"listing": "L1", "code": "D-101", "issue_check": "active", "publication_check": "retired"}])
        self.assertEqual(original["tender_rows"][0]["issuer"], {"code": "D-101", "basis": "issue-date 2025-08-10"})
        self.assertEqual(original["retired_buyers_kept"], ["D-101", "NP-301"])
        stressed = run_g2(stress=True)
        self.assertEqual(stressed["tenders"], 1)
        self.assertEqual(stressed["tender_rows"][0]["listings"][1],
                         {"listing": "L2", "code": "D-145", "issue_check": "not-yet-created", "publication_check": "active"})
        self.assertEqual(stressed["tender_rows"][0]["issuer"], original["tender_rows"][0]["issuer"])
        self.assertEqual(stressed["buyers"], original["buyers"])
        self.assertIn("D-101", stressed["buyers"])
        self.assertEqual(stressed["pending_codes"], ["D-147"])
        self.assertEqual(stressed["owners"], {"OG-N1": "OFF-EE-PWD-OG", "OG-N2": "OFF-MS-DH-OG"})
        self.assertEqual((stressed["packages"], stressed["matrix_gaps"]["SYN-KA"]), (3, ["kn/works/physical"]))
        self.assertEqual(stressed["status"]["A1"], "dormant")
        self.assertEqual(sorted(diff(original, stressed)), ["matrix_gaps", "owners", "pending_codes", "status",
                                                            "tender_rows"])
        self.assert_replay("b29-g2", run_g2, DG2, between=lambda: run_g2(stress=True))
