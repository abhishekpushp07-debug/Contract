"""B27 group 4 (Sikkim): A, B and A-prime runs on directories, wording, agencies, municipal posts, amendments."""
from v3.b27 import checks as C
from v3.b27 import fixtures as F
from v3.b27 import sikkim as S
from v3.b27.common import digest
from v3.b27.tests.base import B27Case

D16 = "07f1b7214cbb45131404d0840ef012bd62c5adae20872234128319541382f335"
D17 = "5b5c83912bd073f263861acd37291ed6895dfd9bb13875b6388fd8d982883c95"
D18 = "331598acf2075a60bccd53b941ba10c2d407b34eec12f672b4856b13b893abd0"
D19 = "5e381708a816b99581fb15cfb85caa1f589e87e0e5ce1a96151643fce9d886ec"
D20 = "b6f7b20599a6f9f6c82cab58575b9f8b027041a8cec286271cca4aa48ca3bd23"
DG4 = "cb8069c6a7a5bc2ca96df5a36db545bf488910ce2546d89f3c7d01df3191781f"


def run_16(successor=True):
    return S.directory_validity(F.sk_directories(successor), F.SK_ORDER, F.SK_AS_OF)


def run_17(printed="Mangan District"):
    return [S.district_wording(F.sk_infra_notice(printed), F.SK_CROSSWALK),
            S.district_wording(F.SK_INFRA_SIBLING, F.SK_CROSSWALK)]


def run_18(power_approval=False):
    return [S.signing_agency(F.tourism_invitation(power_approval), F.SK_ROSTER),
            S.signing_agency(F.POWER_INVITATION, F.SK_ROSTER)]


def run_19(repost=False):
    return S.municipal_postings(F.municipal_rows(repost), F.SK_PREDECESSORS)


def run_20(cites="SYN/RMD/GTK/2026-27/118"):
    return [S.resolve_by_parent(F.sk_amendment(cites), F.SK_REGISTER),
            S.resolve_by_parent(F.SK_SIBLING_AMENDMENT, F.SK_REGISTER)]


def run_g4():
    return C.group4()


class TestB27_16(B27Case):
    """B27.16 An old directory still online is not current until a dated successor record exists."""

    def test_a_original(self):
        out = run_16()
        self.assertEqual([(r["route"], r["valid_from"], r["valid_to"], r["status"]) for r in out["routes"]],
                         [("SK-DIR-LEGACY", "2016-04-01", "2022-02-15", "superseded"),
                          ("SK-DIR-CURRENT", "2022-02-15", None, "current"),
                          ("SK-DIR-MUNI", "2023-04-01", None, "current")])
        self.assertEqual((out["current"], out["coverage"]), (["SK-DIR-CURRENT"], "established"))
        self.assertEqual(digest(out), D16)

    def test_b_changed(self):
        original = run_16()
        out = run_16(successor=False)
        legacy = out["routes"][0]
        self.assertEqual((legacy["route"], legacy["online"], legacy["valid_to"], legacy["status"]),
                         ("SK-DIR-LEGACY", True, None, "legacy-successor-missing"))
        self.assertEqual((out["current"], out["coverage"], out["reason"]),
                         ([], "not-established", "no-dated-successor-directory"))
        self.assertEqual(out["routes"][1], original["routes"][2])
        pointerless = [dict(r, successor=None) for r in F.sk_directories(False)]
        self.assertEqual(S.directory_validity(pointerless, F.SK_ORDER, F.SK_AS_OF)["routes"][0]["status"],
                         "legacy-no-successor")

    def test_a_replay(self):
        again = self.assert_replay("b27-16", run_16, D16, between=lambda: run_16(successor=False))
        self.assertEqual(again["current"], ["SK-DIR-CURRENT"])


class TestB27_17(B27Case):
    """B27.17 The printed district stays verbatim; the crosswalk to today's name is a separate dated field."""

    def test_a_original(self):
        out, sibling = run_17()
        self.assertEqual(out, {"notice": "SYN/SK-RMD/EE-MGN/2026-27/05", "printed": "Mangan District",
                               "current": "SK-MGN", "status": "mapped",
                               "crosswalk": {"label": "Mangan", "order": "SYN-SK-BOUNDARY-ORDER-1",
                                             "effective": "2022-01-01"}})
        self.assertEqual(sibling["current"], "SK-NMC")
        self.assertEqual(digest(run_17()), D17)

    def test_b_changed(self):
        original = run_17()
        out, sibling = run_17("North Sikkim District")
        self.assertEqual((out["printed"], out["current"], out["status"]), ("North Sikkim District", "SK-MGN", "mapped"))
        self.assertEqual(out["crosswalk"]["label"], "North Sikkim")
        self.assertEqual(sibling, original[1])
        unknown = S.district_wording(F.sk_infra_notice("Upper Synthetic District"), F.SK_CROSSWALK)
        self.assertEqual((unknown["printed"], unknown["current"], unknown["status"]),
                         ("Upper Synthetic District", None, "unmapped"))

    def test_a_replay(self):
        again = self.assert_replay("b27-17", run_17, D17, between=lambda: run_17("North Sikkim District"))
        self.assertEqual(again[0]["printed"], "Mangan District")


class TestB27_18(B27Case):
    """B27.18 The signing tourism agency stays the buyer; a power utility in the approval block does not."""

    def test_a_original(self):
        out, sibling = run_18()
        self.assertEqual(out, {"invitation": "SYN/SK-TOUR/EE/2026-27/09", "buyer": "SK-TOUR", "buyer_kind": "tourism",
                               "trades": ["civil", "electrical"], "approvals": []})
        self.assertEqual(sibling["buyer"], "SK-POWER")
        self.assertEqual(digest(run_18()), D18)

    def test_b_changed(self):
        original = run_18()
        out, sibling = run_18(power_approval=True)
        self.assertEqual((out["buyer"], out["trades"]), ("SK-TOUR", ["civil", "electrical"]))
        self.assertEqual(out["approvals"], [{"role": "technical-approval", "body": "SK-POWER"}])
        self.assertEqual(sibling, original[1])
        stray = dict(F.tourism_invitation(), approvals=[{"role": "technical-approval", "by": "SE, Unknown Board"}])
        self.assertEqual(self.rejected(S.signing_agency, stray, F.SK_ROSTER).reason, "unregistered-approver")

    def test_a_replay(self):
        again = self.assert_replay("b27-18", run_18, D18, between=lambda: run_18(power_approval=True))
        self.assertEqual(again[0]["approvals"], [])


class TestB27_19(B27Case):
    """B27.19 Predecessor-mapped district labels merge reposts of one municipal bid into a single count."""

    def test_a_original(self):
        out = run_19()
        self.assertEqual(out["count"], 2)
        self.assertEqual([(b["district"], b["postings"], b["labels"]) for b in out["bids"]],
                         [("SK-GTK", ["SK-P1"], ["East Sikkim"]), ("SK-NMC", ["SK-P2"], ["Namchi"])])
        self.assertEqual(digest(out), D19)

    def test_b_changed(self):
        original = run_19()
        out = run_19(repost=True)
        self.assertEqual((out["count"], out["districts"]), (2, ["SK-GTK", "SK-NMC"]))
        self.assertEqual((out["bids"][0]["postings"], out["bids"][0]["labels"]),
                         (["SK-P1", "SK-P3"], ["East Sikkim", "Gangtok"]))
        self.assertEqual(out["bids"][1], original["bids"][1])
        undocumented = F.municipal_rows() + [dict(F.municipal_rows(True)[2], district_label="Synthetic Old Circle")]
        held = S.municipal_postings(undocumented, F.SK_PREDECESSORS)
        self.assertEqual((held["count"], held["held"][0]["reason"]), (2, "undocumented-district-label"))

    def test_a_replay(self):
        again = self.assert_replay("b27-19", run_19, D19, between=lambda: run_19(repost=True))
        self.assertEqual(again["count"], 2)


class TestB27_20(B27Case):
    """B27.20 A shared title is not enough: a cited parent pointing elsewhere or nowhere leaves the amendment open."""

    def test_a_original(self):
        out, sibling = run_20()
        self.assertEqual((out["status"], out["parent"]), ("resolved", "SYN/RMD/GTK/2026-27/118"))
        self.assertEqual(sibling["parent"], "SYN/RMD/GTK/2026-27/119")
        self.assertEqual(digest(run_20()), D20)

    def test_b_changed(self):
        original = run_20()
        out, sibling = run_20("SYN/RMD/GTK/2026-27/119")
        self.assertEqual((out["status"], out["parent"], out["reason"]),
                         ("unresolved", None, "reference-title-conflict"))
        self.assertEqual(out["title_candidates"], ["SYN/RMD/GTK/2026-27/118"])
        self.assertEqual(sibling, original[1])
        missing, _ = run_20("SYN/RMD/GTK/2026-27/128")
        self.assertEqual((missing["status"], missing["reason"]), ("unresolved", "cited-parent-not-in-register"))

    def test_a_replay(self):
        again = self.assert_replay("b27-20", run_20, D20, between=lambda: run_20("SYN/RMD/GTK/2026-27/119"))
        self.assertEqual(again[0]["status"], "resolved")


class TestGroupB27_4(B27Case):
    """B27-4 Old and new Sikkim district names resolve to the same geographies, never to extra ones."""

    def test_group_check(self):
        out = run_g4()
        self.assertEqual(out["geographies"], ["SK-GTK", "SK-MGN", "SK-NMC"])
        self.assertEqual((out["geography_count"], out["bids"]), (3, 2))
        self.assertEqual(out["labels"], ["East Sikkim", "Gangtok", "Namchi"])
        self.assertEqual((out["printed"], out["current_directory"]), ("North Sikkim District", ["SK-DIR-CURRENT"]))
        current = C.group4(old_labels=False)
        self.assertEqual((current["geographies"], current["bids"]), (out["geographies"], out["bids"]))
        self.assertEqual((out["tourism_buyer"], out["amendment_parent"]), ("SK-TOUR", "SYN/RMD/GTK/2026-27/118"))
        self.assert_group_replay("B27-4", run_g4, DG4, between=lambda: C.group4(old_labels=False))
