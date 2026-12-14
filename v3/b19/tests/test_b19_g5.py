"""B19 group 5 (West Bengal omissions): A, B and A-prime runs on synthetic registers, captures, samples and routes."""
from v3.b19 import departments as D
from v3.b19 import fixtures as F
from v3.b19 import omissions as O
from v3.b19.common import Ledger, digest
from v3.b19.tests.base import B19Case

D21 = "6cc5bc3f43766115bdb9cbe7db9540928e8fd0f4d0d7a19505c6fc1d2329a82c"
D22 = "35afcf6fcadc3ba2c1175968368c70f5a0a7ba85ee2ac559a8841d4e4878bc6b"
D23 = "8adbeb1fdddf39d451466279c69d3bf25fc916872b8b2716baf54ebe13df1899"
D24 = "2307546525f11dca8b58e27c7674d092b31926609218d35f3ed14457c20fcf6f"
D25 = "8bb4dd66880b4038d1c4f5b2c6be7bfb254047baee781583376396b6b46389d0"
DG5 = "ade99e988012296c4828c79eaeaf6ee13a539f3fc5f97a0389067592a71be75e"


def run_21(drop_department=None):
    return O.coverage_audit(F.DEPARTMENTS, F.portal_buyers(), F.district_link_rows(), F.route_checks(drop_department))


def run_22(html_as_pdf=False, repeat_page=False):
    return O.diagnose(F.capture(html_as_pdf, repeat_page), F.HISTORY)


def run_23(duplicate=False):
    return O.sample_audit(F.SAMPLE, F.collected(duplicate))


def run_24(second_link=False):
    return O.office_register(F.OFFICES, F.office_links(second_link))


def run_25(homepage=False):
    return O.coverage_exceptions(F.EXCEPTION_ROUTES, F.attempts(homepage))


def run_g5(duplicate=None):
    snap = D.import_directory(F.directory_html(), F.OBSERVED_ON, F.DIRECTORY_URL)
    report = D.compare_filter(snap, F.filter_html(duplicate))
    deps = {p["id"]: p["label"] for p in snap["pairs"]}
    routes = D.route_register(deps, F.route_evidence() + D.filter_entries(report), F.REVIEWER, "2026-12-21")
    sources = {"filter": set(report["matched_ids"]), "routes": set(routes["rows"]), "coverage": set(run_21()["rows"])}
    return O.hold_missing(sorted(deps), sources)


class TestB19_21(B19Case):
    """B19.21 Departments, portal buyers, district links and verified routes are counted apart; untested ones flagged."""

    def test_a_original(self):
        out = run_21()
        self.assertEqual(out["counts"], {"departments": 54, "tested_departments": 51, "portal_buyers": 55,
                                         "district_links": 23, "route_ids": 51, "verified_routes": 50})
        self.assertEqual(out["untested"], [F.ID["Judicial"], F.ID["Law"], F.ID["Parliamentary Affairs"]])
        self.assertIn({"department": F.UDMA, "flag": "failed", "buyers": 1}, out["flags"])
        self.assertEqual(out["rows"][F.IRRIGATION], {"state": "verified", "checks": ["CHK-123"], "buyers": 3})
        self.assertEqual(digest(out), D21)

    def test_b_changed(self):
        original = run_21()
        out = run_21(drop_department=F.IRRIGATION)
        self.assertEqual(out["rows"][F.IRRIGATION], {"state": "untested", "checks": [], "buyers": 3})
        self.assertIn({"department": F.IRRIGATION, "flag": "untested", "buyers": 3}, out["flags"])
        self.assertEqual(out["counts"], dict(original["counts"], tested_departments=50, route_ids=50, verified_routes=49))
        self.assertEqual(out["counts"]["portal_buyers"], 55)  # its three buyers are still counted, just untested
        self.assertEqual({k: v for k, v in out["rows"].items() if k != F.IRRIGATION},
                         {k: v for k, v in original["rows"].items() if k != F.IRRIGATION})

    def test_a_replay(self):
        again = self.assert_replay("b19-21", run_21, D21)
        self.assertEqual(again["counts"]["verified_routes"], 50)


class TestB19_22(B19Case):
    """B19.22 An old footer, a broken PDF or a repeated page raises a diagnostic and never deletes earlier notices."""

    def test_a_original(self):
        out = run_22()
        self.assertEqual([(d["diagnostic"], d["page"]) for d in out["diagnostics"]],
                         [("footer-older-than-rows", 1), ("footer-older-than-rows", 2)])
        self.assertEqual({k: v["valid"] for k, v in out["files"].items()}, {"p1-01.pdf": True, "p1-02.pdf": True})
        self.assertEqual([h["notice"] for h in out["history"]],
                         ["SB/1/2026/001", "SB/0/2026/990", "SB/1/2026/002", "SB/2/2026/021"])
        self.assertEqual(out["deleted"], [])
        repeated = run_22(repeat_page=True)
        self.assertIn({"diagnostic": "repeated-page", "pages": [1, 2]}, repeated["diagnostics"])
        self.assertEqual([h["notice"] for h in repeated["history"][:2]], ["SB/1/2026/001", "SB/0/2026/990"])
        self.assertEqual(digest(out), D22)

    def test_b_changed(self):
        original = run_22()
        out = run_22(html_as_pdf=True)
        self.assertEqual(out["diagnostics"], original["diagnostics"] + [
            {"diagnostic": "broken-pdf", "file": "p1-02.pdf", "looks_like": "html"}])
        self.assertFalse(out["files"]["p1-02.pdf"]["valid"])
        self.assertEqual(out["files"]["p1-01.pdf"], original["files"]["p1-01.pdf"])
        self.assertEqual((out["history"], out["deleted"]), (original["history"], []))

    def test_a_replay(self):
        again = self.assert_replay("b19-22", run_22, D22)
        self.assertEqual(len(again["history"]), 4)


class TestB19_23(B19Case):
    """B19.23 Misses and duplicates are measured apart for state, utility and district items, amended bids included."""

    def test_a_original(self):
        out = run_23()
        self.assertEqual(out["frozen"], digest(F.SAMPLE))
        self.assertEqual({k: (v["sampled"], v["matched_once"], v["misses"], v["duplicates"], v["amended_in_sample"])
                          for k, v in out["by_type"].items()},
                         {"state": (3, 3, [], [], 0), "utility": (3, 3, [], [], 1),
                          "district": (3, 2, [["214/GGP/2026", "v1"]], [], 0)})
        self.assertEqual(digest(out), D23)

    def test_b_changed(self):
        original = run_23()
        out = run_23(duplicate=True)
        util = out["by_type"]["utility"]
        self.assertEqual((util["matched_once"], util["misses"]), (2, []))
        self.assertEqual(util["duplicates"], [{"item": ["WBSEDCL/KKD/644", "v2"],
                                               "urls": [F.BULLETIN + "/n/kkd-644-corrigendum",
                                                        F.UTILITY_URL + "ext-691.pdf"]}])
        self.assertEqual(out["frozen"], original["frozen"])
        for kind in ("state", "district"):
            self.assertEqual(out["by_type"][kind], original["by_type"][kind])

    def test_a_replay(self):
        again = self.assert_replay("b19-23", run_23, D23)
        self.assertEqual(again["by_type"]["utility"]["duplicates"], [])


class TestB19_24(B19Case):
    """B19.24 Two links to one urban development site keep one authority; old labels stay with their dates."""

    def test_a_original(self):
        out = run_24()
        self.assertEqual((out["count"], out["unresolved"]), (3, []))
        self.assertEqual(out["shared_domains"], {"wbportal.invalid": ["AUTH-TOURISM", "AUTH-TRANSPORT"]})
        self.assertEqual(out["authorities"]["AUTH-UDMA"]["urls"], ["https://udma.invalid/"])
        self.assertEqual(digest(out), D24)

    def test_b_changed(self):
        original = run_24()
        out = run_24(second_link=True)
        udma = out["authorities"]["AUTH-UDMA"]
        self.assertEqual((out["count"], sorted(out["authorities"])), (3, ["AUTH-TOURISM", "AUTH-TRANSPORT", "AUTH-UDMA"]))
        self.assertEqual(udma["urls"], ["https://udma.invalid/", "https://udma.invalid/index.php"])
        self.assertIn({"label": "Urban Development Department (synthetic former name)", "to": "2018-06-30"},
                      udma["labels_seen"])
        self.assertEqual(udma["labels"], original["authorities"]["AUTH-UDMA"]["labels"])
        self.assertEqual({k: v for k, v in out["authorities"].items() if k != "AUTH-UDMA"},
                         {k: v for k, v in original["authorities"].items() if k != "AUTH-UDMA"})

    def test_a_replay(self):
        again = self.assert_replay("b19-24", run_24, D24)
        self.assertEqual(again["count"], 3)


class TestB19_25(B19Case):
    """B19.25 A blocked route shows last success, scope, owner and next check; a homepage success cannot close it."""

    def test_a_original(self):
        out = run_25()
        files = out["RT-WBSEDCL-FILES"]
        self.assertEqual((files["state"], files["last_success"], files["latest_attempt"], files["owner"],
                          files["next_verification"], files["tender_count"], files["tender_count_reason"]),
                         ("open", "2026-11-20", {"operation": "file", "at": "2026-12-08", "ok": False},
                          F.COVERAGE_OWNER, "2026-12-15", None, "access-failure-is-not-zero"))
        self.assertEqual(files["scope"], "WBSEDCL division NIT and corrigendum files")
        archive = out["RT-BIRBHUM-ARCHIVE"]
        self.assertEqual((archive["state"], archive["closing_evidence"]),
                         ("closed", {"operation": "archive-page", "at": "2026-12-09"}))
        self.assertEqual(digest(out), D25)

    def test_b_changed(self):
        original = run_25()
        out = run_25(homepage=True)
        files = out["RT-WBSEDCL-FILES"]
        self.assertEqual((files["state"], files["closing_evidence"], files["last_success"], files["tender_count"]),
                         ("open", None, "2026-11-20", None))
        self.assertEqual(files["latest_attempt"], {"operation": "homepage", "at": "2026-12-08", "ok": True})
        self.assertEqual(files["not_closing_evidence"], [{"operation": "homepage", "at": "2026-12-08",
                                                          "reason": "different-operation"}])
        self.assertEqual(out["RT-BIRBHUM-ARCHIVE"], original["RT-BIRBHUM-ARCHIVE"])

    def test_a_replay(self):
        again = self.assert_replay("b19-25", run_25, D25)
        self.assertEqual(again["RT-WBSEDCL-FILES"]["state"], "open")


class TestGroupB19_5(B19Case):
    """B19-5 A department key missing from any reconciliation is held and the claim waits; replay is unchanged."""

    def test_group_check(self):
        out = run_g5()
        self.assertEqual((out["roster"], out["held"], out["claim"]), (54, [], "all-54-department-keys-reconciled"))
        short = run_g5(duplicate=(F.TOURISM, F.TRANSPORT))
        self.assertEqual((short["held"], short["claim"]), ([F.TOURISM, F.TRANSPORT], None))
        self.assertEqual(short["missing_from"], {F.TOURISM: ["filter"], F.TRANSPORT: ["filter"]})
        self.assertEqual(short["withheld"], ["key-held:%s" % F.TOURISM, "key-held:%s" % F.TRANSPORT])
        self.assertEqual(digest(out), DG5)
        ledger = Ledger(self.tmpdir() / "g5.jsonl")
        self.assertEqual(ledger.put("b19-g5", out), "written")
        before = ledger.bytes()
        self.assertEqual(ledger.put("b19-g5", run_g5()), "duplicate")
        self.assertEqual(ledger.bytes(), before)
