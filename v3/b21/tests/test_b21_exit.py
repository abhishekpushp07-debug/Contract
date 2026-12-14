"""B21 exit (offline): state routes under dated rights, three official comparisons and the site rollback."""
from v3.b21 import exit_check as X
from v3.b21 import fixtures as F
from v3.b21.common import digest
from v3.b21.tests.base import B21Case

DEXIT = "ec1736bdf53be8749a9c0beb2c5806ee1f07d633290bdd3b71df874ec5bc93b6"


def run_exit(**kwargs):
    return X.exit_check(F.exit_bundle(**kwargs))


class TestExitB21(B21Case):
    """B21-exit Each state's routes verify and a hill site, an urban work and a supply invitation match evidence."""

    def test_exit_offline(self):
        out = run_exit()
        self.assertEqual(out["checks"], {"routes_verified": True, "hill_worksite": True, "urban_work": True,
                                         "public_supply": True, "site_assignments_supported": True})
        self.assertTrue(out["offline_pass"])
        self.assertEqual(out["routes"], {s: {"procurement": "verified", "local": "verified"} for s in F.STATES_AVAILABLE})
        self.assertEqual((out["hill"]["districts"], out["hill"]["town"]["district"]), (["HP-D-KULLU"], "HP-D-MANDI"))
        self.assertEqual((out["urban"], out["supply"]["type"]), ({"authority": "HR-HSVP", "city": "HR-C-GGN"}, "supply"))
        self.assertEqual((out["rollback"]["removed"], out["rollback"]["held_sources"]), ([], []))
        self.assert_replay("b21-exit", run_exit, DEXIT)

    def test_exit_routes_need_rights_and_access(self):
        original = run_exit()
        out = run_exit(withhold=("rt-hp-local",), outcomes={"rt-uk-proc": "timeout"})
        self.assertEqual(out["routes"]["HP"], {"procurement": "verified", "local": "held-rights-no_snapshot"})
        self.assertEqual(out["routes"]["UK"], {"procurement": "access-exception", "local": "verified"})
        self.assertEqual((out["routes"]["PB"], out["routes"]["HR"]), (original["routes"]["PB"], original["routes"]["HR"]))
        self.assertEqual((out["checks"]["routes_verified"], out["offline_pass"]), (False, False))
        self.assertTrue(out["checks"]["hill_worksite"])

    def test_exit_rollback_removes_unsupported_sites(self):
        original = run_exit()
        out = run_exit(town_based=True)
        self.assertEqual([(r["record"], r["basis"], r["reason"]) for r in out["rollback"]["removed"]],
                         [("SYN-HP-PKG-07", "nearby-town", "unsupported-basis"),
                          ("SYN-UK-WTR-022", "project-name", "unsupported-basis")])
        self.assertEqual(out["rollback"]["held_sources"], ["HP-PWD", "UK-JS"])
        self.assertEqual(out["rollback"]["kept"], original["rollback"]["kept"])
        self.assertEqual((out["rollback"]["input_rows"], out["rollback"]["input_digest"]),
                         (5, digest(F.site_assignments(True))))
        self.assertEqual((out["checks"]["site_assignments_supported"], out["offline_pass"]), (False, False))
        hill = {"package": "SYN-HP-PKG-07", "districts": ["HP-D-KULLU"]}
        wrong = [{"record": "SYN-HP-PKG-07", "district": "HP-D-MANDI", "basis": "chainage", "source": "HP-PWD"}]
        self.assertEqual(X.rollback(wrong, hill)["removed"][0]["reason"], "contradicts-chainage")

    def test_exit_supply_must_be_non_works(self):
        works = next(r for r in F.nonworks_invitations() if r["id"] == "SYN-HR-WRK-0002")
        out = run_exit(supply=works)
        self.assertEqual((out["supply"]["type"], out["checks"]["public_supply"], out["offline_pass"]),
                         ("works", False, False))
        self.assertTrue(out["checks"]["urban_work"])
