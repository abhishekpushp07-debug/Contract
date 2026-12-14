"""B18 group 1 (bilingual department list): A, B and A-prime runs on synthetic menus, child links and orders."""
from v3.b18 import directory as D
from v3.b18 import fixtures as F
from v3.b18.common import digest
from v3.b18.tests.base import B18Case

D01 = "c96c4f9d02289bc0bd2117e7ddd82a8984fc8792d5de6b02c79e60dc3b400957"
D02 = "24b56b144d1a35211956e5509bda924c4a31454e19131f5a9b8b7b6e57a58b95"
D03 = "63debdedad71b767fd45fb727e16bb9e33ad581415662c9997f9691e66528a94"
D04 = "2dc8c52b358093054c23669b139f7699a454fff0e35e23608db41fe9bacf823a"
D05 = "5c7ed6df929cc42a3ab9bf5e250b23fa9ced89b36a3a8885517738e4fccf7422"
DG1 = "9347a7a13409e48f213a0387fb7830d69d0bcbe9305018d21b680999a73ab1b0"
IPR_KN = "ವಾರ್ತಾ ಮತ್ತು ಸಾರ್ವಜನಿಕ ಸಂಪರ್ಕ ಇಲಾಖೆ"


def run_01(targets=None):
    return D.register_headings(F.menu_html("en", targets), F.menu_html("kn"))


def tabs():
    return [h["tab"] for h in run_01()["headings"]]


def run_02(links=None):
    return D.classify_children(links or F.english_links(), tabs(), F.expected_counts())


def run_03(drop=()):
    return D.reconcile(F.english_links(), F.kannada_links(drop), F.glossary())


def run_04(shared=False, orders=F.ORDERS):
    return D.resolve_aliases(F.offices(shared), F.ALIASES, orders, "2026-12-14")


def run_05(en=None, prior=None):
    return D.review_placeholders((en or F.english_links()) + F.kannada_links(), F.PLACEHOLDER_CANDIDATES,
                                 F.DESTINATION_ISSUERS, prior)


def run_g1(en_links=None):
    return D.bilingual_check(F.menu_html("en"), F.menu_html("kn"), en_links or F.english_links(), F.kannada_links(),
                             F.glossary(), F.expected_counts(), F.PLACEHOLDER_CANDIDATES, F.DESTINATION_ISSUERS)


class TestB18_01(B18Case):
    """B18.01 Forty headings pair on the shared tab fragment; item 32 is Information and Public Relations on dept341."""

    def test_a_original(self):
        out = run_01()
        self.assertEqual((out["count"], out["menus"]), (40, {"en": 40, "kn": 40}))
        self.assertEqual(out["headings"][31], {"tab": "dept341", "en": "Information and Public Relations",
                                               "kn": IPR_KN, "en_pos": 32, "kn_pos": 32})
        coop = next(h for h in out["headings"] if h["en"] == "Co-operation")
        self.assertEqual((coop["tab"], coop["en_pos"], coop["kn_pos"]), ("dept314", 5, 6))
        self.assertEqual(out["unpaired"], {"en": [], "kn": []})
        self.assertNotEqual(out["order"]["en"], out["order"]["kn"])
        self.assertNotIn("dept999", out["order"]["en"] + out["order"]["kn"])
        self.assertEqual(digest(out), D01)

    def test_b_changed(self):
        original = run_01()
        out = run_01({32: "dept32"})
        self.assertEqual(out["count"], 39)
        self.assertEqual(out["unpaired"], {"en": [{"tab": "dept32", "pos": 32,
                                                   "label": "Information and Public Relations"}],
                                           "kn": [{"tab": "dept341", "pos": 32, "label": IPR_KN}]})
        self.assertNotIn("Information and Public Relations", [h["en"] for h in out["headings"]])
        self.assertEqual(out["headings"], [h for h in original["headings"] if h["tab"] != "dept341"])
        err = self.rejected(run_01, {33: "dept341"})
        self.assertEqual((err.reason, err.detail["first"], err.detail["again"]), ("duplicate-tab", 32, 33))

    def test_a_replay(self):
        again = self.assert_replay("b18-01", run_01, D01)
        self.assertEqual(again["count"], 40)


class TestB18_02(B18Case):
    """B18.02 495 English entries counted under their parents, 19 under e-Governance; services kept apart."""

    def test_a_original(self):
        out = run_02()
        self.assertEqual((out["total"], out["distinct_urls"], out["issuers"], len(out["services"])), (495, 467, 451, 20))
        self.assertEqual(out["by_tab"]["dept316"], {"count": 19, "issuer": 6, "service": 13, "blank": 0,
                                                    "malformed": 0, "review": 0})
        self.assertEqual(sum(r["blank"] for r in out["by_tab"].values()), 23)
        self.assertEqual(out["by_tab"]["dept313"]["review"], 1)
        self.assertEqual(out["repeats"]["https://kiadb.ka-synth.invalid/"], ["dept313/1", "dept313/32", "dept326/12"])
        self.assertEqual(len(out["repeats"]), 4)
        self.assertEqual(out["differences"], [])
        self.assertEqual(digest(out), D02)

    def test_b_changed(self):
        original = run_02()
        out = run_02(F.move_egov_service(F.english_links()))
        self.assertEqual(out["total"], 495)
        self.assertEqual(out["differences"], [{"tab": "dept316", "expected": 19, "observed": 18},
                                              {"tab": "dept318", "expected": 12, "observed": 13}])
        moved = [s for s in out["services"] if s["label"] == "Online Payment Gateway"]
        self.assertEqual(moved, [{"tab": "dept318", "slot": 13, "label": "Online Payment Gateway",
                                  "function": "payment"}])
        self.assertEqual((len(out["services"]), out["issuers"]), (20, 451))
        for t, row in original["by_tab"].items():
            if t not in ("dept316", "dept318"):
                self.assertEqual(out["by_tab"][t], row)

    def test_a_replay(self):
        again = self.assert_replay("b18-02", run_02, D02)
        self.assertEqual(again["total"], 495)


class TestB18_03(B18Case):
    """B18.03 Commerce 33 versus 31 is two repeated English occurrences; Smart City is English-only under UD."""

    def test_a_original(self):
        out = run_03()
        self.assertEqual(out["tabs"]["dept313"], {
            "en": 33, "kn": 31, "matched": 31, "repeats": {"en": 2, "kn": 0}, "en_only": [], "kn_only": [],
            "blank": {"en": [], "kn": []}, "malformed": {"en": [], "kn": []}, "label_differs": [], "explained": True})
        ud = out["tabs"]["dept343"]
        self.assertEqual(ud["en_only"], [{"slot": 7, "label": "Bengaluru Smart City Limited", "url": F.SMART_CITY_URL}])
        self.assertEqual((ud["en"], ud["kn"], ud["matched"], ud["blank"]), (11, 10, 9, {"en": [8], "kn": [8]}))
        self.assertEqual(out["tabs"]["dept327"]["kn_only"][0]["url"], F.KN_ONLY_UNIT["url"])
        self.assertEqual((out["totals"], out["unmatched"], out["unexplained"]),
                         ({"en": 495, "kn": 493}, {"en": 1, "kn": 1}, []))
        self.assertEqual([t for t, r in out["tabs"].items() if r["label_differs"]], [])
        self.assertEqual(digest(out), D03)

    def test_b_changed(self):
        original = run_03()
        out = run_03(drop={(F.COMMERCE, 5)})
        com = out["tabs"]["dept313"]
        self.assertEqual((com["en"], com["kn"], com["matched"], com["repeats"]["en"]), (33, 30, 30, 2))
        self.assertEqual(com["en_only"], [{"slot": 5, "label": "Corporation 04-05",
                                           "url": "https://d04s05.ka-synth.invalid/"}])
        self.assertTrue(com["explained"])
        self.assertEqual(out["tabs"]["dept343"], original["tabs"]["dept343"])
        self.assertEqual(out["tabs"]["dept327"], original["tabs"]["dept327"])
        self.assertEqual((out["totals"]["kn"], out["unmatched"]), (492, {"en": 2, "kn": 1}))

    def test_a_replay(self):
        again = self.assert_replay("b18-03", run_03, D03)
        self.assertEqual(again["tabs"]["dept313"]["matched"], 31)


class TestB18_04(B18Case):
    """B18.04 Prajaseva, DPAR and e-Governance stay distinct until a cited, effective transfer of duties exists."""

    def test_a_original(self):
        out = run_04()
        self.assertEqual([(c["pair"], c["state"]) for c in out["candidates"]],
                         [(["OFF-DI-OLD", "OFF-DIC"], "merged"), (["OFF-DPAR", "OFF-EGOV"], "held-mandate-unclear")])
        self.assertEqual(out["distinct"], ["OFF-DIC", "OFF-DPAR", "OFF-EGOV", "OFF-PRAJASEVA"])
        self.assertEqual(out["offices"]["OFF-DI-OLD"]["merged_into"], "OFF-DIC")
        dpar = out["offices"]["OFF-DPAR"]["aliases"]
        self.assertEqual([(a["alias"], a["order"], a["live"]) for a in dpar],
                         [("DPAR", "SYN-GO-DPAR-2019-11", True),
                          ("ಸಿಬ್ಬಂದಿ ಮತ್ತು ಆಡಳಿತ ಸುಧಾರಣೆ ಇಲಾಖೆ", "SYN-GO-DPAR-2019-11", True)])
        self.assertEqual(digest(out), D04)

    def test_b_changed(self):
        original = run_04()
        out = run_04(shared=True)
        self.assertEqual(out["candidates"][2], {"pair": ["OFF-DPAR", "OFF-PRAJASEVA"],
                                                "names": ["Department of Personnel and Administrative Reforms",
                                                          "Prajaseva"],
                                                "signals": ["shared-contact"], "state": "held-no-transfer-order",
                                                "order": None})
        self.assertEqual(out["distinct"], original["distinct"])
        self.assertEqual(out["candidates"][:2], original["candidates"])
        self.assertEqual(out["offices"]["OFF-PRAJASEVA"]["merged_into"], None)
        later = [dict(o, effective="2027-01-01") if o["order"] == "SYN-GO-CI-2024-03" else o for o in F.ORDERS]
        self.assertEqual(run_04(orders=later)["candidates"][0]["state"], "held-not-yet-effective")

    def test_a_replay(self):
        again = self.assert_replay("b18-04", run_04, D04)
        self.assertEqual(len(again["distinct"]), 4)


class TestB18_05(B18Case):
    """B18.05 Twenty-three English '#' links are tracked by tab and position to a verified replacement or open gap."""

    def test_a_original(self):
        out = run_05()
        self.assertEqual(out["english_tracked"], 23)
        self.assertEqual(out["counts"], {"en:open-gap": 22, "en:verified-replacement": 1, "kn:open-gap": 23})
        self.assertEqual(out["tracked"]["en:dept343:8"]["replacement"], F.ULB_PORTAL)
        self.assertEqual(out["tracked"]["en:dept336:12"], {"lang": "en", "label": "Rural Drinking Water and Sanitation",
                                                          "kind": "blank", "state": "open-gap",
                                                          "reason": "no-verified-replacement", "replacement": None})
        self.assertEqual(digest(out), D05)

    def test_b_changed(self):
        original = run_05()
        out = run_05(F.rural_water_to_unrelated(F.english_links()), prior=original)
        self.assertEqual(out["english_tracked"], 23)
        row = out["tracked"]["en:dept336:12"]
        self.assertEqual((row["state"], row["reason"], row["rejected"], row["replacement"]),
                         ("open-gap", "replacement-issuer-mismatch", F.UNRELATED, None))
        self.assertEqual(out["tracked"]["en:dept343:8"], original["tracked"]["en:dept343:8"])
        self.assertEqual(out["counts"], original["counts"])
        self.assertEqual(run_05(F.rural_water_to_unrelated(F.english_links()))["english_tracked"], 22)
        odd = [{"lang": "en", "tab": "dept310", "slot": 13, "label": "Board 01-13", "url": "htp:/board.invalid"}]
        self.assertEqual(run_05(F.english_links() + odd)["tracked"]["en:dept310:13"]["kind"], "malformed")

    def test_a_replay(self):
        again = self.assert_replay("b18-05", run_05, D05)
        self.assertEqual(again["english_tracked"], 23)


class TestGroupB18_1(B18Case):
    """B18-1 Children reconcile under the shared tab IDs; blank links stay isolated; a private diff is kept once."""

    def test_group_check(self):
        out = run_g1()
        self.assertEqual((out["paired_tabs"], out["en_total"], out["kn_total"], out["unexplained"]), (40, 495, 493, []))
        self.assertEqual(out["blank"], {"en": 23, "kn": 23, "untracked": 0})
        self.assertEqual(sorted(out["diff"]), ["dept313", "dept327", "dept343"])
        self.assertEqual(out["diff"]["dept343"]["en_only"], [F.SMART_CITY_URL])
        self.assertEqual(out["record"], {"visibility": "private", "review": "pending-v3-reviewer"})
        moved = run_g1(F.move_egov_service(F.english_links()))
        self.assertEqual(moved["unexplained"], ["dept316", "dept318"])
        self.assertEqual(moved["blank"], out["blank"])
        self.assert_replay("b18-g1", run_g1, DG1)
