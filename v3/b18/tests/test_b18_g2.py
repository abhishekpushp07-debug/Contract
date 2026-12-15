"""B18 group 2 (KPPP and legacy): A, B and A-prime runs on synthetic portal pages, offices, queries and links."""
from copy import deepcopy

from v3.b18 import fixtures as F
from v3.b18 import kppp as K
from v3.b18.common import digest
from v3.b18.tests.base import B18Case

D06 = "81d73568ec2ba2c05fa16a7c9ac122a45bc651e9b9c347f6b87587fe2dd75b4a"
D07 = "a7602d6dcb81c32aa30ae74cb89247c88d8d27beb742e5807ee07acb1c2835fb"
D08 = "53aa4f3c56f26df7298f4383572e1006a7a0c18f974a1fcf25de09eb73906009"
D09 = "cf9074cc386492d368c92ea2c5bbb190896b8377c02c23a2bd8036176493bf03"
D10 = "afa87d64d00aaebcf5eda0c9e9a9fc2dc61f043396983abe1f75d396b94d5236"
DG2 = "98f7a9e1edc372f781dc2f964c4be9616a0e3a70a9d8d1ca7594902d93386277"
ZERO = [{"id": "W0", "from": "2026-12-01", "to": "2026-12-07", "displayed_total": 0, "page_size": 10, "pages": []}]


def run_06(shell=False, export=None):
    return K.verify_search(F.kppp_response(shell=shell), export)


def run_07(reused=False):
    if reused:
        return K.inventory_entities(F.reuse_code(F.PORTAL_ORGS), F.reuse_code(F.DIRECTORY_OFFICES))
    return K.inventory_entities(F.PORTAL_ORGS, F.DIRECTORY_OFFICES)


def run_08(scrap=False):
    return K.sample_categories(F.recorded_queries(scrap))


def run_09(repeat=False):
    return K.reconcile_windows(F.windows(repeat))


def run_10(landing=False):
    return K.audit_links(F.UD_TENDER_LINKS, F.link_observations(landing), F.CURRENT_ROWS)


def run_g2(response=None, windows=ZERO, observations=None):
    return K.register_claim(response or F.kppp_response(shell=True), windows, F.recorded_queries(),
                            F.UD_TENDER_LINKS, observations or F.link_observations(), F.CURRENT_ROWS)


class TestB18_06(B18Case):
    """B18.06 A 200 shell with an empty app-root stays unverified; rendered fields with a query date or a grant export pass."""

    def test_a_original(self):
        out = run_06()
        self.assertEqual(out, {"state": "verified-rendered", "query_date": "2026-12-01", "rows": 3,
                               "refs": ["SYN-KPPP-2026-0101", "SYN-KPPP-2026-0102", "SYN-KPPP-2026-0103"]})
        self.assertEqual(digest(out), D06)

    def test_b_changed(self):
        before = run_06()
        out = run_06(shell=True)
        self.assertEqual(out, {"state": "unverified", "reason": "shell-only", "status": 200, "scripts": 2})
        self.assertEqual(run_06(), before)
        self.assertEqual(run_06(shell=True, export=F.EXPORT)["state"], "verified-export")
        self.assertEqual(run_06(shell=True, export=dict(F.EXPORT, grant=None))["state"], "unverified")
        dated_empty = K.verify_search(F.kppp_response(rows=(), empty_marker=True))
        self.assertEqual(dated_empty["state"], "verified-empty")
        undated = K.verify_search(F.kppp_response(query_date=""))
        self.assertEqual((undated["state"], undated["reason"]), ("unverified", "missing-fields-or-date"))

    def test_a_replay(self):
        again = self.assert_replay("b18-06", run_06, D06)
        self.assertEqual(again["rows"], 3)


class TestB18_07(B18Case):
    """B18.07 Portal organisations and directory offices join on code within the parent; both gaps keep their names."""

    def test_a_original(self):
        out = run_07()
        self.assertEqual(len(out["matched"]), 7)
        self.assertEqual(out["portal_only"], [{"agency": "BMRCL", "name": "Phase III Packages", "code": "0031"}])
        self.assertEqual(out["directory_only"], [{"agency": "MESCOM", "name": "Mangaluru Works Division", "code": None}])
        self.assertEqual(out["codes_in_several_parents"], {})
        self.assertEqual(digest(out), D07)

    def test_b_changed(self):
        original = run_07()
        out = run_07(reused=True)
        self.assertEqual(out["codes_in_several_parents"], {"0007": ["BWSSB", "KPTCL"]})
        both = [(m["agency"], m["portal"], m["directory"]) for m in out["matched"] if m["code"] == "0007"]
        self.assertEqual(both, [("KPTCL", "Transmission Division East", "Transmission Division East"),
                                ("BWSSB", "Maintenance Division South", "Maintenance Division South")])
        self.assertEqual((out["portal_only"], out["directory_only"]), (original["portal_only"], original["directory_only"]))
        self.assertEqual([m for m in out["matched"] if m["agency"] not in ("BWSSB",)],
                         [m for m in original["matched"] if m["agency"] not in ("BWSSB",)])
        twice = F.PORTAL_ORGS + [{"path": ["Energy", "KPTCL", "Another Division"], "code": "0007"}]
        err = self.rejected(K.inventory_entities, twice, F.DIRECTORY_OFFICES)
        self.assertEqual((err.reason, err.detail), ("duplicate-code-in-parent", {"agency": "KPTCL", "code": "0007"}))

    def test_a_replay(self):
        again = self.assert_replay("b18-07", run_07, D07)
        self.assertEqual(len(again["matched"]), 7)


class TestB18_08(B18Case):
    """B18.08 Each available type is sampled; a forward sale is held for review whatever category lists it."""

    def test_a_original(self):
        out = run_08()
        self.assertEqual(out["unsampled"], [])
        self.assertEqual(out["purchases"], ["SYN-KPPP-A-02", "SYN-KPPP-G-01", "SYN-KPPP-S-01", "SYN-KPPP-W-01"])
        self.assertEqual(out["held_for_review"], ["SYN-KPPP-A-01"])
        self.assertEqual(out["rows"][2], {"id": "SYN-KPPP-G-01", "listed_as": "supplies", "category": ["goods"],
                                          "direction": "purchase"})
        self.assertEqual(digest(out), D08)

    def test_b_changed(self):
        original = run_08()
        out = run_08(scrap=True)
        scrap = next(r for r in out["rows"] if r["id"] == "SYN-KPPP-A-01")
        self.assertEqual(scrap, {"id": "SYN-KPPP-A-01", "listed_as": "supplies", "category": ["goods"],
                                 "direction": "forward-sale"})
        self.assertEqual(out["held_for_review"], ["SYN-KPPP-A-01"])
        self.assertEqual((out["purchases"], out["unsampled"]), (original["purchases"], []))
        no_auction = [q for q in F.recorded_queries() if q["category"] != "auction"]
        self.assertEqual(K.sample_categories(no_auction)["unsampled"], ["auction"])

    def test_a_replay(self):
        again = self.assert_replay("b18-08", run_08, D08)
        self.assertEqual(again["held_for_review"], ["SYN-KPPP-A-01"])


class TestB18_09(B18Case):
    """B18.09 Each window reconciles distinct references with its displayed total; a repeated page is truncation."""

    def test_a_original(self):
        out = run_09()
        self.assertEqual([(k, v["distinct"], v["displayed"], v["state"]) for k, v in out["windows"].items()],
                         [("W1", 23, 23, "reconciled"), ("W2", 21, 21, "reconciled"), ("W2-repeat", 21, 21, "reconciled")])
        self.assertEqual(out["windows"]["W2-repeat"]["repeat_of"], "W2")
        self.assertEqual((out["combined_distinct"], out["excluded"]), (35, []))
        self.assertEqual(digest(out), D09)

    def test_b_changed(self):
        original = run_09()
        out = run_09(repeat=True)
        self.assertEqual({k: out["windows"]["W1"][k] for k in ("distinct", "repeated_pages", "state")},
                         {"distinct": 20, "repeated_pages": [[2, 3]], "state": "truncated-needs-review"})
        self.assertEqual((out["combined_distinct"], out["excluded"]), (21, ["W1"]))
        self.assertEqual(out["windows"]["W2"], original["windows"]["W2"])
        self.assertEqual(out["windows"]["W2-repeat"], original["windows"]["W2-repeat"])

    def test_a_replay(self):
        again = self.assert_replay("b18-09", run_09, D09)
        self.assertEqual(again["combined_distinct"], 35)


class TestB18_10(B18Case):
    """B18.10 Each legacy link logs its chain and status; rows join only on a reference shown on the final page."""

    def test_a_original(self):
        out = run_10()["links"]
        self.assertEqual({k: (v["status"], v["final_type"], v["joined_detail"]) for k, v in out.items()},
                         {"UD-L1": ("redirect", "tender-detail", "7781"), "UD-L2": ("archive", "archive", None),
                          "UD-L3": ("unavailable", "error", None), "UD-L4": ("live", "tender-detail", "7790")})
        self.assertEqual(out["UD-L1"]["chain"], [[301, F.KPPP + "/detail/7781"]])
        self.assertEqual(run_10()["shared_final"], {})
        self.assertEqual(digest(run_10()), D10)

    def test_b_changed(self):
        original = run_10()
        out = run_10(landing=True)
        for link in ("UD-L1", "UD-L4"):
            self.assertEqual((out["links"][link]["status"], out["links"][link]["final_type"],
                              out["links"][link]["common_reference"], out["links"][link]["joined_detail"]),
                             ("redirect", "landing", False, None))
        self.assertEqual(out["shared_final"], {F.KPPP + "/home": ["UD-L1", "UD-L4"]})
        self.assertEqual(out["links"]["UD-L2"], original["links"]["UD-L2"])
        self.assertEqual(out["links"]["UD-L3"], original["links"]["UD-L3"])

    def test_a_replay(self):
        again = self.assert_replay("b18-10", run_10, D10)
        self.assertEqual(again["links"]["UD-L1"]["joined_detail"], "7781")


class TestGroupB18_2(B18Case):
    """B18-2 A KPPP shell cannot prove an empty register; only a rendered empty search with zero windows can."""

    def test_group_check(self):
        out = run_g2()
        self.assertEqual((out["claim"], out["reason"], out["search"]),
                         ("unverified", "search-not-proven:shell-only", "unverified"))
        rendered_empty = F.kppp_response(rows=(), empty_marker=True)
        contradicted = run_g2(rendered_empty)
        self.assertEqual((contradicted["claim"], contradicted["live_joins"]), ("contradicted", ["UD-L1", "UD-L4"]))
        gone = {u: dict(v, status=404, page_type="error", chain=[], refs=[]) for u, v in F.link_observations().items()}
        # Even with zero windows and no live legacy join, the shell alone still proves nothing.
        bare_shell = run_g2(observations=gone)
        self.assertEqual((bare_shell["claim"], bare_shell["reason"], bare_shell["live_joins"]),
                         ("unverified", "search-not-proven:shell-only", []))
        self.assertEqual(run_g2(rendered_empty, observations=gone)["claim"], "empty-register-proven")
        self.assertEqual(run_g2(rendered_empty, windows=F.windows(), observations=gone)["claim"], "not-empty")
        self.assertEqual(out["record"], {"visibility": "private", "review": "pending-v3-reviewer"})
        self.assertEqual(deepcopy(out), run_g2())
        self.assert_replay("b18-g2", run_g2, DG2)
