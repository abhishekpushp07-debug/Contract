"""B09 group 3 (electricity and renewables): A, B and A-prime runs on synthetic power routes, notices and packages."""
from v3.b09 import fixtures as F
from v3.b09 import power as P
from v3.b09.common import digest
from v3.b09.tests.base import B09Case

D11 = "66b5f6776f3f7c13bee303f1818fdd072cf03b73b172228fc388acf518e7e116"
D12 = "c58ad9b6903a32af0f11ed62d13c4398ea12d814ed11c82f0cec162d94ec6a88"
D13 = "886c69d9fdf205ddc76951700e85f847dbe25205731b5ccabb2c0f5b544a2b5c"
D14 = "6caeaf8d42accb90b89abf398e9f57f3f972ee2b7bde94b07cd8004f8a8964c7"
D15 = "2b729aef2131e8d4e8ef8e0ab48c7215eae48c13068cb4b1cb0011e6e4d8ec1e"
DG3 = "102992924e89709c196395e64e0f63136e9a36929a7bbe790332cfa5ade27a46"


def run_11(drop=False, observations=None):
    return P.power_checklist(F.POWER_COMPANIES, F.POWER_TERMS, observations or F.power_observations(drop), F.AT)


def run_12(developer="Developer Alpha Renewables (synthetic)", rows=None):
    return P.solicitation_parties(rows or F.solicitations(developer))


def run_13(other=False, notices=None):
    return P.power_notice(notices or F.power_notices(other), F.POWER_TERMS, F.AT)


def run_14(line=False, projects=None):
    return P.asset_class(projects or F.power_projects(line))


def run_15(reuse=False, extensions=None):
    return P.plant_extension(F.power_packages(reuse), extensions or F.EXTENSIONS)


def run_g3(located=True):
    return P.substation_view((F.POWER_COMPANIES, F.POWER_TERMS, F.power_observations(), F.AT),
                             F.power_notices(located=located), F.power_projects(), (F.power_packages(), F.EXTENSIONS))


class TestB09_11(B09Case):
    """B09.11 Three power companies, two routes each, every route with its own grant and dated look."""

    def test_a_original(self):
        out = run_11()
        self.assertEqual({c: v["status"] for c, v in out.items()},
                         {"NTPC": "evidenced", "NHPC": "evidenced", "POWERGRID": "evidenced"})
        self.assertEqual(out["NHPC"]["routes"]["amendment"]["last_check"], "2026-12-03")
        self.assertEqual(out["POWERGRID"]["routes"]["invitation"]["permission"], "granted")
        self.assertEqual(digest(out), D11)

    def test_b_changed(self):
        original = run_11()
        out = run_11(drop=True)
        amd = out["NHPC"]["routes"]["amendment"]
        self.assertEqual((amd["status"], amd["last_check"], out["NHPC"]["status"], out["NHPC"]["gaps"]),
                         ("unobserved", None, "gap", ["amendment-unobserved"]))
        self.assertEqual(out["NHPC"]["routes"]["invitation"], original["NHPC"]["routes"]["invitation"])
        self.assertEqual((out["NTPC"], out["POWERGRID"]), (original["NTPC"], original["POWERGRID"]))
        borrowed = F.power_observations(True) + [{"id": "OBS-NTPC-AMD", "company": "NHPC", "route": "amendment",
                                                  "date": "2026-12-02"}]
        err = self.rejected(run_11, observations=borrowed)
        self.assertEqual((err.reason, err.detail["companies"]), ("evidence-reused", ["NHPC", "NTPC"]))

    def test_a_replay(self):
        self.assert_replay("b09-11", run_11, D11, changed=lambda: run_11(drop=True))


class TestB09_12(B09Case):
    """B09.12 Procurer is the inviting authority that signs; the developer is kept as a project party."""

    def test_a_original(self):
        out = run_12()
        rfs = out["RFS-SYN-2026-07"]
        self.assertEqual((rfs["procurer"], rfs["project_parties"]),
                         ("REIA-ONE (synthetic implementing agency)",
                          [{"role": "developer", "name": "Developer Alpha Renewables (synthetic)"}]))
        self.assertEqual(out["RFS-SYN-2026-09"]["procurer"], "UTIL-TWO (synthetic)")
        self.assertEqual(digest(out), D12)

    def test_b_changed(self):
        original = run_12()
        out = run_12("Developer Gamma Solar (synthetic)")
        rfs = out["RFS-SYN-2026-07"]
        self.assertEqual(rfs["project_parties"], [{"role": "developer", "name": "Developer Gamma Solar (synthetic)"}])
        self.assertEqual((rfs["procurer"], rfs["procurer_key"]),
                         (original["RFS-SYN-2026-07"]["procurer"], original["RFS-SYN-2026-07"]["procurer_key"]))
        self.assertEqual(out["RFS-SYN-2026-09"], original["RFS-SYN-2026-09"])
        silent = F.solicitations("Developer Gamma Solar (synthetic)")
        silent[0]["text"] = silent[0]["text"].replace("Inviting authority: ", "Issued for: ")
        err = self.rejected(run_12, rows=silent)
        self.assertEqual((err.reason, err.detail["solicitation"]), ("inviting-authority-unstated", "RFS-SYN-2026-07"))

    def test_a_replay(self):
        self.assert_replay("b09-12", run_12, D12, changed=lambda: run_12("Developer Gamma Solar (synthetic)"))


class TestB09_13(B09Case):
    """B09.13 Utility and reference come from the signed notice; substation and district from the schedule."""

    def test_a_original(self):
        out = run_13()
        pg = out["PG-NIT-118"]
        self.assertEqual((pg["utility"], pg["reference"], pg["substation"], pg["district"]),
                         ("POWERGRID", "SYN/PG/SR2/2026/118", "Substation Kappa 400/220 kV (synthetic)", "District S"))
        self.assertEqual(pg["hq"]["district"], "District Q")
        self.assertEqual(digest(out), D13)

    def test_b_changed(self):
        original = run_13()
        out = run_13(other=True)
        pg = out["PG-NIT-118"]
        self.assertEqual((pg["substation"], pg["district"]), ("Substation Lambda 220/132 kV (synthetic)", "District T"))
        self.assertEqual((pg["utility"], pg["reference"], pg["hq"]),
                         ("POWERGRID", "SYN/PG/SR2/2026/118", original["PG-NIT-118"]["hq"]))
        self.assertEqual(out["NTPC-NIT-221"], original["NTPC-NIT-221"])
        blocked = F.power_notices(True)
        blocked[0]["url"] = "https://pgrid.invalid/archive/118"
        err = self.rejected(run_13, notices=blocked)
        self.assertEqual((err.reason, err.detail["rights"]), ("not-permitted", "no_grant"))

    def test_a_replay(self):
        self.assert_replay("b09-13", run_13, D13, changed=lambda: run_13(other=True))


class TestB09_14(B09Case):
    """B09.14 Line items set grid or generation; a station at the far end is only an endpoint."""

    def test_a_original(self):
        out = run_14()
        self.assertEqual({k: v["class"] for k, v in out.items()}, {"PRJ-LINE": "grid", "PRJ-UNIT2": "generation"})
        self.assertEqual(out["PRJ-LINE"]["endpoints"], ["Generating Station G (synthetic)",
                                                        "Substation Kappa (synthetic)"])
        self.assertEqual(digest(out), D14)

    def test_b_changed(self):
        original = run_14()
        out = run_14(line=True)
        self.assertEqual((out["PRJ-UNIT2"]["class"], out["PRJ-UNIT2"]["basis"], out["PRJ-UNIT2"]["endpoints"]),
                         ("grid", "Stringing of 220 kV transmission line (synthetic)",
                          ["Generating Station G unit 2 (synthetic)"]))
        self.assertEqual(out["PRJ-LINE"], original["PRJ-LINE"])
        mixed = F.power_projects(True)
        mixed[1]["items"].append("Installation of steam turbine unit 2 (synthetic)")
        err = self.rejected(run_14, projects=mixed)
        self.assertEqual((err.reason, err.detail["project"]), ("mixed-assets", "PRJ-UNIT2"))

    def test_a_replay(self):
        self.assert_replay("b09-14", run_14, D14, changed=lambda: run_14(line=True))


class TestB09_15(B09Case):
    """B09.15 Extensions join on unit, plant and package, so a reused number elsewhere keeps its date."""

    def test_a_original(self):
        out = run_15()
        self.assertEqual({k: v["close"] for k, v in out.items()},
                         {"NTPC-WR/Plant Sigma/PKG-07": "2027-01-05", "NTPC-WR/Plant Tau/PKG-09": "2026-12-20"})
        self.assertEqual([v["source"] for v in out["NTPC-WR/Plant Sigma/PKG-07"]["versions"]],
                         ["original", "SYN-CORR-1"])
        self.assertEqual(digest(out), D15)

    def test_b_changed(self):
        original = run_15()
        out = run_15(reuse=True)
        self.assertEqual(out["NTPC-WR/Plant Tau/PKG-07"], {"close": "2026-12-20", "versions": [
            {"close": "2026-12-20", "source": "original"}]})
        self.assertEqual(out["NTPC-WR/Plant Sigma/PKG-07"], original["NTPC-WR/Plant Sigma/PKG-07"])
        loose = [dict(F.EXTENSIONS[0], plant=None)]
        err = self.rejected(run_15, True, loose)
        self.assertEqual((err.reason, err.detail["extension"]), ("extension-without-plant", "SYN-CORR-1"))

    def test_a_replay(self):
        self.assert_replay("b09-15", run_15, D15, changed=lambda: run_15(reuse=True))


class TestGroupB09_3(B09Case):
    """B09-3 An unlocated schedule leaves substation and district empty rather than borrowing the HQ."""

    def test_group_scenario(self):
        out = run_g3()
        pg = out["notices"]["PG-NIT-118"]
        self.assertEqual((pg["substation"], pg["district"], pg["hq_district_used"], pg["utility_routes"]),
                         ("Substation Kappa 400/220 kV (synthetic)", "District S", False, "evidenced"))
        self.assertEqual(out["assets"], {"PRJ-LINE": "grid", "PRJ-UNIT2": "generation"})
        self.assertEqual(out["closes"]["NTPC-WR/Plant Tau/PKG-09"], "2026-12-20")
        bare = run_g3(located=False)
        self.assertEqual((bare["notices"]["PG-NIT-118"]["substation"], bare["notices"]["PG-NIT-118"]["district"],
                          bare["notices"]["PG-NIT-118"]["status"]), (None, None, "unstated"))
        self.assertEqual(bare["unlocated"], ["PG-NIT-118"])
        self.assertEqual(bare["notices"]["NTPC-NIT-221"], out["notices"]["NTPC-NIT-221"])
        self.assert_review("B09-3", run_g3, lambda: run_g3(False),
                           ["notices.PG-NIT-118.district", "notices.PG-NIT-118.status",
                            "notices.PG-NIT-118.substation", "unlocated"])
        self.assert_replay("b09-g3", run_g3, DG3, changed=lambda: run_g3(False))
