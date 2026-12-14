"""B17 group 1 (dated Gujarat accounts): A, B and A-prime runs on synthetic grants, orders, charts, offices and issuers."""
from v3.b17 import accounts as A
from v3.b17 import fixtures as F
from v3.b17.common import Ledger, digest
from v3.b17.tests.base import B17Case

D01 = "fe553ba8647fc83c3f2100e4194d6916bd512af2092030a42f63cbfc2d95e5bc"
D02 = "17598a4e60aab1185b6d85681bab37032023be730569068408cd316620f59e73"
D03 = "0f4f397fc580032cbd5f62ab465dbab91ffc49d686e28254bfc0bce400778638"
D04 = "0ce1533c8f83c03b878c6b9bde5afd39189c201fde72400cd83f2fe77fafa97d"
D05 = "99152608f665cc10e56fa9688b3216c0cae24cca164275172430cdbefadfd1ef"
DG1 = "851b36745783997a6c89e3b10e1bfe8d25a6f9f065ebc88e44c485a18f873eac"
DEPS = {h["id"]: h["name"] for h in F.baseline_headings()}


def run_01(replace=None):
    return A.seed_register(F.grant_rows(replace))


def run_02(drop_split_date=False, reviewed=()):
    return A.reconcile(F.baseline_headings(), F.allocation_orders(drop_split_date), F.gad_directory(), reviewed)


def run_03(collide=None):
    return A.map_subsidiaries(DEPS, F.subsidiaries(collide), F.CHARTS, F.GROUP_SIZES)


def run_04(cast_001=False):
    return A.register_offices(F.office_rows(cast_001), F.OFFICE_BASELINE)


def run_05(smimer_issuer="ISS-SMIMER"):
    return A.district_register(F.district_rows(), F.local_bodies(), F.local_notices(smimer_issuer), run_04())


def run_g1():
    register = run_04()
    return A.works_check(register, F.WORKS_NOTICES, run_05())


class TestB17_01(B17Case):
    """B17.01 Grants 1-108 appear exactly once across 26 departments and the legislature, 93 printed after 95."""

    def test_a_original(self):
        out = run_01()
        self.assertEqual((out["rows"], out["accounted"], out["flags"]), (108, True, []))
        self.assertEqual(out["kinds"], {"department": 26, "legislature": 1})
        self.assertEqual(out["printed_inversions"], [[95, 93]])
        self.assertEqual(out["grants"]["93"], [{"page": 8, "position": 11, "heading_id": "GJ-H-23"}])
        self.assertEqual(out["grants"]["95"], [{"page": 8, "position": 10, "heading_id": "GJ-H-23"}])
        self.assertEqual(sorted(int(g) for g in out["grants"]), list(range(1, 109)))
        self.assertEqual(out["headings"]["GJ-H-27"], {"name": "Gujarat Legislature Secretariat",
                                                      "kind": "legislature", "grants": [108]})
        self.assertEqual(digest(out), D01)

    def test_b_changed(self):
        original = run_01()
        out = run_01(replace=(93, 95))
        self.assertEqual(out["rows"], 108)  # the total alone would still look right
        self.assertFalse(out["accounted"])
        self.assertEqual(out["flags"], [{"flag": "missing-grant", "grants": [93]},
                                        {"flag": "repeated-grant", "grants": [95]}])
        self.assertNotIn("93", out["grants"])
        self.assertEqual(out["grants"]["95"], [{"page": 8, "position": 10, "heading_id": "GJ-H-23"},
                                               {"page": 8, "position": 11, "heading_id": "GJ-H-23"}])
        self.assertEqual({k: v for k, v in out["grants"].items() if k not in ("93", "95")},
                         {k: v for k, v in original["grants"].items() if k not in ("93", "95")})
        self.assertEqual(out["kinds"], original["kinds"])

    def test_a_replay(self):
        again = self.assert_replay("b17-01", run_01, D01)
        self.assertTrue(again["accounted"])


class TestB17_02(B17Case):
    """B17.02 Each rename, split, merger and addition is a dated link with its order paragraph; the rest stays visible."""

    def test_a_original(self):
        out = run_02()
        self.assertEqual([(l["kind"], l["effective"], l["para"]) for l in out["log"]],
                         [("rename", "2025-04-01", "2"), ("split", "2025-06-01", "4"), ("merger", "2025-09-15", "3"),
                          ("addition", "2026-01-01", "6")])
        self.assertEqual([(l["old"], l["new"]) for l in out["links"]],
                         [("GJ-H-21", "GJ-N-01"), ("GJ-H-16", "GJ-N-02"), ("GJ-H-16", "GJ-N-03"),
                          ("GJ-H-14", "GJ-N-04"), ("GJ-H-15", "GJ-N-04"), (None, "GJ-N-05")])
        self.assertEqual((len(out["current"]), out["review"], out["unmatched_headings"]), (28, [], []))
        self.assertEqual(out["pending"], [{"item": "GJ-N-05", "why": "addition"},
                                          {"item": F.UNLISTED_DIRECTORY_NAME, "why": "unmatched-directory-name"}])
        seen = run_02(reviewed=("GJ-N-05",))
        self.assertEqual((seen["pending"], seen["reviewed"]),
                         ([{"item": F.UNLISTED_DIRECTORY_NAME, "why": "unmatched-directory-name"}],
                          [{"item": "GJ-N-05", "why": "addition"}]))
        self.assertEqual(digest(out), D02)

    def test_b_changed(self):
        original = run_02()
        out = run_02(drop_split_date=True)
        self.assertEqual(out["review"], [{"order": "SYN-GAD-ALLOC-2025-03", "para": "4", "kind": "split",
                                          "from": ["GJ-H-16"], "successors": ["GJ-N-02", "GJ-N-03"],
                                          "reason": "missing-effective-date"}])
        self.assertIn("GJ-H-16", out["current"])
        self.assertNotIn("GJ-N-02", out["current"])
        self.assertEqual([p for p in out["pending"] if p["item"] == "GJ-H-16"],
                         [{"item": "GJ-H-16", "why": "heading-not-in-directory"},
                          {"item": "GJ-H-16", "why": "missing-effective-date"}])
        self.assertEqual(out["unmatched_directory"], ["Narmada, Water Resources and Kalpsar Department",
                                                      F.UNLISTED_DIRECTORY_NAME, "Water Supply Department"])
        self.assertEqual([l for l in out["links"]], [l for l in original["links"] if l["kind"] != "split"])
        self.assertEqual([l for l in out["log"]], [l for l in original["log"] if l["kind"] != "split"])

    def test_a_replay(self):
        again = self.assert_replay("b17-02", run_02, D02)
        self.assertEqual(len(again["links"]), 6)


class TestB17_03(B17Case):
    """B17.03 Every parent has a dated chart or a gap; GUVNL and its six subsidiaries stay distinct."""

    def test_a_original(self):
        out = run_03()
        self.assertEqual(out["groups"]["GUVNL"], {"children": ["DGVCL", "GETCO", "GSECL", "MGVCL", "PGVCL", "UGVCL"],
                                                  "expected": 6, "distinct": True})
        self.assertEqual((len(out["entities"]), out["review"]), (16, []))
        self.assertEqual(out["entities"]["MGVCL"]["path"], ["GJ-H-04", "GUVNL", "MGVCL"])
        self.assertEqual(out["parents"]["GUVNL"], dict(F.CHARTS["GUVNL"], state="dated-chart"))
        self.assertEqual(out["parents"]["GJ-H-01"], {"state": "gap", "reason": "no-dated-chart"})
        self.assertEqual(out["counts"], {"dated-chart": 4, "gap": 24})
        self.assertEqual(sorted(out["parents"]), sorted(list(DEPS) + ["GUVNL"]))
        self.assertEqual(digest(out), D03)

    def test_b_changed(self):
        original = run_03()
        out = run_03(collide="MGVCL")
        self.assertEqual(out["review"], [{"id": "GUVNL", "name": "Madhya Gujarat Vij Company Limited",
                                          "reason": "id-collision", "with": "Gujarat Urja Vikas Nigam Limited"}])
        self.assertEqual(out["entities"]["GUVNL"], original["entities"]["GUVNL"])
        self.assertEqual(out["groups"]["GUVNL"]["children"], ["DGVCL", "GETCO", "GSECL", "PGVCL", "UGVCL"])
        self.assertFalse(out["groups"]["GUVNL"]["distinct"])
        self.assertEqual({k: v for k, v in out["entities"].items()},
                         {k: v for k, v in original["entities"].items() if k != "MGVCL"})
        self.assertEqual(out["parents"], original["parents"])

    def test_a_replay(self):
        again = self.assert_replay("b17-03", run_03, D03)
        self.assertTrue(again["groups"]["GUVNL"]["distinct"])


class TestB17_04(B17Case):
    """B17.04 158 VLC and 70 forest codes keyed literally; 001, GO-1, D-54 and D-89 survive without city merging."""

    def test_a_original(self):
        out = run_04()
        self.assertEqual((out["counts"], out["state"], out["review"]), ({"FOREST": 70, "VLC": 158}, "baseline-matched", []))
        for key in ("VLC:001", "FOREST:GO-1", "VLC:D-54", "VLC:D-89"):
            self.assertIn(key, out["offices"])
        self.assertNotIn("VLC:1", out["offices"])
        self.assertEqual((out["offices"]["VLC:D-54"]["jurisdiction"], out["offices"]["VLC:D-89"]["jurisdiction"]),
                         ("Ahmedabad city", "Ahmedabad district"))
        self.assertEqual(out["offices"]["VLC:D-54"]["postal_city"], out["offices"]["VLC:D-89"]["postal_city"])
        self.assertEqual(out["by_city"]["Gandhinagar"], ["FOREST:GO-1", "VLC:001"])
        self.assertTrue({"VLC:D-54", "VLC:D-89"} <= set(out["by_city"]["Ahmedabad"]))
        self.assertEqual(digest(out), D04)

    def test_b_changed(self):
        original = run_04()
        out = run_04(cast_001=True)
        self.assertEqual(out["review"], [{"system": "VLC", "source_text": "001", "imported": 1,
                                          "reason": "code-not-literal"}])
        self.assertEqual((out["counts"], out["state"]), ({"FOREST": 70, "VLC": 157}, "review"))
        self.assertEqual(out["baseline_mismatch"], [{"system": "VLC", "baseline": 158, "observed": 157}])
        self.assertNotIn("VLC:1", out["offices"])
        self.assertEqual(out["offices"], {k: v for k, v in original["offices"].items() if k != "VLC:001"})

    def test_a_replay(self):
        again = self.assert_replay("b17-04", run_04, D04)
        self.assertEqual(again["counts"]["VLC"], 158)


class TestB17_05(B17Case):
    """B17.05 Every district has pages and offices or a named gap; SMIMER keeps its own issuer under Surat."""

    def test_a_original(self):
        out = run_05()
        self.assertEqual({d: v["gaps"] for d, v in out["districts"].items()},
                         {"DIST-AHM": [], "DIST-SRT": [], "DIST-VAD": [], "DIST-RJT": [], "DIST-DNG": ["no-archive"],
                          "DIST-KUT": ["no-offices"]})
        self.assertEqual(out["chains"]["ISS-SMIMER"], ["DIST-SRT", "ISS-SMC", "ISS-SMIMER"])
        self.assertEqual((out["nodes"]["ISS-SMIMER"]["kind"], out["nodes"]["ISS-SMIMER"]["parent"]),
                         ("institution", "ISS-SMC"))
        self.assertEqual(out["notices_by_issuer"]["ISS-SMIMER"], ["N-SMIMER-Q6793"])
        self.assertEqual(out["notices_by_issuer"]["ISS-SMC"], ["N-SMC-W3", "N-SMC-W4"])
        self.assertEqual(out["review"], [])
        self.assertEqual(digest(out), D05)

    def test_b_changed(self):
        original = run_05()
        out = run_05(smimer_issuer="ISS-SMC")
        self.assertEqual(out["review"], [{"notice": "N-SMIMER-Q6793", "reason": "issuer-reassigned",
                                          "assigned": "ISS-SMC", "printed": "ISS-SMIMER"}])
        self.assertEqual(out["notices_by_issuer"], original["notices_by_issuer"])
        self.assertEqual((out["nodes"], out["districts"], out["chains"]),
                         (original["nodes"], original["districts"], original["chains"]))

    def test_a_replay(self):
        again = self.assert_replay("b17-05", run_05, D05)
        self.assertEqual(again["notices_by_issuer"]["ISS-SMIMER"], ["N-SMIMER-Q6793"])


class TestGroupB17_1(B17Case):
    """B17-1 City and district works keep distinct VLC codes under one postal city; replay is unchanged."""

    def test_group_check(self):
        out = run_g1()
        self.assertEqual(out["resolved"], {"N-RB-CITY-01": "VLC:D-54", "N-RB-DIST-01": "VLC:D-89",
                                           "N-RB-CAP-01": "VLC:001"})
        self.assertEqual(out["distinct_per_city"]["Ahmedabad"], ["VLC:D-54", "VLC:D-89"])
        self.assertEqual(out["jurisdictions"], {"VLC:001": "Gandhinagar capital area", "VLC:D-54": "Ahmedabad city",
                                                "VLC:D-89": "Ahmedabad district"})
        self.assertEqual(out["district_offices"]["DIST-KUT"], 0)
        cast = run_04(cast_001=True)  # a cast import loses 001 loudly and leaves the city and district works alone
        self.assertEqual(self.rejected(A.office_for, cast, "VLC", "001").reason, "unknown-office-code")
        self.assertEqual(self.rejected(A.office_for, cast, "VLC", "1").reason, "unknown-office-code")
        self.assertEqual([A.office_for(cast, "VLC", c) for c in ("D-54", "D-89")], ["VLC:D-54", "VLC:D-89"])
        self.assertEqual(digest(out), DG1)
        ledger = Ledger(self.tmpdir() / "g1.jsonl")
        self.assertEqual(ledger.put("b17-g1", out), "written")
        before = ledger.bytes()
        self.assertEqual(ledger.put("b17-g1", run_g1()), "duplicate")
        self.assertEqual(ledger.bytes(), before)
