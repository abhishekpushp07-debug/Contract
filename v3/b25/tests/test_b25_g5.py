"""B25 group 5 (regional): A, B and A-prime runs on synthetic aliases, feeds, lots, services and state weights."""
from v3.b25 import checks as C
from v3.b25 import fixtures as F
from v3.b25 import regional as X
from v3.b25.common import digest
from v3.b25.tests.base import B25Case

D21 = "23e6ffef048ed4186285b8c1ac9ac2aa2daf0bd9646ea1cc9e3fcafcb25d6888"
D22 = "52cbd102fded44be4e1176df67fea66f339c46354ed77a702852a2f98314f3c1"
D23 = "9da8284fb450f5449a631fbef859c7833e714b68aea2c9a82716fd204b456730"
D24 = "f5560a146a98f671c3f1a713a03007a1cf3645bc4c50fdcb9f2b6bca9c2658bd"
D25 = "82b345b085ec6a292166b090a6e2ce6cff4aeef57be724540dfc9eb504983fe7"
DG5 = "f63fa392febc51f007e0ea01f23eda20240dff77fab0190e1d6fe494811819dc"


def run_21(collide=False):
    return X.alias_index(F.aliases(collide))


def run_22(ap_expired=False, ap_payload=None):
    return X.permitted_streams(F.stream_inputs(ap_payload), F.stream_terms(ap_expired), F.WHEN)


def run_23(other_state=False):
    return X.lot_schedules(F.lot_observations(other_state))


def run_24(cleaning=False):
    return X.service_sample(F.service_invitations(cleaning))


def run_25(drop_top=False):
    return X.state_completeness(F.FRAMES, F.results(drop_top))


def run_g5():
    return C.group5()


class TestB25_21(B25Case):
    """B25.21 Kannada and Telugu name variants combine only under a documented office identity."""

    def test_a_original(self):
        out = run_21()
        self.assertEqual(out["office_count"], 3)
        self.assertEqual(out["offices"]["KA-PWD-HSN"], sorted(["PWD Hassan", F.KN_PWD_HSN]))
        self.assertEqual(out["offices"]["KA-PWD-MYS"], [F.KN_PWD_MYS])
        self.assertEqual(out["pending_review"], [{"translit": "rahadarulu bhavanala sakha",
                                                  "candidates": ["AP-RNB-VJA", "unverified:" + F.TE_RNB_ALT]}])
        self.assertEqual(out["unverified"], [F.TE_RNB_ALT])
        self.assertEqual(digest(out), D21)

    def test_b_changed(self):
        original = run_21()
        out = run_21(collide=True)
        self.assertEqual((out["offices"], out["office_count"]), (original["offices"], 3))
        self.assertEqual(out["pending_review"][0], {"translit": "lokopayogi ilakhe hassan",
                                                    "candidates": ["KA-PWD-HSN", "KA-PWD-MYS"]})
        self.assertEqual(out["pending_review"][1:], original["pending_review"])
        self.assertEqual(out["unverified"], original["unverified"])
        claimed = {"spelling": "ಲೋಕೋಪಯೋಗಿ ಹಾಸನ ವಿಭಾಗ", "translit": "lokopayogi ilakhe hassan",
                   "office_code": "KA-PWD-HSN", "verified": False}
        held = X.alias_index(F.aliases() + [claimed])
        self.assertEqual((held["offices"], held["office_count"]), (original["offices"], 3))
        self.assertEqual(held["offices"]["KA-PWD-HSN"], sorted(["PWD Hassan", F.KN_PWD_HSN]))
        self.assertEqual(held["unverified"], sorted([F.TE_RNB_ALT, claimed["spelling"]]))
        self.assertIn({"translit": "lokopayogi ilakhe hassan",
                       "candidates": ["KA-PWD-HSN", "unverified:" + claimed["spelling"]]}, held["pending_review"])

    def test_a_replay(self):
        again = self.assert_replay("b25-21", run_21, D21, between=lambda: run_21(collide=True))
        self.assertEqual(again["office_count"], 3)


class TestB25_22(B25Case):
    """B25.22 Revoking reuse for one platform leaves independently permitted inputs of the same format available."""

    def test_a_original(self):
        out = run_22()
        self.assertEqual(out["available"], ["ap-eproc-feed", "kppp-feed", "ts-eproc-feed"])
        self.assertEqual(out["withheld"], {})
        self.assertEqual(len(out["inputs"]["ap-eproc-feed"]["rows"]), 2)
        self.assertEqual(digest(out), D22)

    def test_b_changed(self):
        original = run_22()
        out = run_22(ap_expired=True)
        self.assertEqual(out["withheld"], {"ap-eproc-feed": "expired"})
        self.assertEqual((out["inputs"]["ap-eproc-feed"]["status"], out["inputs"]["ap-eproc-feed"]["rows"]),
                         ("deny", None))
        self.assertEqual(out["available"], ["kppp-feed", "ts-eproc-feed"])
        self.assertEqual(out["inputs"]["ts-eproc-feed"], original["inputs"]["ts-eproc-feed"])
        self.assertEqual(out["inputs"]["ts-eproc-feed"]["format"], out["inputs"]["ap-eproc-feed"]["format"])
        filtered = run_22(ap_expired=True, ap_payload="not|a feed")
        self.assertEqual(filtered["withheld"], {"ap-eproc-feed": "expired"})
        err = self.rejected(run_22, ap_payload="not|a feed")
        self.assertEqual(err.reason, "malformed-feed-line")

    def test_a_replay(self):
        again = self.assert_replay("b25-22", run_22, D22, between=lambda: run_22(ap_expired=True))
        self.assertEqual(again["withheld"], {})


class TestB25_23(B25Case):
    """B25.23 A project number repeated across state systems keeps separate buyers and lot schedules."""

    def test_a_original(self):
        out = run_23()
        self.assertEqual(sorted(out["lots"]), ["KA|KA-PWD-DIV-HSN|PRJ-118|1", "KA|KA-PWD-DIV-HSN|PRJ-118|2"])
        lot2 = out["lots"]["KA|KA-PWD-DIV-HSN|PRJ-118|2"]
        self.assertEqual(lot2["changes"], [{"from": "2026-11-25T17:00:00+05:30", "to": "2026-12-02T17:00:00+05:30",
                                            "seen": "2026-11-20"}])
        self.assertEqual(digest(out), D23)

    def test_b_changed(self):
        original = run_23()
        out = run_23(other_state=True)
        self.assertEqual(out["count"], 3)
        for key, lot in original["lots"].items():
            self.assertEqual(out["lots"][key], lot)
        self.assertEqual(out["lots"]["TS|TS-RNB|PRJ-118|2"],
                         {"state": "TS", "buyer": "TS-RNB", "project": "PRJ-118", "lot": "2",
                          "closes": "2026-11-28T15:00:00+05:30", "changes": [], "observations": ["O4"]})
        err = self.rejected(X.lot_schedules, [dict(F.lot_observations()[0], state="")])
        self.assertEqual((err.reason, err.detail), ("incomplete-lot-key", {"observation": "O1", "missing": ["state"]}))

    def test_a_replay(self):
        again = self.assert_replay("b25-23", run_23, D23, between=lambda: run_23(other_state=True))
        self.assertEqual(again["count"], 2)


class TestB25_24(B25Case):
    """B25.24 An outsourced service invitation qualifies independently of construction at the same facility."""

    def test_a_original(self):
        out = run_24()
        self.assertEqual((out["qualified"], out["works"], out["held"]),
                         (["SYN-KA-HSN-DH/SRV/12", "SYN-TS-HYD-GH/SRV/03"], ["SYN-KA-HSN-DH/WRK/07"], []))
        self.assertEqual(digest(out), D24)

    def test_b_changed(self):
        original = run_24()
        out = run_24(cleaning=True)
        self.assertEqual(out["qualified"], ["SYN-KA-HSN-DH/SRV/12", "SYN-KA-HSN-DH/SRV/15", "SYN-TS-HYD-GH/SRV/03"])
        self.assertEqual(out["facilities"]["FAC-KA-HSN-DH"], {"services": ["SYN-KA-HSN-DH/SRV/12",
                                                                           "SYN-KA-HSN-DH/SRV/15"],
                                                              "works": ["SYN-KA-HSN-DH/WRK/07"]})
        self.assertEqual((out["works"], out["facilities"]["FAC-TS-HYD-GH"]),
                         (original["works"], original["facilities"]["FAC-TS-HYD-GH"]))
        shared = F.service_invitations() + [{"ref": "SYN-KA-HSN-DH/WRK/07", "facility": "FAC-KA-HSN-DH",
                                              "scope": "Cleaning after ward repairs handover"}]
        held = X.service_sample(shared)
        self.assertEqual(held["held"], [{"ref": "SYN-KA-HSN-DH/WRK/07", "reason": "unclassified-scope"}])
        reused = F.service_invitations() + [{"ref": "SYN-KA-HSN-DH / WRK / 07", "facility": "FAC-KA-HSN-DH",
                                              "scope": "Housekeeping of wards"}]
        self.assertEqual(X.service_sample(reused)["held"],
                         [{"ref": "SYN-KA-HSN-DH / WRK / 07", "reason": "shares-works-reference"}])

    def test_a_replay(self):
        again = self.assert_replay("b25-24", run_24, D24, between=lambda: run_24(cleaning=True))
        self.assertEqual(len(again["qualified"]), 2)


class TestB25_25(B25Case):
    """B25.25 Each state's weighted total reconciles to its buyers without moving weight off missing buyers."""

    def test_a_original(self):
        out = run_25()
        ka, ts = out["states"]["KA"], out["states"]["TS"]
        self.assertEqual((ka["weighted_total"], ka["covered_weight"], ka["missing"], ka["reconciles"]),
                         ("0.8200", "1.0000", [], True))
        self.assertEqual(ts["weighted_total"], "0.7500")
        self.assertEqual(out["unmatched_results"], ["TS:TS-HMWB"])
        self.assertEqual(digest(out), D25)

    def test_b_changed(self):
        original = run_25()
        out = run_25(drop_top=True)
        ka = out["states"]["KA"]
        self.assertEqual((ka["weighted_total"], ka["covered_weight"], ka["missing"], ka["missing_weight"],
                          ka["reconciles"]), ("0.3700", "0.5000", ["KA-PWD"], "0.5000", True))
        self.assertEqual(ka["rows"][1], {"buyer": "KA-PWD", "weight": "0.50", "ratio": None, "contribution": None})
        self.assertEqual(out["states"]["TS"], original["states"]["TS"])
        self.assertEqual(out["unmatched_results"], original["unmatched_results"])
        skew = dict(F.FRAMES, KA=dict(F.FRAMES["KA"], weights={"KA-PWD": "0.50", "KA-RDPR": "0.30"}))
        err = self.rejected(X.state_completeness, skew, F.results())
        self.assertEqual((err.reason, err.detail), ("weights-do-not-sum-to-one", {"state": "KA"}))

    def test_a_replay(self):
        again = self.assert_replay("b25-25", run_25, D25, between=lambda: run_25(drop_top=True))
        self.assertEqual(again["states"]["KA"]["weighted_total"], "0.8200")


class TestGroupB25_5(B25Case):
    """B25-5 Lots, legacy packages and names that recur across states stay as separate records with separate totals."""

    def test_group_check(self):
        out = run_g5()
        self.assertEqual(out["lot_keys"], ["KA|KA-PWD-DIV-HSN|PRJ-118|1", "KA|KA-PWD-DIV-HSN|PRJ-118|2",
                                           "TS|TS-RNB|PRJ-118|2"])
        self.assertEqual((out["ka_lot2_changes"], out["ka_lot2_closes"]), (1, "2026-12-02T17:00:00+05:30"))
        self.assertEqual((out["packages"], out["shared_codes"]), (3, {"IRR/PKG-23/2008": ["AP", "TS"]}))
        self.assertEqual((out["offices"], out["pending_review"][0]), (3, ["KA-PWD-HSN", "KA-PWD-MYS"]))
        self.assertEqual(out["state_totals"], {"KA": "0.8200", "TS": "0.7500"})
        alone = C.group5(cross_state=False)
        self.assertEqual((alone["ka_lot2_changes"], alone["packages"], alone["offices"]), (1, 2, 3))
        self.assert_group_replay("B25-5", run_g5, DG5, between=lambda: C.group5(cross_state=False))
