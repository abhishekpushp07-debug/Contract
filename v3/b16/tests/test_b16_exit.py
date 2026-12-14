"""B16 exit (offline): one direct MahaTenders change, a MAHATRANSCO recall, a local comparison and full accounting."""
from v3.b16 import exit_check as X
from v3.b16 import fixtures as F
from v3.b16.tests.base import B16Case

DEXIT = "b00a8a60c6bf64ad3238b03787b41a2399afa80adbcdd4a13709c26e355e2c4a"
TODAY = "2026-12-14"
SAMPLE = ("7000042399", "7000042400", "7000042411")


def parts(drop_detail=False, sample=SAMPLE, expired_list=False):
    return {
        "direct": {"reference": F.ICT_REF, "route": F.ict_route(drop_detail), "tender": F.ICT_TENDER_FIELDS,
                   "corrigendum": F.corrigendum_1()},
        "utility": {"calls": F.mh10_calls(mirror=True), "sample": list(sample), "transco": F.TRANSCO_ROWS,
                    "rfx": "7000042411", "notice": F.msedcl_notice(), "channels": F.CHANNELS},
        "local": {"registers": F.local_registers(), "overview": F.overview(), "pages": F.municipal_pages(True),
                  "rural_links": F.rural_links(True), "lower_tier": F.LOWER_TIER},
        "roster": {"old": {"day": "2026-06-23", "html": F.directory_html("2026-06-23")},
                   "new": {"day": "2026-06-24", "html": F.directory_html("2026-06-24")},
                   "selector": F.selector(), "labels": F.SEARCH_LABELS, "portal_orgs": F.portal_orgs(),
                   "departments": F.DEPARTMENTS, "units": F.UNITS,
                   "org_pages": F.org_pages(expired_page=1 if expired_list else None)["navigation"]},
        "civic": {"offices": F.civic_offices(), "responses": F.civic_responses(iview=True)},
        "coverage": F.coverage_checks(), "routes": F.ROUTES, "events": F.EVENTS,
    }


def run_exit(**kwargs):
    return X.exit_check(parts(**kwargs), TODAY)


class TestExitB16(B16Case):
    """B16-exit A direct change, a utility recall and a local comparison; departments, units and routes accounted."""

    def test_exit_offline(self):
        out = run_exit()
        self.assertEqual(out["checks"], {"direct_change": True, "utility_recall": True, "local_comparison": True,
                                         "roster_differences_shown": True, "departments_accounted": True,
                                         "units_accounted": True, "routes_accounted": True})
        self.assertEqual(out["direct"]["tender_id"], F.ICT_TENDER)
        self.assertEqual(out["direct"]["fields"], {"download_close": "2026-12-11T15:00",
                                                   "submission_close": "2026-12-11T15:00",
                                                   "opening": "2026-12-14T15:00"})
        self.assertEqual((out["utility"]["recall"], out["utility"]["missed"], out["utility"]["grid"]["end"]),
                         (1.0, [], "2026-12-19T15:00"))
        self.assertEqual(out["local"], {"flags": ["corporations", "rural"], "pages": [396, 8, "reconciled"],
                                        "shared_names": {"ashti": ["Beed", "Wardha"]}, "lower_tier_unresolved": 65})
        self.assertEqual(out["unexplained"], {"versions": [], "portal_only": ["MT-ORG-090"],
                                              "departments_without_portal": 42, "units_without_portal": ["U-NHADB"]})
        self.assertEqual(out["accounting"], {
            "departments": 46, "units": 7, "portal_orgs": 6, "unresolved_routes": ["BMC K/East ward", "MyBMC"],
            "exceptions": ["EX-COUNT-CORPORATIONS", "EX-COUNT-LOWER-TIER", "EX-COUNT-RURAL",
                           "EX-ROUTE-BMC-K-EAST-WARD", "EX-ROUTE-MYBMC"]})
        self.assertEqual((out["claim"]["claim"], out["claim"]["blocking"]), ("withheld", ["blocked-route", "local-count"]))
        self.assertTrue(out["offline_pass"])
        self.assertEqual(out["rollback"]["disabled"], [])
        self.assert_replay("b16-exit", run_exit, DEXIT)

    def test_exit_missing_portal_detail_disables_only_direct_channel(self):
        out = run_exit(drop_detail=True)
        self.assertFalse(out["checks"]["direct_change"])
        self.assertEqual(out["direct"]["destination"], "unverified")
        self.assertTrue(out["checks"]["utility_recall"] and out["checks"]["local_comparison"])
        self.assertFalse(out["offline_pass"])
        self.assertEqual(out["rollback"], {"disabled": ["mahatenders-direct"],
                                           "kept": ["local-registers", "utility-mahatransco"],
                                           "gaps": [{"channel": "mahatenders-direct", "retest": "2026-12-28"}]})

    def test_exit_utility_miss_lowers_recall(self):
        out = run_exit(sample=SAMPLE + ("7000042403",))
        self.assertEqual((out["utility"]["recall"], out["utility"]["missed"]), (0.75, ["7000042403"]))
        self.assertFalse(out["checks"]["utility_recall"])
        self.assertEqual(out["rollback"]["disabled"], ["utility-mahatransco"])

    def test_exit_expired_list_is_an_owned_gap(self):
        out = run_exit(expired_list=True)
        self.assertIn("EX-PORTAL-ORGLIST", out["accounting"]["exceptions"])
        self.assertEqual(out["claim"]["blocking"], ["blocked-route", "local-count", "portal-register"])
        self.assertTrue(out["offline_pass"])
