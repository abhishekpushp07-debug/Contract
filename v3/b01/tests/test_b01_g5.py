"""B01 group 5 (measured coverage): A, B and A-prime runs on synthetic denominators, health, queues and fallbacks."""
from v3.b01 import coverage as C
from v3.b01 import fixtures as F
from v3.b01.common import Rejected, digest
from v3.b01.tests.base import B01Case

D21 = "d205bd85c770ef0724b14e9c499085fcbb423794a27711525b309ca98c289da2"
D22 = "db2e3864766585b8824e9ea6b5075dac4c6ed19db21d8a25f081a1f2dc7c8933"
D23 = "52d295ffbd78937e267bf3c9e479a65986b5f53e3746fdc56c6b23fde1e89bb2"
D24 = "7fe7915e4b605abc4e0c51edbd365c46f93d518b48221f960da20381c17e71f0"
D25 = "6bb32ed4a80f0694791c0b4414176d8d7b7ecdaa706609a0cef2c1a37c6b65bd"
DG5 = "12f02770a86c854a16d66703cfcc0771baeda9c9c205e26129d821c6e875d4d8"


def run_21(observations=None):
    frozen = C.freeze_denominators("ED-2026-12-01", F.denominators())
    return {"frozen": frozen, "joined": C.join_observations(frozen, observations or F.observations())}


def run_22(file_end="2027-01-01T00:00:00Z"):
    br, ap, checks = F.health_routes()
    panel = F.health_panel(file_end=file_end)
    return {r["route"]: C.route_health(panel, r, checks[r["route"]], F.HEALTH_AT) for r in (br, ap)}


def run_23(issues=None):
    return C.investigation_queue(issues or F.issues(), F.TODAY)


def run_24():
    return C.freeze_priority(F.priority_manifest())


def run_25(expire=None):
    panel, targets = F.rehearsal(expire=expire)
    return C.rehearse_outage(panel, targets, F.OUTAGE_AT)


class TestB01_21(B01Case):
    """B01.21 Frozen buyer, office and channel totals ignore observation volume and blocked routes."""

    def test_a_original(self):
        out = run_21()
        self.assertEqual(out["frozen"]["totals"]["BR"], {"buyers": 3, "channels": 3, "offices": 4, "unresolved": 1})
        self.assertEqual(out["joined"]["measured_channels"], {"AP": 1, "BR": 2})
        self.assertEqual(out["joined"]["unobserved"], {"AP": [], "BR": ["CH-3"]})
        self.assertEqual(out["joined"]["totals"], out["frozen"]["totals"])
        self.assertEqual(digest(out), D21)

    def test_b_changed(self):
        original = run_21()
        extra = [{"obs_id": "o%d" % n, "channel": "CH-1", "ok": True} for n in (4, 5, 6)]
        out = run_21(F.observations() + extra)
        self.assertEqual(out["frozen"]["digest"], original["frozen"]["digest"])
        self.assertEqual(out["joined"]["totals"], original["joined"]["totals"])
        self.assertEqual(out["joined"]["measured_channels"], {"AP": 1, "BR": 2})
        self.assertEqual(out["joined"]["unobserved"]["AP"], [])
        tampered = dict(original["frozen"], base=dict(original["frozen"]["base"], AP={"buyers": [], "channels": [],
                                                                                      "offices": [], "unresolved": []}))
        with self.assertRaises(Rejected) as caught:
            C.join_observations(tampered, F.observations())
        self.assertEqual(caught.exception.reason, "base-changed")

    def test_a_replay(self):
        self.assert_replay("denominators-ed-2026-12-01", run_21, D21)


class TestB01_22(B01Case):
    """B01.22 A healthy listing confers no file rights and no timely correction or award check."""

    def test_a_original(self):
        out = run_22()
        self.assertEqual({k: v["status"] for k, v in out["R-BR"]["events"].items()},
                         {"invitation": "healthy", "file": "healthy", "correction": "unmeasured", "award": "stale"})
        self.assertEqual(out["R-AP"]["events"]["invitation"]["status"], "healthy")
        self.assertEqual(digest(out), D22)

    def test_b_changed(self):
        original = run_22()
        out = run_22(file_end="2026-12-01T09:00:00Z")
        events = out["R-BR"]["events"]
        self.assertEqual(events["invitation"], original["R-BR"]["events"]["invitation"])
        self.assertEqual((events["file"]["status"], events["file"]["rights"]), ("no-permission", "expired"))
        self.assertEqual(events["correction"]["status"], "unmeasured")
        self.assertEqual(events["award"]["status"], "stale")
        self.assertEqual(out["R-AP"], original["R-AP"])

    def test_a_replay(self):
        self.assert_replay("route-health", run_22, D22)


class TestB01_23(B01Case):
    """B01.23 An ambiguous office stays countable as unresolved with a named desk and review date."""

    def test_a_original(self):
        out = run_23()
        office = out["issues"]["I-OFF-AMB-7"]
        self.assertEqual((office["investigator"], office["next_review"], len(office["candidates"])),
                         ("desk:central-roster", "2026-12-20", 2))
        self.assertEqual((out["unresolved"], out["unassigned"], out["overdue"]), (14, [], ["I-R-GEM"]))
        self.assertEqual(digest(out), D23)

    def test_b_changed(self):
        original = run_23()
        issues = F.issues()
        next(i for i in issues if i["issue_id"] == "I-R-GEM")["investigator"] = None
        out = run_23(issues)
        self.assertEqual((out["unassigned"], out["overdue_unassigned"]), (["I-R-GEM"], ["I-R-GEM"]))
        self.assertEqual(out["unresolved"], 14)
        self.assertEqual(out["issues"]["I-OFF-AMB-7"], original["issues"]["I-OFF-AMB-7"])
        self.assertNotIn("desk:gem", out["per_investigator"])

    def test_a_replay(self):
        self.assert_replay("investigation-queue", run_23, D23)


class TestB01_24(B01Case):
    """B01.24 The dated 13-target manifest is frozen by exact membership; a state swap is refused."""

    def test_a_original(self):
        out = run_24()
        self.assertEqual(sorted(m["id"] for m in out["members"]), sorted(C.PRIORITY))
        self.assertEqual(sum(m["cohort"] == "original" for m in out["members"]), 6)
        self.assertEqual(sum(m["cohort"] == "added" for m in out["members"]), 7)
        self.assertTrue(C.may_score(out, F.priority_manifest()))
        self.assertEqual(digest(out), D24)

    def test_b_changed(self):
        ledger = self.ledger()
        frozen = run_24()
        self.assertEqual(ledger.put("priority-2026-12-01", frozen), "written")
        receipt = ledger.bytes()
        swapped = F.priority_manifest()
        next(m for m in swapped["members"] if m["id"] == "AP")["id"] = "TAMIL-NADU"
        with self.assertRaises(Rejected) as caught:
            C.freeze_priority(swapped)
        detail = caught.exception.detail
        self.assertEqual((caught.exception.reason, detail["missing"], detail["unexpected"]),
                         ("membership-mismatch", ["AP"], ["TAMIL-NADU"]))
        self.assertEqual(detail["cohorts"], {"original": 6, "added": 7})
        self.assertFalse(C.may_score(frozen, swapped))
        self.assertEqual(ledger.bytes(), receipt)

    def test_a_replay(self):
        self.assert_replay("priority-2026-12-01", run_24, D24)


class TestB01_25(B01Case):
    """B01.25 With each primary down, every priority buyer has an independent check and a dated permitted fallback."""

    def test_a_original(self):
        out = run_25()
        self.assertEqual(out["ready"], sorted(C.PRIORITY))
        self.assertEqual(out["targets"]["GEM"], {"status": "ready", "reason": None, "check": "gem:independent",
                                                 "fallback": "link", "due": "2026-12-31"})
        self.assertEqual(digest(out), D25)

    def test_b_changed(self):
        original = run_25()
        out = run_25(expire="GEM")
        self.assertEqual((out["targets"]["GEM"]["status"], out["targets"]["GEM"]["reason"]),
                         ("not-ready", "fallback-expired"))
        self.assertEqual(len(out["ready"]), 12)
        self.assertEqual(out["targets"]["AP"], original["targets"]["AP"])
        panel, targets = F.rehearsal()
        targets[0]["check"]["root"] = targets[0]["primary"]["root"]
        shared = C.rehearse_outage(panel, targets, F.OUTAGE_AT)["targets"][targets[0]["target"]]
        self.assertEqual(shared["reason"], "check-shares-primary-root")

    def test_a_replay(self):
        self.assert_replay("outage-rehearsal", run_25, D25)


class TestGroupB01_5(B01Case):
    """B01-5 Unknown departments remain in the denominator and suppress any completeness percentage."""

    def scenario(self):
        rows, verified = F.coverage_inventory()
        frozen = C.freeze_denominators("ED-XX", rows)
        observed = C.join_observations(frozen, [{"obs_id": b, "channel": "CX-" + b[3:], "ok": True} for b in verified])
        return dict(C.coverage_report(frozen, verified), totals=observed["totals"]["XX"])

    def test_group_check(self):
        out = self.scenario()
        self.assertEqual((out["measured"], out["known_at_least"], out["percent"]), (82, 100, None))
        self.assertEqual(out["unresolved"], ["BX-DEPT-UNKNOWN"])
        self.assertEqual(out["totals"]["unresolved"], 1)
        self.assert_replay("group-b01-5", self.scenario, DG5)
