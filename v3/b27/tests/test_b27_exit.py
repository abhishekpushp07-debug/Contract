"""B27 exit (offline): departmental and district routes per jurisdiction; councils and new districts kept apart."""
from v3.b27 import exit_check as E
from v3.b27 import fixtures as F
from v3.b27.common import digest
from v3.b27.tests.base import B27Case

DEXIT = "24c34abc90656a6fb295cb0ae6aa8bf04b9a097f7f7348eafede0e2bf08055d4"


def run_exit(sk_district=True, undocumented=False, uncertain=False):
    return E.exit_check(F.EXIT_ROUTES, F.exit_observations(sk_district), F.WINDOW, F.EXIT_LABELS,
                        F.exit_links(undocumented, uncertain), F.EXIT_COUNCILS, F.EXIT_COUNCIL_CHECKS,
                        F.EXIT_NEW_BOARDS, F.MONTHS)


class TestExitB27(B27Case):
    """B27-exit A departmental and a district route in each jurisdiction, without inflating coverage."""

    def test_exit_offline(self):
        out = run_exit()
        self.assertEqual(out["checks"], {"department_and_district_each_state": True, "autonomous_bodies_recorded": True,
                                         "district_labels_reconciled": True, "new_districts_anchored": True,
                                         "uncertain_links_separate": True})
        self.assertTrue(out["offline_pass"])
        self.assertEqual(out["districts"], ["AR-D-NEW", "AR-D-PARENT", "AS-DC-HILL", "ML-D-EKH", "SK-GTK"])
        district_routes = [r for r in F.EXIT_ROUTES if r["kind"] == "district"]
        self.assertEqual((len(district_routes), out["district_total"]), (6, 5))
        self.assertEqual(out["states"]["SK"], {"department": True, "district": True, "districts": ["SK-GTK"]})
        self.assertEqual(out["autonomous"], {"AS-AC-HILLS": "evidenced", "ML-ADC-GH": "access-gap",
                                             "ML-ADC-JH": "evidenced", "ML-ADC-KH": "evidenced"})
        self.assertNotIn("AS-AC-HILLS", out["districts"])
        self.assertEqual(out["new_districts"], {"AR-D-NEW": {"covered_from": "2026-08",
                                                             "unknown": ["2026-06", "2026-07"]}})
        self.assert_replay("b27-exit", run_exit, DEXIT)

    def test_exit_missing_district_route_and_undocumented_label_fail(self):
        missing = run_exit(sk_district=False)
        self.assertEqual(missing["states"]["SK"], {"department": True, "district": True, "districts": ["SK-GTK"]})
        both = run_exit(sk_district=False, undocumented=True)
        self.assertEqual(both["states"]["SK"], {"department": True, "district": False, "districts": []})
        self.assertFalse(both["checks"]["department_and_district_each_state"])
        self.assertFalse(both["checks"]["district_labels_reconciled"])
        self.assertEqual(both["held"][0]["reason"], "undocumented-district-label")
        self.assertEqual(both["held"][0]["row_digest"], digest(F.exit_links(True)[5]))
        self.assertFalse(both["offline_pass"])

    def test_exit_rollback_keeps_uncertain_links_apart(self):
        original = run_exit()
        out = run_exit(uncertain=True)
        self.assertEqual(out["uncertain_district_links"], [{"route": "AR-R-DB-NEW-2", "label": "New District"}])
        self.assertEqual({k: v for k, v in out.items() if k != "uncertain_district_links"},
                         {k: v for k, v in original.items() if k != "uncertain_district_links"})
