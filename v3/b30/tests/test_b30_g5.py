"""B30 group 5 (field audit): A, B and A-prime runs on rotation, scorecards, comparisons, fallback yield, acceptance."""
from v3.b30 import fieldaudit as A
from v3.b30 import fixtures as F
from v3.b30.common import digest, review_record
from v3.b30.tests.base import B30Case

D21 = "2f61783d2ea809e820001a74e563ee1bab26f21e933dbed477cb024d94a3be75"
D22 = "531dc9c31381e7194df65ab9673a3c0b6264fac45559f201e2f7feecffde245e"
D23 = "47a426f1f415d9e09b07779008dd0ecada08bdf6ef87e6d49a9c48376d922d9f"
D24 = "9ade4c6f8cdc94e6dba136e4f099b6662e918513d087e7dceda54a6b43302943"
D25 = "69f3802597a1be79892be441515d2e9ad7283643a7fcd790d359427835c9babf"
DG5 = "479f4a3feb266cac77a338534292815e71355ec401d3d80cc09a52d8d55d4886"


def run_21(drop=()):
    return A.freeze_rotation(F.REFERENCE, F.primaries(), F.local_draws(drop), F.BLOCKERS, F.SEED)


def run_22(duplicate=False):
    return A.family_reports(F.families(duplicate))


def run_23(paywall=()):
    return A.compare_lists(F.UP_OFFICIAL, F.UP_VENDOR, F.vendor_pages(paywall), F.UP_BOARD)


def run_24(all_known=False):
    return A.fallback_yield(F.MH_PRIMARY, F.fallbacks(all_known))


def run_25(drop=(), snapshot=None):
    return A.scoped_acceptance(F.decisions(drop), snapshot or F.SCOPED)


def run_g5():
    return A.group_check(F.g5_fixture())


class TestB30_21(B30Case):
    """B30.21 All 36 jurisdictions stay scheduled with an independent local draw, blocked primaries included."""

    def test_a_original(self):
        out = run_21()
        self.assertEqual(out["count"], 36)
        self.assertEqual(sorted(r["code"] for r in out["rotation"]), sorted(F.JURISDICTIONS))
        blocked = {r["code"]: (r["slot"], r["local_route"]) for r in out["rotation"] if r["primary"] == "blocked"}
        self.assertEqual(blocked, {"LD": (4, "SYN-LD-LOCAL-BOARD"), "LA": (9, "SYN-LA-LOCAL-BOARD")})
        self.assertEqual(max(r["slot"] for r in out["rotation"]), 12)
        self.assertEqual(digest(out), D21)

    def test_b_changed(self):
        ledger = self.ledger()
        original = run_21()
        self.assertEqual(ledger.put("b30-21-rotation", original), "written")
        frozen_bytes = ledger.bytes()
        err = self.rejected(run_21, drop=("LA",))
        self.assertEqual((err.reason, err.detail), ("local-draw-missing", {"codes": ["LA"]}))
        self.assertEqual(ledger.bytes(), frozen_bytes)
        self.assertEqual(run_21(), original)
        draws = F.local_draws()
        draws["LD"] = dict(draws["LD"], route="SYN-LD-STATE-PORTAL")
        err = self.rejected(A.freeze_rotation, F.REFERENCE, F.primaries(), draws, F.BLOCKERS, F.SEED)
        self.assertEqual((err.reason, err.detail), ("local-draw-not-independent", {"codes": ["LD"]}))

    def test_a_replay(self):
        again = self.assert_replay("b30-21", run_21, D21)
        self.assertEqual(again["blocked"], ["LA", "LD"])


class TestB30_22(B30Case):
    """B30.22 Each family reports recall, accuracy, duplicates, files, delay and sample limits before repairs."""

    def test_a_original(self):
        out = run_22()
        cpwd = out["B05-CPWD"]
        self.assertEqual((cpwd["recall"]["numerator"], cpwd["recall"]["denominator"], cpwd["missed"]),
                         (4, 5, ["SYN/CPWD/2026/0005"]))
        self.assertEqual(cpwd["recall"]["uncertainty"]["lower"], 0.375535)
        self.assertEqual((cpwd["accuracy"]["numerator"], cpwd["accuracy"]["denominator"]), (3, 4))
        self.assertEqual(cpwd["files"], {"found": 11, "expected": 12, "missing": 1})
        self.assertEqual(cpwd["delay"], {"n": 4, "median": 22.5, "max": 30})
        self.assertEqual(cpwd["sample"], {"proposed": 100, "observed": 5, "shortfall": 95})
        self.assertEqual(out["B08-NHAI"]["delay"]["n"], 3)
        self.assertEqual([r["duplicates"] for r in out.values()], [0, 0, 0])
        self.assertEqual(digest(out), D22)

    def test_b_changed(self):
        original = run_22()
        out = run_22(duplicate=True)
        self.assertEqual(out["B08-NHAI"]["duplicates"], 1)
        for field in ("recall", "accuracy", "files", "delay", "sample", "missed"):
            self.assertEqual(out["B08-NHAI"][field], original["B08-NHAI"][field])
        self.assertEqual(out["B05-CPWD"], original["B05-CPWD"])
        self.assertEqual(out["B19-WB"], original["B19-WB"])

    def test_a_replay(self):
        again = self.assert_replay("b30-22", run_22, D22)
        self.assertEqual(len(again), 3)


class TestB30_23(B30Case):
    """B30.23 A paywalled vendor page is unknown both ways and vendor-only leads stay unresolved."""

    def test_a_original(self):
        out = run_23()
        self.assertEqual(out["summary"], {"official_first": {"found": 2, "not-in-vendor": 1},
                                          "vendor_first": {"confirmed": 3, "unresolved": 1}})
        self.assertEqual(out["vendor_first"]["V-4"], "unresolved")
        self.assertEqual(digest(out), D23)

    def test_b_changed(self):
        original = run_23()
        out = run_23(paywall=("V-2",))
        self.assertEqual(out["official_first"]["SYN/UP/PWD/2026/0012"], "unknown")
        self.assertEqual(out["vendor_first"]["V-2"], "unknown")
        self.assertEqual(out["vendor_first"]["V-4"], "unresolved")
        for ref in ("SYN/UP/PWD/2026/0011", "SYN/UP/PWD/2026/0013"):
            self.assertEqual(out["official_first"][ref], original["official_first"][ref])
        for lead in ("V-1", "V-3", "V-4"):
            self.assertEqual(out["vendor_first"][lead], original["vendor_first"][lead])
        self.assertNotIn("missing", out["summary"]["vendor_first"])

    def test_a_replay(self):
        again = self.assert_replay("b30-23", run_23, D23)
        self.assertEqual(again["official_first"]["SYN/UP/PWD/2026/0012"], "found")


class TestB30_24(B30Case):
    """B30.24 Fallback cost is divided by additional verified IDs only; zero gain is flagged, classes retained."""

    def test_a_original(self):
        out = run_24()
        f1 = out["fallbacks"][0]
        self.assertEqual((f1["additional"], f1["cost_per_additional"], f1["unverified"]),
                         (["SYN/MH/2026/0007", "SYN/MH/2026/0008"], "750.00", ["SYN/MH/2026/0009"]))
        self.assertEqual(out["total_additional"], 3)
        self.assertEqual(digest(out), D24)

    def test_b_changed(self):
        original = run_24()
        out = run_24(all_known=True)
        f1 = out["fallbacks"][0]
        self.assertEqual((f1["additional"], f1["cost_per_additional"], f1["flags"]), ([], None, ["zero-recovery"]))
        self.assertEqual(f1["already_known"], F.MH_PRIMARY[:3])
        self.assertEqual(f1["unresolved_classes"], ["restricted-attachment"])
        self.assertEqual(out["fallbacks"][1], original["fallbacks"][1])
        self.assertEqual(out["total_additional"], 1)

    def test_a_replay(self):
        again = self.assert_replay("b30-24", run_24, D24)
        self.assertEqual(again["fallbacks"][1]["cost_per_additional"], "900.00")


class TestB30_25(B30Case):
    """B30.25 Full acceptance needs all 13 priorities with direct event evidence; a trial is never approval."""

    def test_a_original(self):
        out = run_25()
        self.assertEqual((len(out["in_scope"]), out["excluded"], out["full_acceptance"]), (13, [], True))
        self.assertEqual((out["deployment"], out["approval_recorded"]), ("none", False))
        self.assertEqual(digest(out), D25)

    def test_b_changed(self):
        original = run_25()
        out = run_25(drop=("B08",))
        self.assertEqual(out["excluded"], [{"priority": "B08", "family": "NHAI", "missing": ["direct-amendment-evidence"]}])
        self.assertEqual((out["full_acceptance"], out["reasons"]), (False, ["priorities-incomplete"]))
        self.assertEqual(out["in_scope"], [p for p in original["in_scope"] if p != "B08"])
        trial = run_25(snapshot=F.TRIAL)
        self.assertEqual((trial["full_acceptance"], trial["reasons"]), (False, ["trial-snapshot-not-approval"]))
        self.assertEqual(out["deployment"], "none")

    def test_a_replay(self):
        again = self.assert_replay("b30-25", run_25, D25)
        self.assertEqual(again["approval_recorded"], False)


class TestGroupB30_5(B30Case):
    """B30-5 A notice found only after the frozen comparison still counts against first-pass recall."""

    def test_group_check(self):
        out = run_g5()
        self.assertEqual(out["recall_after_recovery"], out["recall_before"])
        self.assertEqual((out["recall_before"]["numerator"], out["recall_before"]["denominator"]), (4, 5))
        self.assertEqual(out["missed"], ["SYN/UP/PWD/2026/0005"])
        self.assertEqual(out["recovered_after_freeze"], ["SYN/UP/PWD/2026/0005"])
        self.assertEqual((out["additional"], out["scheduled"], out["full_acceptance"]), (1, 36, False))
        fx = F.g5_fixture()
        fx["recovered_rows"][0]["added_at"] = "2026-12-11T09:00:00+05:30"
        if_pre = A.group_check(fx)
        self.assertEqual(if_pre["recall_after_recovery"]["numerator"], 5)
        record = review_record("B30-5", out, if_pre)
        self.assertEqual(record["changed"], ["missed", "recall_after_recovery", "recovered_after_freeze"])
        again = self.assert_replay("b30-g5", run_g5, DG5)
        self.assertEqual(again["missed"], ["SYN/UP/PWD/2026/0005"])
