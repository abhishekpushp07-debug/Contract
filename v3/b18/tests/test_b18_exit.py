"""B18 exit (offline) on synthetic parts: each gate passes on the base fixture and fails, or is counted, on its own
broken variant, with rollback limited to the channel that failed."""
import tempfile
from pathlib import Path

from v3.b18 import exit_check as X
from v3.b18 import fixtures as F
from v3.b18.common import Ledger
from v3.b18.tests.base import B18Case

DEXIT = "83d189bcc4b831580afc5a1f68f59714be97cd0afafa1a4493d8aa77f166c485"
TODAY = "2026-12-14"


def parts(shell=False, resolutions=None, police_to_ballari=False, unchecked=()):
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
                   "checked": F.route_checks(unchecked),
                   "resolutions": resolutions or {}, "gem_notices": F.escom_notices(), "gem_register": F.GEM_REGISTER,
                   "suppliers": F.SUPPLIER_NAMES, "results": F.result_pages(), "control": F.POSITIVE_CONTROL},
    }


def run_exit(edit=None, **kwargs):
    p = parts(**kwargs)
    if edit:
        edit(p)
    with tempfile.TemporaryDirectory() as tmp:
        return X.exit_check(p, TODAY, Ledger(Path(tmp) / "alerts.jsonl"))


def _different_fourth_deadline(p):
    docs = F.kptcl_documents()
    docs[1]["pages"] = [page.replace("15-06-2024 16:00", "22-06-2024 16:00") for page in docs[1]["pages"]]
    p["dedup"]["documents"] = docs


def _letterhead_campus(p):
    p["college"]["pdf"] = F.vtu_pdf("Belagavi")


def _no_own_board(p):
    p["district"]["routes"] = [r for r in F.district_routes() if r["source"] != "own-board"]


def _transposed_gem(p):
    p["roster"]["gem_notices"] = F.escom_notices(transpose=True)


def _colliding_result_name(p):
    p["roster"]["results"] = dict(F.result_pages(), **{"raichur-CURRENT": {"status": 503, "html": ""}})


class TestExitB18(B18Case):
    """B18-exit Every gate is exercised both ways; only the failing channel is rolled back with a retest date."""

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
        ids = out["accounting"].pop("exception_ids")
        self.assertEqual(out["accounting"], {
            "departments": 40, "units": 448, "unit_gaps": [F.KN_ONLY_UNIT["url"]], "unresolved_routes": 25,
            "exceptions": 27, "exception_kinds": {"blank-link": 22, "empty-department": 1,
                                                  "unavailable-legacy-link": 1, "fetch-failure": 1,
                                                  "missing-archive": 1, "unresolved-kannada-name": 1}})
        self.assertEqual((len(ids), len(set(ids)), ids[22:]),
                         (27, 27, ["EX-EMPTY-DEPT348", "EX-LEGACY-UD-L3", "EX-RESULT-RAICHUR-CURRENT",
                                   "EX-RESULT-GADAG-ARCHIVE", "EX-KN-ONLY-KN-UNIT"]))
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

    def assert_only_channel_down(self, out, gate, channel):
        self.assertFalse(out["checks"][gate])
        self.assertTrue(all(v for k, v in out["checks"].items() if k != gate))
        self.assertFalse(out["offline_pass"])
        self.assertEqual(out["rollback"]["disabled"], [channel])
        self.assertEqual(out["rollback"]["gaps"], [{"channel": channel, "retest": "2026-12-28"}])
        self.assertNotIn(channel, out["rollback"]["kept"])
        self.assertEqual(len(out["rollback"]["kept"]), 3)

    def test_exit_changed_fourth_deadline_fails_only_dedup(self):
        out = run_exit(edit=_different_fourth_deadline)
        self.assert_only_channel_down(out, "repeat_event_dedup", "alerts-dedup")
        self.assertEqual(out["dedup"], {"alerts": ["2024-06-15T16:00+05:30", "2024-06-22T16:00+05:30"],
                                        "restated": [], "replay_writes": ["duplicate", "duplicate"]})

    def test_exit_letterhead_campus_fails_only_college(self):
        out = run_exit(edit=_letterhead_campus)
        self.assert_only_channel_down(out, "college_check", "college-vtu")
        self.assertEqual((out["college"]["campus"], out["college"]["round"]), ("Belagavi", "VTU:T-752:call-3"))

    def test_exit_missing_own_board_fails_only_district(self):
        out = run_exit(edit=_no_own_board)
        self.assert_only_channel_down(out, "district_check", "district-vijayanagara")
        self.assertEqual((out["district"]["via"], out["district"]["unverified_routes"]), (None, ["Vijayanagara|office"]))
        self.assertEqual(out["accounting"]["unresolved_routes"], 26)

    def test_exit_unresolved_gem_id_is_an_owned_route_gap(self):
        out = run_exit(edit=_transposed_gem)
        self.assertTrue(out["offline_pass"] and out["checks"]["routes_accounted"])
        self.assertIn("EX-GEM-4901573", out["accounting"]["exception_ids"])
        self.assertEqual((out["accounting"]["unresolved_routes"], out["accounting"]["exception_kinds"]["unresolved-gem-id"]),
                         (26, 1))

    def test_exit_unchecked_department_route_is_an_owned_route_gap(self):
        out = run_exit(unchecked=(F.SMART_CITY_URL,))
        self.assertTrue(out["offline_pass"] and out["checks"]["routes_accounted"])
        self.assertIn("EX-UNCHECKED-DEPT343-SMARTCITY", out["accounting"]["exception_ids"])
        self.assertEqual((out["accounting"]["unresolved_routes"], out["accounting"]["exception_kinds"]["unchecked-route"]),
                         (26, 1))

    def test_exit_colliding_exception_ids_fail_route_accounting(self):
        out = run_exit(edit=_colliding_result_name)
        self.assertFalse(out["checks"]["routes_accounted"])
        self.assertFalse(out["offline_pass"])
        self.assertEqual(out["accounting"]["exception_ids"].count("EX-RESULT-RAICHUR-CURRENT"), 2)
        self.assertEqual(out["rollback"]["disabled"], [])
