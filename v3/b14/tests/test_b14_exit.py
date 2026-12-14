"""B14 exit (offline): direct MP Tenders chain, Birsinghpur term change, MPPHSCL reconciliation and full accounting."""
from v3.b14 import exit_check as X
from v3.b14 import fixtures as F
from v3.b14 import sectors as S
from v3.b14.tests.base import B14Case

DEXIT = "5d456099236ca1be4c9744f153888b596e46aa1a9e2bae7ea0d88bca1080a4d3"


def run_exit(expired=False, fields=("closing", "19(i)")):
    chain = {"org_page": F.org_pages(expired)["view"], "organisation": "Finance Department",
             "notices": F.rfp_notices(), "listing": F.rfp_listing(), "notice": "MP09-SYN-01",
             "loc_view": F.loc_view()}
    term = {"eoi": F.EOI, "correction": F.correction(), "fields": list(fields), "probe": "2026-06-20T11:00"}
    health = {"sections": F.mp05_sections(), "dates": F.mp05_dates(), "signed": F.SIGNED, "now": F.NOW}
    account = {"departments": S.inventory_departments(F.panels())["departments"],
               "observations": F.link_observations(), "routes": F.ROUTES, "portal_orgs": F.portal_orgs(),
               "aliases": F.ALIASES, "attachments": F.ATTACHMENT_STATES, "owners": F.OWNERS,
               "registers": F.LOCAL_REGISTERS, "local_orders": F.local_orders(), "as_of": F.AS_OF}
    return X.exit_check(chain, term, health, account, "2026-12-14")


class TestExitB14(B14Case):
    """B14-exit A direct chain, a separate term change and a reconciled health case; every department is accounted."""

    def test_exit_offline(self):
        out = run_exit()
        self.assertEqual(out["checks"], {"direct_chain": True, "term_change": True, "health_reconciled": True,
                                         "departments_accounted": True, "units_accounted": True,
                                         "routes_owned": True})
        self.assertEqual(out["chain"], {"tender_id": "2026_FIN_412345_1", "roster_state": "listed"})
        self.assertEqual(out["term"]["fields"], ["closing", "clause 19(i)"])
        self.assertEqual(out["health"], {"T-957": "open", "T-958": "open", "T-959": "open"})
        self.assertEqual(out["accounting"], {
            "departments": 47, "flagged_departments": 5, "units": 9, "units_missing_parent": ["COL-NEW", "JP-BRS"],
            "route_gaps": ["aviation", "energy"],
            "exceptions": {"route-gap": 2, "unmatched-department": 3, "unmatched-local-unit": 2,
                           "unresolved-attachment": 1}})
        self.assertTrue(out["offline_pass"])
        self.assertEqual(out["rollback"]["disabled"], [])
        self.assert_replay("b14-exit", run_exit, DEXIT)

    def test_exit_expired_view_disables_only_that_channel(self):
        out = run_exit(expired=True)
        self.assertFalse(out["checks"]["direct_chain"])
        self.assertEqual(out["chain"]["roster_state"], "stale-session")
        self.assertTrue(out["checks"]["term_change"] and out["checks"]["health_reconciled"])
        self.assertFalse(out["offline_pass"])
        self.assertEqual(out["rollback"], {"disabled": ["mp-tenders-org"], "kept": ["mp05-health", "mp07-correction"],
                                           "gaps": [{"channel": "mp-tenders-org", "retest": "2026-12-28"}]})

    def test_exit_partial_term_change_fails(self):
        out = run_exit(fields=("closing",))
        self.assertFalse(out["checks"]["term_change"])
        self.assertEqual(out["term"], {"fields": "partial-event", "probe": None})
        self.assertEqual(out["rollback"]["disabled"], ["mp07-correction"])
        self.assertFalse(out["offline_pass"])
