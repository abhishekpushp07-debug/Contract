"""B18 exit (offline): a direct KPPP chain, repeat-event deduplication, a college and district check, unresolved
Kannada names, and every department, delegated unit and unresolved route accounted for."""
import tempfile
from pathlib import Path

from v3.b18 import exit_check as X
from v3.b18 import fixtures as F
from v3.b18.common import Ledger
from v3.b18.tests.base import B18Case

DEXIT = "943c9809c7dc4990301728f192a876b4d410c579bc91cb1f1c6b268506966478"
TODAY = "2026-12-14"


def parts(shell=False, resolutions=None, police_to_ballari=False):
    current, archive = F.vjn_lists()
    return {
        "kppp": {"response": F.kppp_response(shell=shell), "windows": F.windows(), "links": F.UD_TENDER_LINKS,
                 "observations": F.link_observations(), "current_rows": F.CURRENT_ROWS,
                 "notices": F.submission_notices(), "portal_index": F.PORTAL_INDEX},
        "dedup": {"documents": F.kptcl_documents(), "original": F.KPTCL_ORIGINAL, "ref": F.KPTCL_REF},
        "college": {"pdf": F.vtu_pdf(), "listing": F.VTU_LISTING, "schedule": F.vtu_schedule(),
                    "calls": F.call_notices()},
        "district": {"routes": F.district_routes(police_to_ballari), "observations": F.district_notices(),
                     "offices": F.BRANCH_OFFICE, "current": current, "archive": archive,
                     "as_of": "2026-12-01T10:00+05:30"},
        "roster": {"en_html": F.menu_html("en"), "kn_html": F.menu_html("kn"), "en_links": F.english_links(),
                   "kn_links": F.kannada_links(), "candidates": F.PLACEHOLDER_CANDIDATES,
                   "issuers": F.DESTINATION_ISSUERS, "imported": F.imported_tabs(), "evidence": F.coverage_evidence(),
                   "resolutions": resolutions or {}, "gem_notices": F.escom_notices(), "gem_register": F.GEM_REGISTER,
                   "suppliers": F.SUPPLIER_NAMES, "results": F.result_pages(), "control": F.POSITIVE_CONTROL},
    }


def run_exit(**kwargs):
    with tempfile.TemporaryDirectory() as tmp:
        return X.exit_check(parts(**kwargs), TODAY, Ledger(Path(tmp) / "alerts.jsonl"))


class TestExitB18(B18Case):
    """B18-exit Direct KPPP chain, one alert for a repeated deadline, college and district checks, owned gaps."""

    def test_exit_offline(self):
        out = run_exit()
        self.assertEqual(out["checks"], {"direct_kppp_chain": True, "repeat_event_dedup": True, "college_check": True,
                                         "district_check": True, "unresolved_kannada_names_shown": True,
                                         "departments_accounted": True, "units_accounted": True,
                                         "routes_accounted": True})
        self.assertEqual(out["kppp"], {"search": "verified-rendered", "windows": 35, "joined": ["UD-L1", "UD-L4"],
                                       "vtu_detail": "55120", "unavailable": ["UD-L3"]})
        self.assertEqual(out["dedup"], {"alerts": ["2024-06-15T16:00+05:30"], "restated": [4],
                                        "replay_writes": ["duplicate"]})
        self.assertEqual(out["college"], {"reference": "T-752", "call": 3, "campus": "Kalaburgi",
                                          "deadline": "2026-12-10T14:30+05:30", "round": "VTU:T-752:call-3",
                                          "unresolved_calls": [1]})
        self.assertEqual((out["district"]["via"], out["district"]["routes"], out["district"]["unverified_routes"]),
                         ("own-board", 93, []))
        self.assertEqual(out["accounting"], {
            "departments": 40, "units": 448, "unit_gaps": [F.KN_ONLY_UNIT["url"]], "unresolved_routes": 25,
            "exceptions": 27, "exception_kinds": {"blank-link": 22, "empty-department": 1,
                                                  "unavailable-legacy-link": 1, "fetch-failure": 1,
                                                  "missing-archive": 1, "unresolved-kannada-name": 1}})
        self.assertEqual(out["claim"], {"complete_roster": False,
                                        "blocking": ["kannada-only:" + F.KN_ONLY_UNIT["url"]]})
        self.assertTrue(out["offline_pass"])
        self.assertEqual(out["rollback"]["disabled"], [])
        self.assert_replay("b18-exit", run_exit, DEXIT)

    def test_exit_shell_disables_only_the_kppp_channel(self):
        out = run_exit(shell=True)
        self.assertFalse(out["checks"]["direct_kppp_chain"])
        self.assertEqual(out["kppp"]["search"], "unverified")
        self.assertTrue(all(v for k, v in out["checks"].items() if k != "direct_kppp_chain"))
        self.assertFalse(out["offline_pass"])
        self.assertEqual(out["rollback"], {"disabled": ["kppp-direct"],
                                           "kept": ["alerts-dedup", "college-vtu", "district-vijayanagara"],
                                           "gaps": [{"channel": "kppp-direct", "retest": "2026-12-28"}]})

    def test_exit_unverified_branch_is_an_owned_route_gap(self):
        out = run_exit(police_to_ballari=True)
        self.assertTrue(out["checks"]["district_check"] and out["checks"]["routes_accounted"])
        self.assertEqual(out["district"]["unverified_routes"], ["Vijayanagara|police"])
        self.assertEqual((out["accounting"]["unresolved_routes"], out["accounting"]["exception_kinds"]["unverified-route"]),
                         (26, 1))

    def test_exit_resolved_kannada_name_completes_roster(self):
        out = run_exit(resolutions=F.KN_RESOLUTION)
        self.assertEqual((out["claim"]["complete_roster"], out["accounting"]["unit_gaps"]), (True, []))
        self.assertNotIn("unresolved-kannada-name", out["accounting"]["exception_kinds"])
        self.assertTrue(out["checks"]["units_accounted"])
