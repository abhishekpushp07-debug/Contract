"""B14 group 5 (MP omissions): A, B and A-prime runs on synthetic link audits, dates, dashboards and archives."""
from v3.b14 import fixtures as F
from v3.b14 import mptenders as M
from v3.b14 import omissions as O
from v3.b14 import sectors as S
from v3.b14.common import digest
from v3.b14.tests.base import B14Case

D21 = "83bd457004cd697bc016b473825262c133da7834b52082ca41b56747adf5f57c"
D22 = "ac165456f5912c104e426fd1458cf99106fc99aabfcae76080c268049dce06a2"
D23 = "a6c92bb6f9077b1b5387bec823006c80787fda89d9399c6cae69afd61b3592d8"
D24 = "024262df15af0df40d67bdf1f023425899323591ff54844589ff03c8393a9783"
D25 = "a236f5e2d0ac9674cdc3db9824693ed8a0851334c6007b647f349f10fc3bc409"
DG5 = "a4ea7a3ccac2a53b0f0cfebc490405c1b8a7f9e94a26c3768295151f1ded63ef"
DEPTS = S.inventory_departments(F.panels())["departments"]


def run_21(errors=("energy",)):
    return O.audit_links(DEPTS, F.link_observations(error_codes=errors))


def run_22(opening_only=False):
    return O.active_status(F.mp05_dates(opening_only), F.SIGNED, F.NOW)


def run_23(with_cancelled=False, breakdown=True):
    return O.compare_dashboard(F.dashboard(with_cancelled, breakdown), F.captured_ids(), ["active"])


def run_24(gap_month=False, samples=None):
    return O.archive_coverage(samples or F.archive_samples(gap_month))


def roster_source(expired=True):
    """B14.25 The MP Tenders roster register from the B14-2 refresh controls: clean a week ago, then the 200 screen."""
    empty = {"organisations": {}, "verified_at": None, "gaps": []}
    first = M.refresh_roster(empty, M.read_org_table(F.org_pages()["view"]), "2026-12-07T10:00")
    second = M.refresh_roster(first, M.read_org_table(F.org_pages(expired)["view"]), "2026-12-14T10:00")
    return {"id": "mp-tenders-org-roster", "verified_at": second["verified_at"], "gaps": second["gaps"],
            "period_end": "2026-12-14"}


def run_25(extra_buyer=False, owners=None, expired=True):
    audit = O.audit_links(DEPTS, F.link_observations())
    return O.exceptions(DEPTS, F.ROUTES, F.portal_orgs(extra_buyer), F.ALIASES, audit, F.ATTACHMENT_STATES,
                        owners or F.OWNERS, "2026-12-14", stale=[roster_source(expired)])


def run_g5(fixed=()):
    return O.route_gaps(DEPTS, F.link_observations(fixed=fixed), F.ROUTES, F.portal_orgs(), F.ALIASES,
                        F.ATTACHMENT_STATES, F.OWNERS, "2026-12-14")


class TestB14_21(B14Case):
    """B14.21 The energy link landing on /Errors fails despite HTTP 200; final URL and title are logged per link."""

    def test_a_original(self):
        out = run_21()
        self.assertEqual(out["links"]["energy"], {"final_url": "https://mp-portal.invalid/Errors", "title": "Error",
                                                  "status": 200, "verdict": "error-destination"})
        self.assertEqual(out["counts"], {"error-destination": 1, "missing-content": 1, "ok": 45})
        self.assertEqual(out["failed"], ["aviation", "energy"])
        self.assertEqual(digest(out), D21)

    def test_b_changed(self):
        original = run_21()
        out = run_21(errors=("energy", "tourism"))
        self.assertEqual((out["links"]["tourism"]["status"], out["links"]["tourism"]["verdict"]),
                         (200, "error-destination"))
        self.assertEqual(out["failed"], ["aviation", "energy", "tourism"])
        self.assertEqual(out["links"]["energy"], original["links"]["energy"])
        self.assertEqual({k: v for k, v in out["links"].items() if k != "tourism"},
                         {k: v for k, v in original["links"].items() if k != "tourism"})
        unseen = O.audit_links(DEPTS, {})
        self.assertEqual(unseen["counts"], {"unobserved": 47})
        label = DEPTS["tourism"]["label"]
        quiet = dict(F.link_observations(), **{DEPTS["tourism"]["href"]: {
            "final_url": F.PORTAL + "/Errors", "status": 200, "title": label, "body": label + " (synthetic page)"}})
        redirected = O.audit_links(DEPTS, quiet)
        self.assertEqual(redirected["links"]["tourism"]["verdict"], "error-destination")
        self.assertIn("tourism", redirected["failed"])

    def test_a_replay(self):
        again = self.assert_replay("b14-21", run_21, D21)
        self.assertEqual(again["links"]["energy"]["verdict"], "error-destination")


class TestB14_22(B14Case):
    """B14.22 An MPPHSCL opening date neither fills the submission deadline nor proves a bid is open."""

    def test_a_original(self):
        out = run_22()
        self.assertEqual({t: v["state"] for t, v in out.items()},
                         {"T-955": "cancelled", "T-957": "open", "T-958": "open", "T-959": "open"})
        self.assertEqual((out["T-959"]["submission"], out["T-959"]["cutoff_source"]), ("2026-12-28T17:00", "signed"))
        self.assertEqual(out["T-958"]["submission"], "2026-12-18T17:00")
        self.assertEqual(digest(out), D22)

    def test_b_changed(self):
        original = run_22()
        out = run_22(opening_only=True)
        self.assertEqual(out["T-958"], {"section": "Active Tenders", "submission": None, "opening": "2026-12-19T11:00",
                                        "cutoff_source": None, "state": "unknown"})
        for t in ("T-955", "T-957", "T-959"):
            self.assertEqual(out[t], original[t])

    def test_a_replay(self):
        again = self.assert_replay("b14-22", run_22, D22)
        self.assertEqual(again["T-958"]["state"], "open")


class TestB14_23(B14Case):
    """B14.23 Time window, stage and exclusions are documented before a dashboard difference is accepted as a miss."""

    def test_a_original(self):
        out = run_23()
        self.assertEqual(out["window"], {"at": "2026-12-14T09:00", "from": "2026-12-01", "to": "2026-12-14",
                                         "stages": ["active"]})
        self.assertEqual((out["comparable"], out["captured"], out["accepted_misses"], out["surplus"]), (12, 11, 1, 0))
        self.assertEqual(out["exclusions"], [{"id": "2026_SYN_500003_1", "reason": "duplicate"},
                                             {"id": "2026_SYN_500090_1", "reason": "outside-period"},
                                             {"id": "2026_SYN_500091_1", "reason": "stage-not-compared"}])
        self.assertEqual(digest(out), D23)

    def test_b_changed(self):
        original = run_23()
        out = run_23(with_cancelled=True)
        self.assertEqual((out["dashboard_count"], out["comparable"], out["accepted_misses"]), (14, 12, 1))
        self.assertEqual(out["dashboard_exclusions"], [{"stage": "cancelled", "count": 2,
                                                        "reason": "stage-not-captured"}])
        self.assertEqual(out["exclusions"], original["exclusions"])
        opaque = run_23(with_cancelled=True, breakdown=False)
        self.assertEqual((opaque["verdict"], opaque["accepted_misses"]), ("not-comparable", None))
        err = self.rejected(O.compare_dashboard, dict(F.dashboard(), period=None), F.captured_ids(), ["active"])
        self.assertEqual((err.reason, err.detail), ("undocumented-filters", {"missing": ["period"]}))

    def test_a_replay(self):
        again = self.assert_replay("b14-23", run_23, D23)
        self.assertEqual(again["accepted_misses"], 1)


class TestB14_24(B14Case):
    """B14.24 A district beyond Bhopal and a municipal buyer are sampled; missing months differ from verified empty."""

    def test_a_original(self):
        out = run_24()
        self.assertEqual(out["Jabalpur district"], {"kind": "district", "listed": ["2026-08", "2026-09"],
                                                    "verified_empty": ["2026-10"], "missing": []})
        self.assertEqual(out["Indore Municipal Corporation"]["missing"],
                         [{"period": "2026-09", "reason": "unvalidated-page"}])
        self.assertEqual(digest(out), D24)

    def test_b_changed(self):
        original = run_24()
        out = run_24(gap_month=True)
        self.assertEqual(out["Jabalpur district"], {"kind": "district", "listed": ["2026-08"],
                                                    "verified_empty": ["2026-10"],
                                                    "missing": [{"period": "2026-09", "reason": "http-503"}]})
        self.assertEqual(out["Indore Municipal Corporation"], original["Indore Municipal Corporation"])
        self.assertEqual(out["Bhopal district"], original["Bhopal district"])
        home_only = [s for s in F.archive_samples() if s["name"] in ("Bhopal", "Indore")]
        err = self.rejected(run_24, samples=home_only)
        self.assertEqual((err.reason, err.detail), ("sample-incomplete", {"missing": ["district"]}))

    def test_a_replay(self):
        again = self.assert_replay("b14-24", run_24, D24)
        self.assertEqual(again["Jabalpur district"]["missing"], [])


class TestB14_25(B14Case):
    """B14.25 Every unmatched department, portal-only buyer, failed route and loose file gets an owner and retest."""

    def test_a_original(self):
        out = run_25()
        self.assertEqual(out["counts"], {"route-gap": 2, "stale-source": 1, "unmatched-department": 3,
                                         "unresolved-attachment": 1})
        stale = [e for e in out["exceptions"] if e["kind"] == "stale-source"]
        self.assertEqual(stale, [{"kind": "stale-source", "id": "mp-tenders-org-roster",
                                  "note": "verified 2026-12-07; stale-session", "owner": "mp-source-owner",
                                  "state": "open", "retest": "2026-12-28"}])
        clean = run_25(expired=False)
        self.assertEqual([e for e in clean["exceptions"] if e["kind"] == "stale-source"], [])
        self.assertEqual(out["exceptions"][0], {"kind": "unmatched-department", "id": "gas",
                                                "note": "भोपाल गैस त्रासदी राहत एवं पुनर्वास विभाग",
                                                "owner": "mp-roster-owner", "state": "open", "retest": "2026-12-28"})
        self.assertTrue(all(e["owner"] and e["retest"] == "2026-12-28" for e in out["exceptions"]))
        self.assertEqual(digest(out), D25)

    def test_b_changed(self):
        original = run_25()
        out = run_25(extra_buyer=True)
        added = [e for e in out["exceptions"] if e not in original["exceptions"]]
        self.assertEqual(added, [{"kind": "portal-only-buyer", "id": "SYN State Skill Mission Board",
                                  "note": "SYN State Skill Mission Board", "owner": "mp-roster-owner",
                                  "state": "open", "retest": "2026-12-28"}])
        self.assertEqual(len(out["exceptions"]), len(original["exceptions"]) + 1)
        owners = {k: v for k, v in F.OWNERS.items() if k != "portal-only-buyer"}
        err = self.rejected(run_25, extra_buyer=True, owners=owners)
        self.assertEqual((err.reason, err.detail["kind"]), ("no-owner", "portal-only-buyer"))

    def test_a_replay(self):
        again = self.assert_replay("b14-25", run_25, D25)
        self.assertEqual(len(again["exceptions"]), 7)


class TestGroupB14_5(B14Case):
    """B14-5 The broken energy link becomes a named, owned, open route gap with a retest date."""

    def test_group_scenario(self):
        out = run_g5()
        energy = [g for g in out["gaps"] if g["id"] == "energy"]
        self.assertEqual(energy, [{"kind": "route-gap", "id": "energy", "note": "ऊर्जा विभाग: error-destination",
                                   "owner": "mp-route-owner", "state": "open", "retest": "2026-12-28"}])
        self.assertEqual(out["audit_counts"]["error-destination"], 1)
        fixed = run_g5(fixed=("energy",))
        self.assertEqual([g["id"] for g in fixed["gaps"]], ["aviation"])
        self.assertEqual(fixed["counts"]["unmatched-department"], out["counts"]["unmatched-department"])
        self.assert_replay("b14-g5", run_g5, DG5)
