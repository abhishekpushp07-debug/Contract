"""B16 group 1 (Marathi office history): A, B and A-prime runs on synthetic headings, links, codes and registers."""
from v3.b16 import fixtures as F
from v3.b16 import offices as O
from v3.b16.common import digest
from v3.b16.tests.base import B16Case

D01 = "46335b53b76f9c99b126fca041beb2466b9fcaa5f888eaebe25c534e0254d830"
D02 = "409a67e2f202b536730cda73f90333ff72a354c8a0ad41ef8882d0292adb137d"
D03 = "65e13c02c6741825b803985c8338acfff1bebdf07b00adacaba8530e1d5bfae2"
D04 = "b7af75d952890966e651ca3e42cb3bbcf7fbb5f8c478c426138a97a5a2ba9e9f"
D05 = "42cb7b0d65ec35b67d4847de66a8c8b68c95a0a9766297cf057d1b97e54d2a84"
DG1 = "44470deb9570bf5a47388d7690ff3783aeacfbf562791ceadadb7d292fe5461b"
COMBINED = F.COMBINED[1]


def run_01(commented=False):
    return O.read_headings(F.directory_html(commented_energy=commented), F.SEARCH_LABELS)


def heading_texts():
    return [h["mr"] for h in run_01()["headings"]]


def run_02(spaced=False):
    return O.trace_links(F.directory_links(spaced), heading_texts())


def run_03(energy_day="2026-06-23"):
    return O.resolve_codes(F.resolution_notices(energy_day), F.selector())


def run_04(midc_second=False, merges=F.MERGE_PROPOSALS):
    return O.join_corporations(F.corp_directory(), F.corp_links(midc_second), merges)


def run_05(omit_palghar=False):
    return O.compare_registers(F.local_registers(), F.overview(omit_palghar))


def run_g1(extra=()):
    old = {"day": "2026-06-23", "html": F.directory_html("2026-06-23")}
    new = {"day": "2026-06-24", "html": F.directory_html("2026-06-24", extra=extra)}
    return O.compare_versions(old, new, F.selector(), F.SEARCH_LABELS)


class TestB16_01(B16Case):
    """B16.01 Forty-six visible Marathi headings keep separate English search labels; a commented copy is ignored."""

    def test_a_original(self):
        out = run_01()
        self.assertEqual(out["count"], 46)
        self.assertEqual(out["headings"][44], {"pos": 45, "mr": "ऊर्जा विभाग", "en": "Energy"})
        self.assertEqual(out["headings"][0], {"pos": 1, "mr": "सामान्य प्रशासन विभाग", "en": "General Administration"})
        self.assertEqual(out["unlabelled"], [])
        self.assertEqual(out["skipped"], {"hidden": 1, "comments": 0})
        self.assertNotIn(F.TEMPLATE, [h["mr"] for h in out["headings"]])
        self.assertEqual(digest(out), D01)

    def test_b_changed(self):
        original = run_01()
        out = run_01(commented=True)
        self.assertEqual(out["count"], 46)
        self.assertEqual(out["skipped"], {"hidden": 1, "comments": 1})
        self.assertEqual(out["headings"], original["headings"])
        self.assertEqual([h["mr"] for h in out["headings"]].count("ऊर्जा विभाग"), 1)
        visible = F.directory_html(visible_energy_copy=True)
        err = self.rejected(O.read_headings, visible, F.SEARCH_LABELS)
        self.assertEqual((err.reason, err.detail["first"], err.detail["again"]), ("duplicate-heading", 45, 47))

    def test_a_replay(self):
        again = self.assert_replay("b16-01", run_01, D01)
        self.assertEqual(again["count"], 46)


class TestB16_02(B16Case):
    """B16.02 170 links and 167 distinct trimmed URLs; every excluded site carries its reason."""

    def test_a_original(self):
        out = run_02()
        self.assertEqual((out["links"], out["distinct"], out["included"]), (170, 167, 135))
        self.assertEqual(out["exclusion_counts"], {"citizen-service-portal": 16, "social-media-profile": 16})
        self.assertEqual(len(out["excluded"]), 32)
        self.assertEqual(out["unexplained"], [])
        self.assertEqual(out["repeats"]["https://d08-l1.mh-directory.invalid/"],
                         ["आदिवासी विकास विभाग", "नगर विकास विभाग"])
        self.assertEqual(len(out["repeats"]), 3)
        self.assertEqual(out["raw_variants"], {})
        self.assertEqual(digest(out), D02)

    def test_b_changed(self):
        original = run_02()
        out = run_02(spaced=True)
        self.assertEqual((out["links"], out["distinct"]), (170, 167))
        self.assertEqual(out["raw_variants"], {"https://d08-l1.mh-directory.invalid/": [
            "https://d08-l1.mh-directory.invalid/", "https://d08-l1.mh-directory.invalid/   "]})
        self.assertEqual(out["repeats"], original["repeats"])
        self.assertEqual(out["excluded"], original["excluded"])
        odd = F.directory_links() + [{"heading": "पर्यटन विभाग", "slot": 9, "kind": "newsletter",
                                       "url": "https://news.mh-directory.invalid/"}]
        self.assertEqual(O.trace_links(odd, heading_texts())["excluded"]["https://news.mh-directory.invalid/"],
                         "unclassified-needs-review")
        orphan = [{"heading": "अज्ञात विभाग", "slot": 0, "kind": "department", "url": "https://x.invalid/"}]
        self.assertEqual(self.rejected(O.trace_links, orphan, heading_texts()).reason, "orphan-link")

    def test_a_replay(self):
        again = self.assert_replay("b16-02", run_02, D02)
        self.assertEqual(again["distinct"], 167)


class TestB16_03(B16Case):
    """B16.03 Code 10 runs to 23 June 2026; 52, 53 and 54 start on 24 June; archived labels stay as printed."""

    def test_a_original(self):
        out = run_03()
        self.assertEqual(out["GR-SYN-ENERGY"], {"date": "2026-06-23", "code": 10, "state": "resolved",
                                                "candidates": [10], "current_label": COMBINED,
                                                "archived_label": COMBINED})
        self.assertEqual((out["GR-SYN-IND"]["code"], out["GR-SYN-LAB"]["code"], out["GR-SYN-OLD"]["code"]),
                         (52, 54, 10))
        self.assertEqual((out["GR-SYN-AMB"]["state"], out["GR-SYN-AMB"]["candidates"]), ("needs-review", [52, 53, 54]))
        self.assertEqual(digest(out), D03)

    def test_b_changed(self):
        original = run_03()
        selector_before = digest(F.selector())
        out = run_03(energy_day="2026-06-24")
        self.assertEqual(out["GR-SYN-ENERGY"], {"date": "2026-06-24", "code": 53, "state": "resolved",
                                                "candidates": [53], "current_label": "ऊर्जा विभाग",
                                                "archived_label": COMBINED})
        for gid in ("GR-SYN-IND", "GR-SYN-LAB", "GR-SYN-OLD", "GR-SYN-AMB", "GR-SYN-HOUSING"):
            self.assertEqual(out[gid], original[gid])
        self.assertEqual(digest(F.selector()), selector_before)
        gap = F.selector()
        gap[-1]["from"] = "2026-06-25"
        self.assertEqual(self.rejected(O.resolve_codes, F.resolution_notices(), gap).reason, "interval-gap")

    def test_a_replay(self):
        again = self.assert_replay("b16-03", run_03, D03)
        self.assertEqual(again["GR-SYN-ENERGY"]["code"], 10)


class TestB16_04(B16Case):
    """B16.04 MIDC under two headings keeps both links; none of the 28 entries merges without evidence."""

    def test_a_original(self):
        out = run_04()
        self.assertEqual(out["count"], 28)
        self.assertEqual(out["entries"]["SYN-CORP-01"]["parents"], ["उद्योग विभाग"])
        self.assertEqual(len(out["entries"]["SYN-CORP-01"]["links"]), 1)
        self.assertEqual(out["entries"]["SYN-CORP-02"]["subsidiaries"], ["SYN-CORP-03", "SYN-CORP-04", "SYN-CORP-05"])
        self.assertEqual([m["state"] for m in out["merges"]], ["held-no-evidence", "held-no-evidence"])
        self.assertEqual(out["hints"], [{"heading": "गृहनिर्माण विभाग", "label": "MSRDC", "candidate": "SYN-CORP-07",
                                         "reason": "short-name-only"}])
        self.assertEqual(out["unlinked"], [])
        self.assertEqual(digest(out), D04)

    def test_b_changed(self):
        original = run_04()
        out = run_04(midc_second=True)
        midc = out["entries"]["SYN-CORP-01"]
        self.assertEqual(midc["parents"], ["उद्योग विभाग", "नगर विकास विभाग"])
        self.assertEqual(midc["links"], [{"heading": "उद्योग विभाग", "url": "https://midc.invalid/"},
                                         {"heading": "नगर विकास विभाग", "url": "https://midc.invalid/"}])
        self.assertEqual(out["count"], 28)
        for cid in out["entries"]:
            if cid != "SYN-CORP-01":
                self.assertEqual(out["entries"][cid], original["entries"][cid])
        evidenced = [dict(F.MERGE_PROPOSALS[0], evidence="SYN-ORDER-1")]
        self.assertEqual(run_04(merges=evidenced)["count"], 27)

    def test_a_replay(self):
        again = self.assert_replay("b16-04", run_04, D04)
        self.assertEqual(again["count"], 28)


class TestB16_05(B16Case):
    """B16.05 36 districts, 34 Zilla Parishad links and 29 corporations; the overview's 33 and 28 are flagged."""

    def test_a_original(self):
        out = run_05()
        self.assertEqual(out["districts"], {"as_of": "2026-06-24", "register": 36, "stated": 36, "flag": False})
        self.assertEqual(out["rural"], {"as_of": "2026-06-24", "register": 34, "stated": 33, "flag": True})
        self.assertEqual(out["corporations"], {"as_of": "2026-06-24", "register": 29, "stated": 28, "flag": True})
        self.assertEqual(out["district_without_zp"], {"explained": ["Mumbai City", "Mumbai Suburban"],
                                                      "unexplained": []})
        self.assertEqual(out["rural_names"], {"register_only": [], "overview_only": []})
        self.assertEqual(out["flags"], ["corporations", "rural"])
        self.assertEqual(digest(out), D05)

    def test_b_changed(self):
        original = run_05()
        out = run_05(omit_palghar=True)
        self.assertEqual(out["rural_names"], {"register_only": ["Palghar"], "overview_only": []})
        self.assertEqual(out["rural"], original["rural"])
        self.assertEqual((out["districts"], out["corporations"]), (original["districts"], original["corporations"]))
        undated = F.local_registers()
        undated["rural"]["as_of"] = None
        self.assertEqual(self.rejected(O.compare_registers, undated, F.overview()).reason, "undated-register")

    def test_a_replay(self):
        again = self.assert_replay("b16-05", run_05, D05)
        self.assertEqual(again["flags"], ["corporations", "rural"])


class TestGroupB16_1(B16Case):
    """B16-1 The 23 and 24 June 2026 versions differ only by the dated split; the diff is kept as a private record."""

    def test_group_check(self):
        out = run_g1()
        self.assertEqual(out["counts"], [44, 46])
        self.assertEqual(out["removed"], [COMBINED])
        self.assertEqual(out["added"], ["उद्योग विभाग", "ऊर्जा विभाग", "कामगार विभाग"])
        self.assertEqual(out["unchanged"], 43)
        self.assertEqual(out["unexplained"], [])
        self.assertEqual(out["explained"]["ऊर्जा विभाग"], "successor 53 of code 10 from 2026-06-24")
        self.assertEqual(out["review"], "pending-private-review")
        codes = run_03()
        self.assertEqual((codes["GR-SYN-ENERGY"]["code"], run_03("2026-06-24")["GR-SYN-ENERGY"]["code"]), (10, 53))
        stray = run_g1(extra=[(99, "नमुना नवीन विभाग", "Synthetic New")])
        self.assertEqual(stray["unexplained"], ["नमुना नवीन विभाग"])
        self.assertEqual(stray["explained"], out["explained"])
        self.assert_replay("b16-g1", run_g1, DG1)
