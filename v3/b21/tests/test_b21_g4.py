"""B21 group 4 (Uttarakhand): A, B and A-prime runs on synthetic rosters, bridges, boards, copies and amendments."""
from v3.b21 import checks as C
from v3.b21 import fixtures as F
from v3.b21 import uttarakhand as U
from v3.b21.common import digest
from v3.b21.tests.base import B21Case

D16 = "5b8df92192e5c50995c1cda971b1da7714ae374b00af8c3162f972fb78b94efb"
D17 = "a56a06c558433d56b10464fe85f1e4747ddb4c8a223fd70f8261f2ec1722bcfc"
D18 = "39f6dc058ffa3e64491dce2ff31a824b77606f4b4b06feb8835858e4637924f3"
D19 = "45088dee6e2d4b989d05261415fb438a48563992cb7ffd111a53b6a841fdc48a"
D20 = "1a1754b7f58ac1a569ad75a801446fc9bc9de1224a970d265873feeb56b32c38"
DG4 = "7a88ed2bb14724ded91c215e8509586d6e5f09c2222b25ad4a9faf789cd56c4a"


def run_16(remove=()):
    return U.buyer_roster(F.UK_ROSTER, F.uk_portal(remove))


def run_17(site=True):
    return [U.bridge_district(F.bridge_project(site), F.UK_DISTRICTS, F.NAMED_BRIDGES),
            U.bridge_district(F.WATER_PROJECT, F.UK_DISTRICTS, F.NAMED_BRIDGES)]


def run_18(reuse=False):
    return U.board_contracts(F.reservoir_notices(reuse))


def run_19(late=False):
    return U.district_copies(F.uk_uploads(late))


def run_20(final_digit="1"):
    return [U.amendment_match(F.uk_amendment(final_digit), F.UK_CANDIDATES),
            U.amendment_match(F.UK_SIBLING_AMENDMENT, F.UK_CANDIDATES)]


def run_g4():
    return C.group4()


class TestB21_16(B21Case):
    """B21.16 An Uttarakhand department absent from the portal directory stays in the buyer roster."""

    def test_a_original(self):
        out = run_16()
        self.assertEqual((out["departments"], out["matched"]), (["UK-IRR", "UK-JS", "UK-PWD"], 3))
        self.assertEqual((out["queue"], out["absent_from_portal"]), ({"UK-JS": ["UK-JS-EE-NTL"]}, ["UK-JS"]))
        self.assertEqual(digest(out), D16)

    def test_b_changed(self):
        original = run_16()
        out = run_16(remove=("UK-IRR-EE-HDW",))
        self.assertEqual(out["departments"], ["UK-IRR", "UK-JS", "UK-PWD"])
        self.assertEqual(out["matched"], 2)
        self.assertEqual(out["queue"], {"UK-IRR": ["UK-IRR-EE-HDW"], "UK-JS": ["UK-JS-EE-NTL"]})
        self.assertEqual(out["absent_from_portal"], ["UK-IRR", "UK-JS"])
        self.assertEqual(len(out["rows"]), 4)
        self.assertIn({"dept": "UK-IRR", "office": "UK-IRR-EE-HDW", "status": "unmatched-portal"}, out["rows"])
        self.assertEqual([r for r in out["rows"] if r["dept"] == "UK-PWD"],
                         [r for r in original["rows"] if r["dept"] == "UK-PWD"])
        moved = [dict(r, dept="UK-IRR") if r["office_id"] == "UK-PWD-EE-PTH" else r for r in F.uk_portal()]
        err = self.rejected(U.buyer_roster, F.UK_ROSTER, moved)
        self.assertEqual((err.reason, err.detail["office"]), ("department-conflict", "UK-PWD-EE-PTH"))

    def test_a_replay(self):
        run_16(remove=("UK-IRR-EE-HDW",))
        again = self.assert_replay("b21-16", run_16, D16)
        self.assertEqual(again["matched"], 3)


class TestB21_17(B21Case):
    """B21.17 A bridge name without location evidence leaves its district unresolved."""

    def test_a_original(self):
        bridge, water = run_17()
        self.assertEqual((bridge["district"], bridge["status"], bridge["citation"]["page"]),
                         ("UK-D-BGS", "resolved-by-schedule", 3))
        self.assertEqual((water["district"], water["citation"]["page"], water["name_candidates"]),
                         ("UK-D-NTL", 4, ["UK-D-ALM"]))
        self.assertEqual(digest(run_17()), D17)

    def test_b_changed(self):
        original = run_17()
        bridge, water = run_17(site=False)
        self.assertEqual((bridge["district"], bridge["status"], bridge["citation"]),
                         (None, "unresolved-no-site-evidence", None))
        self.assertEqual(bridge["name_candidates"], ["UK-D-ALM", "UK-D-BGS", "UK-D-PTH"])
        self.assertEqual(water, original[1])
        single = U.bridge_district(F.bridge_project(False), F.UK_DISTRICTS, {"Ramganga Motor Bridge": ["UK-D-BGS"]})
        self.assertEqual((single["district"], single["name_candidates"]), (None, ["UK-D-BGS"]))
        two = F.bridge_project()
        two["schedule"].append({"page": 5, "text": "Site: approach road, District Almora."})
        err = self.rejected(U.bridge_district, two, F.UK_DISTRICTS, F.NAMED_BRIDGES)
        self.assertEqual((err.reason, err.detail["districts"]), ("conflicting-site-clauses", ["UK-D-ALM", "UK-D-BGS"]))

    def test_a_replay(self):
        run_17(site=False)
        again = self.assert_replay("b21-17", run_17, D17)
        self.assertEqual(again[0]["district"], "UK-D-BGS")


class TestB21_18(B21Case):
    """B21.18 Two boards procuring at one reservoir keep distinct drinking-water and energy contracts."""

    def test_a_original(self):
        out = run_18()
        self.assertEqual([(c["board"], c["number"], c["service"]) for c in out["contracts"]],
                         [("UK-JS", "JS/NTL/2026/02", "drinking-water"), ("UK-JS", "JS/TEH/2026/07", "drinking-water"),
                          ("UK-UJVNL", "UJVN/TEH/2026/19", "energy")])
        self.assertEqual((out["count"], out["by_reservoir"]["Tehri"], out["shared_numbers"]),
                         (3, ["UK-JS", "UK-UJVNL"], {}))
        self.assertEqual(digest(out), D18)

    def test_b_changed(self):
        original = run_18()
        out = run_18(reuse=True)
        self.assertEqual(out["count"], 3)
        self.assertEqual(out["shared_numbers"], {"JS/TEH/2026/07": ["UK-JS", "UK-UJVNL"]})
        energy = out["contracts"][2]
        self.assertEqual((energy["board"], energy["number"], energy["reservoir"], energy["service"]),
                         ("UK-UJVNL", "JS/TEH/2026/07", "Tehri", "energy"))
        self.assertNotEqual(energy["key"], out["contracts"][1]["key"])
        self.assertEqual(out["contracts"][:2], original["contracts"][:2])
        clash = F.reservoir_notices() + [dict(F.reservoir_notices()[0], id="SYN-UK-JS-0040", service="energy")]
        self.assertEqual(self.rejected(U.board_contracts, clash).reason, "number-conflict-within-board")

    def test_a_replay(self):
        run_18(reuse=True)
        again = self.assert_replay("b21-18", run_18, D18)
        self.assertEqual(again["shared_numbers"], {})


class TestB21_19(B21Case):
    """B21.19 A district copy of a municipal invitation keeps the municipality's reference and date."""

    def test_a_original(self):
        out = run_19()
        self.assertEqual(out["invitations"], [{"issuer": "UK-NN-DDN", "ref": "NND/CE/2026-27/58", "issued_on": "2026-11-17"},
                                              {"issuer": "UK-NPP-MSR", "ref": "NPPM/2026/12", "issued_on": "2026-11-18"}])
        self.assertEqual([(e["upload"], e["uploaded_on"]) for e in out["events"]],
                         [("SYN-UK-UPL-01", "2026-11-19"), ("SYN-UK-UPL-02", "2026-11-20")])
        self.assertEqual(digest(out), D19)

    def test_b_changed(self):
        original = run_19()
        out = run_19(late=True)
        self.assertEqual(out["invitations"], original["invitations"])
        self.assertEqual(out["events"][0]["uploaded_on"], "2027-02-10")
        self.assertEqual(out["events"][1], original["events"][1])
        early = F.uk_uploads()
        early[0]["uploaded_on"] = "2026-11-10"
        self.assertEqual(self.rejected(U.district_copies, early).reason, "upload-before-issue")

    def test_a_replay(self):
        run_19(late=True)
        again = self.assert_replay("b21-19", run_19, D19)
        self.assertEqual(again["events"][0]["uploaded_on"], "2026-11-19")


class TestB21_20(B21Case):
    """B21.20 An amendment with a conflicting tender number stays unmatched despite the same project title."""

    def test_a_original(self):
        main, sibling = run_20()
        self.assertEqual((main["cited"], main["match"], main["status"]),
                         ("2026_PWDUK_118540_1", "2026_PWDUK_118540_1", "matched-by-tender-id"))
        self.assertEqual(sibling["match"], "2026_PWDUK_118544_1")
        self.assertEqual(digest(run_20()), D20)

    def test_b_changed(self):
        original = run_20()
        main, sibling = run_20(final_digit="2")
        self.assertEqual((main["cited"], main["match"], main["status"], main["title_only_candidates"]),
                         ("2026_PWDUK_118540_2", None, "unmatched-tender-id-conflict", ["2026_PWDUK_118540_1"]))
        self.assertEqual(sibling, original[1])
        bare = dict(F.uk_amendment(), body="Amendment No. 1: completion period revised.")
        self.assertEqual(self.rejected(U.amendment_match, bare, F.UK_CANDIDATES).reason, "cited-tender-id-not-single")

    def test_a_replay(self):
        run_20(final_digit="2")
        again = self.assert_replay("b21-20", run_20, D20)
        self.assertEqual(again[0]["match"], "2026_PWDUK_118540_1")


class TestGroupB21_4(B21Case):
    """B21-4 A project name alone cannot prove its district."""

    def test_group_check(self):
        out = run_g4()
        self.assertEqual(out["bridge"], [None, "unresolved-no-site-evidence"])
        self.assertEqual(out["bridge_candidates"], ["UK-D-ALM", "UK-D-BGS", "UK-D-PTH"])
        self.assertEqual((out["water"], out["water_name_candidates"]), (["UK-D-NTL", 4], ["UK-D-ALM"]))
        self.assertEqual(out["amendment"], [None, ["2026_PWDUK_118540_1"]])
        self.assertEqual((out["copy_issuers"], out["contracts"]), (["UK-NN-DDN", "UK-NPP-MSR"], 3))
        self.assertEqual(C.group4(site=True)["bridge"], ["UK-D-BGS", "resolved-by-schedule"])
        self.assert_group_replay("B21-4", run_g4, DG4)
