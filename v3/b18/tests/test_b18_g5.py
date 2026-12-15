"""B18 group 5 (Karnataka omissions): A, B and A-prime runs on synthetic coverage, notices, crops, pages and refreshes."""
from v3.b18 import directory as D
from v3.b18 import fixtures as F
from v3.b18 import omissions as O
from v3.b18.common import digest
from v3.b18.tests.base import B18Case

D21 = "1062e58f4adfdef27dc78a7c3b9600d93713a482b18ad8f2de6b2a9f778c78e1"
D22 = "2a4d365db6459cd3f9e64ad0c678ebd7dccf5b0a7b4d95e37d9b153675857b0a"
D23 = "da6adfd79a5a40c3542c6dd696267bdcc9f5ad12276899216875f1859ea8c940"
D24 = "0f4dee333314ba449e8228fbbcff73dacd8e81689068b52f0732211344de12c2"
D25 = "978f5d12f7b7c189f89077639a8f072ef67d23d95513ad4fe358cffcb2dde9c1"
DG5 = "dfd1aa1c5d930a285da283b39046a5a9d5febfd6d63f5675da2bfb1347a9b2e4"
KN_UNIT = F.KN_ONLY_UNIT["url"]


def headings():
    return D.register_headings(F.menu_html("en"), F.menu_html("kn"))["headings"]


def tracked():
    return D.review_placeholders(F.english_links() + F.kannada_links(), F.PLACEHOLDER_CANDIDATES,
                                 F.DESTINATION_ISSUERS)["tracked"]


def run_21(drop_empty=False, unchecked=()):
    return O.coverage_register(headings(), F.imported_tabs(drop_empty), F.english_links(), tracked(),
                               F.coverage_evidence(), F.OWNER, F.route_checks(unchecked))


def run_22(footer=False):
    return O.submission_channels(F.submission_notices(footer), F.PORTAL_INDEX)


def run_23(changed=False):
    return O.check_extraction(F.kannada_extractions(changed), F.PAGE_CROPS)


def run_24(shell=False):
    return O.classify_results(F.result_pages(shell), F.POSITIVE_CONTROL)


def baseline():
    return O.snapshot(F.english_links(), F.kannada_links())


def run_25(silent=False):
    return O.refresh_diff(baseline(), O.snapshot(*F.refreshed_links(silent)), F.EXCLUSIONS)


def run_g5(resolutions=None):
    return O.roster_claim(run_21(), run_25(), resolutions or {})


class TestB18_21(B18Case):
    """B18.21 All 40 headings carry office counts, distinct and checked routes, evidence date, owner and gaps."""

    def test_a_original(self):
        out = run_21()
        self.assertEqual((out["headings"], out["missing_headings"], out["unknown_imported"], out["open_gaps"],
                          out["unchecked_routes"]), (40, [], [], 23, 0))
        self.assertEqual(out["rows"]["dept348"], {
            "en": "Parliamentary Affairs and Legislation", "kn": "ಸಂಸದೀಯ ವ್ಯವಹಾರಗಳು ಮತ್ತು ಶಾಸನ ರಚನೆ ಇಲಾಖೆ",
            "offices": 0, "routes": 0, "routes_checked": 0, "last_evidence": "2026-12-01", "owner": "data-owner role",
            "gaps": ["no-child-offices"], "flags": []})
        commerce = out["rows"]["dept313"]
        self.assertEqual((commerce["offices"], commerce["routes"], commerce["routes_checked"]), (31, 31, 31))
        self.assertEqual((out["rows"]["dept316"]["routes"], out["rows"]["dept343"]["routes_checked"]), (19, 10))
        self.assertEqual(sum(r["routes"] for r in out["rows"].values()), 470)
        self.assertEqual(out["rows"]["dept336"]["gaps"], ["blank-link:12"])
        self.assertTrue(all(r["owner"] and r["last_evidence"] and not r["flags"] for r in out["rows"].values()))
        self.assertEqual(digest(out), D21)

    def test_b_changed(self):
        original = run_21()
        out = run_21(drop_empty=True)
        self.assertEqual((out["headings"], out["missing_headings"]), (40, ["dept348"]))
        self.assertEqual(out["rows"]["dept348"]["flags"], ["missing-from-import"])
        self.assertEqual({t: r for t, r in out["rows"].items() if t != "dept348"},
                         {t: r for t, r in original["rows"].items() if t != "dept348"})
        stray = O.coverage_register(headings(), F.imported_tabs() + ["dept777"], F.english_links(), tracked(),
                                    F.coverage_evidence(), F.OWNER, F.route_checks())
        self.assertEqual(stray["unknown_imported"], ["dept777"])
        undated = O.coverage_register(headings(), F.imported_tabs(), F.english_links(), tracked(), {}, F.OWNER,
                                      F.route_checks())
        self.assertEqual(undated["rows"]["dept310"]["flags"], ["missing-last_evidence"])
        smart = run_21(unchecked=(F.SMART_CITY_URL,))
        ud = smart["rows"]["dept343"]
        self.assertEqual((ud["routes"], ud["routes_checked"], ud["gaps"]),
                         (10, 9, ["unchecked-route:" + F.SMART_CITY_URL]))
        self.assertEqual((smart["unchecked_routes"], smart["open_gaps"]), (1, 24))
        self.assertEqual({t: r for t, r in smart["rows"].items() if t != "dept343"},
                         {t: r for t, r in original["rows"].items() if t != "dept343"})
        unchecked = O.coverage_register(headings(), F.imported_tabs(), F.english_links(), tracked(),
                                        F.coverage_evidence(), F.OWNER, {})
        self.assertEqual((unchecked["unchecked_routes"], unchecked["rows"]["dept313"]["routes_checked"]), (470, 0))

    def test_a_replay(self):
        again = self.assert_replay("b18-21", run_21, D21)
        self.assertEqual(again["headings"], 40)


class TestB18_22(B18Case):
    """B18.22 The KPTCL EOI is an e-mail submission and VTU's tender a portal one; a portal link proves no listing."""

    def test_a_original(self):
        out = run_22()["notices"]
        self.assertEqual(out["KPTCL/SYN/EOI/2024-03"], {"issuer": "KPTCL", "channel": "email", "clause_page": 2,
                                                         "portal_detail_id": None, "listing": "not-listed",
                                                         "portal_mentions": [], "note": None})
        self.assertEqual((out["T-752"]["channel"], out["T-752"]["portal_detail_id"], out["T-752"]["listing"]),
                         ("kppp-portal", "55120", "listed"))
        self.assertEqual(out["VJN-NK-Q-2025-03"]["channel"], "physical")
        self.assertEqual(digest(run_22()), D22)

    def test_b_changed(self):
        original = run_22()
        out = run_22(footer=True)
        eoi = out["notices"]["KPTCL/SYN/EOI/2024-03"]
        self.assertEqual((eoi["channel"], eoi["listing"], eoi["portal_detail_id"], eoi["portal_mentions"], eoi["note"]),
                         ("email", "not-listed", None, [F.KPPP_FOOTER], "portal-link-is-not-a-listing"))
        self.assertEqual(out["notices"]["T-752"], original["notices"]["T-752"])
        self.assertEqual(out["notices"]["VJN-NK-Q-2025-03"], original["notices"]["VJN-NK-Q-2025-03"])
        unlisted = O.submission_channels(F.submission_notices(), {})
        self.assertEqual(unlisted["portal_without_listing"], ["T-752"])

    def test_a_replay(self):
        again = self.assert_replay("b18-22", run_22, D22)
        self.assertEqual(again["unknown"], [])


class TestB18_23(B18Case):
    """B18.23 Kannada fields agree with page crops before alerting; a digit change holds, unreadable text escalates."""

    def test_a_original(self):
        out = run_23()
        n1 = out["notices"]["KN-SYN-01"]
        self.assertEqual((n1["alert"], n1["fields"]["amount"], n1["fields"]["date"]["value"]),
                         ("release", {"state": "accepted", "value": "50000", "page": 1}, "2026-12-18"))
        self.assertEqual(out["notices"]["KN-SYN-02"]["alert"], "escalated")
        self.assertEqual(out["notices"]["KN-SYN-02"]["fields"]["date"], {"state": "escalated", "page": 1})
        self.assertEqual(out["release"], ["KN-SYN-01"])
        self.assertEqual(digest(out), D23)

    def test_b_changed(self):
        original = run_23()
        out = run_23(changed=True)
        n1 = out["notices"]["KN-SYN-01"]
        self.assertEqual((n1["alert"], n1["fields"]["amount"]),
                         ("held", {"state": "held", "extracted": "58000", "crop": "50000", "page": 1}))
        self.assertEqual(n1["fields"]["reference"], original["notices"]["KN-SYN-01"]["fields"]["reference"])
        self.assertEqual(out["notices"]["KN-SYN-02"], original["notices"]["KN-SYN-02"])
        self.assertEqual(out["release"], [])

    def test_a_replay(self):
        again = self.assert_replay("b18-23", run_23, D23)
        self.assertEqual(again["release"], ["KN-SYN-01"])


class TestB18_24(B18Case):
    """B18.24 The Vijayanagara archive is the positive control; a script-only page never counts as zero notices."""

    def test_a_original(self):
        out = run_24()
        self.assertEqual(out["control"], "passed")
        self.assertEqual({k: v["state"] for k, v in out["pages"].items()},
                         {"Vijayanagara-archive": "listed", "Ballari-current": "confirmed-empty",
                          "Koppal-current": "listed", "Raichur-current": "fetch-failure",
                          "Gadag-archive": "missing-archive"})
        self.assertEqual(out["zero_accepted"], ["Ballari-current"])
        self.assertEqual(digest(out), D24)

    def test_b_changed(self):
        original = run_24()
        out = run_24(shell=True)
        self.assertEqual((out["control"], out["zero_accepted"]), ("failed", []))
        self.assertEqual(out["pages"]["Vijayanagara-archive"], {"status": 200, "state": "unverified-shell", "rows": 0})
        self.assertEqual(out["pages"]["Ballari-current"]["state"], "held-parser-unproven")
        for name in ("Koppal-current", "Raichur-current", "Gadag-archive"):
            self.assertEqual(out["pages"][name], original["pages"][name])

    def test_a_replay(self):
        again = self.assert_replay("b18-24", run_24, D24)
        self.assertEqual(again["control"], "passed")


class TestB18_25(B18Case):
    """B18.25 Each refresh reports added, removed, renamed and unresolved issuers; removals need a dated reason."""

    def test_a_original(self):
        out = run_25()
        self.assertEqual(out["added"], ["https://d25s13.ka-synth.invalid/"])
        self.assertEqual(out["removed"], F.EXCLUSIONS)
        self.assertEqual(out["renamed"], [{"id": "https://d31s03.ka-synth.invalid/", "lang": "en",
                                           "old": "Corporation 31-03", "new": "Heritage Corporation 31-03"}])
        self.assertEqual(out["unresolved"], [{"id": KN_UNIT, "missing": ["en"]},
                                             {"id": F.SMART_CITY_URL, "missing": ["kn"]}])
        self.assertEqual((out["state"], out["removed_without_reason"], out["counts"]),
                         ("accepted", [], {"baseline": 448, "current": 448}))
        self.assertEqual(digest(out), D25)

    def test_b_changed(self):
        original = run_25()
        out = run_25(silent=True)
        self.assertEqual((out["removed_without_reason"], out["state"]),
                         (["https://d30s04.ka-synth.invalid/"], "needs-review"))
        for key in ("added", "removed", "renamed", "unresolved"):
            self.assertEqual(out[key], original[key])
        undated = O.refresh_diff(baseline(), O.snapshot(*F.refreshed_links()), [dict(F.EXCLUSIONS[0], date=None)])
        self.assertEqual(undated["removed_without_reason"], ["https://d29s05.ka-synth.invalid/"])

    def test_a_replay(self):
        again = self.assert_replay("b18-25", run_25, D25)
        self.assertEqual(again["state"], "accepted")


class TestGroupB18_5(B18Case):
    """B18-5 An unresolved Kannada-only unit blocks a complete roster until an English identity is recorded."""

    def test_group_check(self):
        out = run_g5()
        self.assertEqual((out["complete"], out["blocking"]), (False, ["kannada-only:" + KN_UNIT]))
        self.assertEqual(out["notes"], ["translation-gap:" + F.SMART_CITY_URL])
        resolved = run_g5(F.KN_RESOLUTION)
        self.assertEqual((resolved["complete"], resolved["blocking"], resolved["resolved"]), (True, [], [KN_UNIT]))
        dropped = O.roster_claim(run_21(drop_empty=True), run_25(), F.KN_RESOLUTION)
        self.assertEqual(dropped["blocking"], ["missing-heading:dept348"])
        self.assertEqual(out["record"], {"visibility": "private", "review": "pending-v3-reviewer"})
        self.assert_replay("b18-g5", run_g5, DG5)
