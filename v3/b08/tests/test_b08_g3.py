"""B08 group 3 (cross-state projects): A, B and A-prime runs on synthetic stretches, packages, money, archive and cutoffs."""
from v3.b08 import corridors as C
from v3.b08 import fixtures as F
from v3.b08.common import digest
from v3.b08.tests.base import B08Case

D11 = "bed7e36cc9d5b07aca5ee0a527ed6661d9ab72ec44e8cd4b6ed4b66ee4b7e615"
D12 = "931b7f7e0f9811c4aeff294c06faefb1d8d37a82b4693049cf74b511dd5ad858"
D13 = "83b16e7bd95db9e9e5c582d6b3346d92817a3f970243c6ed84c0d6b8276aaeb6"
D14 = "721273247581c8cee26a3efb0b4ff9d4569a4dc2eae693c94cc031e89842cf98"
D15 = "60b6b2aa1b2b3eb0f7cf78543ee8a381d6eaa84a545ea2363a0b8a17aa20f1db"
DG3 = "f2c5c1d570e59d8d4915610f573c74b9a78237216d5a18b529f504b6b1047cdb"
DELIVERY = F.jk_delivery()
BINDING = F.jk_binding(DELIVERY)


def run_11(state="Uttar Pradesh"):
    return C.work_states(F.dde_project(state))


def run_12(cor2=False, corrections=None):
    rows = corrections or [F.JK_COR1] + ([F.JK_COR2] if cor2 else [])
    return C.package_deadlines(F.JK_INVITATION, rows, F.clone(DELIVERY), F.clone(BINDING))


def run_13(security="₹ 2.50 crore"):
    return [C.project_value(n) for n in F.highway_notices(security)]


def run_14(window="2025-09-12", tender=F.ANNULLED):
    return C.archive_review(tender, F.ARCHIVE, window)


def run_15(replay=False, corrigendum=None):
    return C.join_corrigendum(F.PORTAL_RECORD, corrigendum or F.CORRIGENDUM_1, F.portal_copies(replay))


def run_g3():
    return C.agency_vs_portal(F.PORTAL_RECORD, F.CORRIGENDUM_1, F.portal_copies(True), F.JK_INVITATION,
                              [F.JK_COR1, F.JK_COR2], F.clone(DELIVERY), F.clone(BINDING), F.ARCHIVE, F.ANNULLED,
                              "2025-09-12")


class TestB08_11(B08Case):
    """B08.11 Moving the project office outside the documented work states adds no state to the corridor."""

    def test_a_original(self):
        out = run_11()
        self.assertEqual(out["work_states"], ["Delhi", "Uttar Pradesh", "Uttarakhand"])
        self.assertEqual(out["uncited_endpoints"], ["DDE-S2:uncited roadside marker"])
        self.assertTrue(out["office"]["in_work_states"])
        self.assertEqual(digest(out), D11)

    def test_b_changed(self):
        original = run_11()
        out = run_11("Haryana")
        self.assertEqual(out["work_states"], original["work_states"])
        self.assertNotIn("Haryana", out["work_states"])
        self.assertEqual((out["office"]["state"], out["office"]["in_work_states"]), ("Haryana", False))
        self.assertEqual(out["stretches"], original["stretches"])

    def test_a_replay(self):
        self.assert_replay("b08-11", run_11, D11, changed=lambda: run_11("Haryana"))


class TestB08_12(B08Case):
    """B08.12 The JK-01 extension leaves JK-02's deadline; a later JK-02-only correction leaves JK-01's extension."""

    def test_a_original(self):
        out = run_12()
        self.assertEqual(out["JK-01"], {"deadline": "2026-12-08T15:00", "history": [
            ["original", None, "2026-12-01T15:00"], ["COR-1", "2026-12-01T15:00", "2026-12-08T15:00"]]})
        self.assertEqual(out["JK-02"], {"deadline": "2026-12-01T15:00",
                                        "history": [["original", None, "2026-12-01T15:00"]]})
        self.assertEqual(digest(out), D12)

    def test_b_changed(self):
        original = run_12()
        out = run_12(cor2=True)
        self.assertEqual(out["JK-02"]["deadline"], "2026-12-11T15:00")
        self.assertEqual(out["JK-02"]["history"][-1], ["COR-2", "2026-12-01T15:00", "2026-12-11T15:00"])
        self.assertEqual(out["JK-01"], original["JK-01"])
        again = dict(F.JK_COR1, id="COR-3", issued_on="2026-11-16",
                     text="Corrigendum 3 (synthetic): Package JK-01 bid due date extended to 15.12.2026 15:00 hrs.")
        chained = run_12(corrections=[F.JK_COR1, F.JK_COR2, again])
        self.assertEqual(chained["JK-01"]["history"][-1], ["COR-3", "2026-12-08T15:00", "2026-12-15T15:00"])
        self.assertEqual(chained["JK-02"], out["JK-02"])
        loose = dict(F.JK_COR2, text="Corrigendum 2 (synthetic): bid due date extended to 11.12.2026 15:00 hrs.")
        self.assertEqual(self.rejected(run_12, corrections=[F.JK_COR1, loose]).reason, "unscoped-correction")
        other = dict(F.JK_COR2, text=F.JK_COR2["text"].replace("JK-02", "JK-03"))
        self.assertEqual(self.rejected(run_12, corrections=[other]).detail["packages"], ["JK-03"])

    def test_a_replay(self):
        self.assert_replay("b08-12", run_12, D12, changed=lambda: run_12(cor2=True))


class TestB08_13(B08Case):
    """B08.13 A notice quoting only a fee and bid security leaves project value unknown, however large the security."""

    def test_a_original(self):
        hw1, hw2 = run_13()
        self.assertEqual((hw1["project_value"], hw1["value_state"], hw1["monetary_roles"]),
                         (None, "unknown", {"fee": "25000", "bid_security": "25000000"}))
        self.assertEqual((hw2["project_value"], hw2["value_state"]), ("12500000000", "stated"))
        self.assertEqual(digest([hw1, hw2]), D13)

    def test_b_changed(self):
        original = run_13()
        hw1, hw2 = run_13("₹ 5,000 crore")
        self.assertEqual((hw1["project_value"], hw1["value_state"]), (None, "unknown"))
        self.assertEqual(hw1["monetary_roles"]["bid_security"], "50000000000")
        self.assertGreater(int(hw1["monetary_roles"]["bid_security"]), int(hw2["project_value"]))
        self.assertEqual(hw2, original[1])

    def test_a_replay(self):
        self.assert_replay("b08-13", run_13, D13, changed=lambda: run_13("₹ 5,000 crore"))


class TestB08_14(B08Case):
    """B08.14 Archive review finds the 20 August 2025 annulment after the 13 August close; a short window flags the gap."""

    def test_a_original(self):
        out = run_14()
        self.assertEqual((out["close"], out["status"]), ("2025-08-13", "annulment-after-close"))
        self.assertEqual(out["outcome"], {"kind": "annulment", "date": "2025-08-20", "days_after_close": 7})
        self.assertEqual([k for _, k, _ in out["timeline"]],
                         ["published", "clarification", "clause-revision", "close", "annulment"])
        self.assertEqual(digest(out), D14)

    def test_b_changed(self):
        sibling = run_14("2025-09-30", "2025_NHAI_900512_1")
        out = run_14("2025-08-19")
        self.assertEqual((out["outcome"], out["status"], out["window_short"]), (None, "closed-outcome-unknown", True))
        self.assertEqual(out["gap"], {"after": "2025-08-19", "action": "continue-issuer-archive"})
        self.assertNotIn("annulment", [k for _, k, _ in out["timeline"]])
        self.assertEqual(run_14("2025-09-30", "2025_NHAI_900512_1"), sibling)
        self.assertEqual(sibling["status"], "award-after-close")

    def test_a_replay(self):
        self.assert_replay("b08-14", run_14, D14, changed=lambda: run_14("2025-08-19"))


class TestB08_15(B08Case):
    """B08.15 IHMCL Corrigendum 1 moves 2026_NHAI_295749_1 from 10 to 17 December 2026 at 17:00; a replay cannot undo it."""

    def test_a_original(self):
        out = run_15()
        self.assertEqual([h["value"] for h in out["history"]], ["2026-12-10T17:00+05:30", "2026-12-17T17:00+05:30"])
        self.assertEqual((out["current"], out["current_utc"], out["issuer"]),
                         ("2026-12-17T17:00+05:30", "2026-12-17T11:30:00Z", "LEGAL-IHMCL"))
        self.assertEqual(out["stale_portal"], [])
        self.assertEqual(digest(out), D15)

    def test_b_changed(self):
        original = run_15()
        out = run_15(replay=True)
        self.assertEqual((out["current"], out["history"]), (original["current"], original["history"]))
        self.assertEqual(out["stale_portal"], [{"seen": "2026-12-06", "value": "2026-12-10T17:00+05:30",
                                                "status": "stale-portal-copy"}])
        wrong = dict(F.CORRIGENDUM_1, package="Package 2 (synthetic)")
        self.assertEqual(self.rejected(run_15, corrigendum=wrong).reason, "package-mismatch")
        other = dict(F.CORRIGENDUM_1, tender_id=F.ANNULLED)
        self.assertEqual(self.rejected(run_15, corrigendum=other).reason, "id-mismatch")

    def test_a_replay(self):
        self.assert_replay("b08-15", run_15, D15, changed=lambda: run_15(replay=True))


class TestGroupB08_3(B08Case):
    """B08-3 Agency-only corrections and an archive outcome survive portal copies that never changed."""

    def test_group_scenario(self):
        out = run_g3()
        self.assertEqual(out["cutoff"], {"current": "2026-12-17T17:00+05:30",
                                         "portal_values": ["2026-12-10T17:00+05:30"], "stale_portal": 1})
        self.assertEqual(out["packages"], {"JK-01": "2026-12-08T15:00", "JK-02": "2026-12-11T15:00"})
        self.assertEqual(out["archive"]["status"], "annulment-after-close")
        self.assertEqual(C.work_states(F.dde_project("Haryana"))["work_states"], run_11()["work_states"])
        self.assertIsNone(C.project_value(F.highway_notices()[0])["project_value"])
        self.assert_replay("b08-g3", run_g3, DG3)
