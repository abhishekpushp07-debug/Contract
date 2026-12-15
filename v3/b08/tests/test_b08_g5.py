"""B08 group 5 (urban and other infrastructure): A, B and A-prime runs on synthetic metro, warehouse and roster inputs."""
from v3.b08 import fixtures as F
from v3.b08 import urban as U
from v3.b08.common import digest
from v3.b08.tests.base import B08Case

D21 = "ea96dc6be3ba70b5399285201d58a1aa0e7492061e2400298f719b69e57b41bb"
D22 = "d658bd1ba33e9bb4874eb88f878f2286461bc1351fadb15ac9e659a267f7f5e2"
D23 = "93f868184bc1a88fefeda44b60b6cd3e7872e2e82c1ee3cbe242f9190f17caa2"
D24 = "3acd2ee22b1510b8879fc587aaf4f2cd66aa1942e0c0b416532b49c5166cb5bd"
D25 = "4f78dbc7a2f7b6e024045b5e777868617fec298e4edd836da4650fc7503cbcb7"
DG5 = "349b30f0945e3bffd61c4f26a40d0b8be13b16a37191c58da9779fbab5e438d6"
UNSIGNED = {"id": "MRC-A-UG04", "package": "UG-04 (synthetic)", "signature": None,
            "financing": [{"body": "Government of India", "role": "equity", "share": "50%"},
                          {"body": "State A Government", "role": "equity", "share": "50%"}]}


def run_21(central=False, rfps=None):
    return U.metro_issuers(rfps or F.metro_rfps(central), F.METRO_EDITION, F.METRO_SIGNATURES)


def run_22(replace=False, versions=None):
    return U.handling_roles(versions or F.handling_versions(replace), F.WAREHOUSE_REGISTRY)


def run_23(mirror=False, candidate=None):
    return U.accept_second_example(F.FIRST_EXAMPLE, candidate or F.second_example(mirror), F.ISSUER_HOSTS)


def run_24(change=False):
    return U.compare_channels(F.agency_revisions(change), F.PORTAL_REVISIONS)


def run_25(drop=False):
    return U.gap_list(F.unit_roster(), F.unit_routes(drop))


def run_g5():
    return U.buyer_view(F.metro_rfps(True) + [UNSIGNED], F.METRO_EDITION, F.METRO_SIGNATURES,
                        F.handling_versions(True), F.WAREHOUSE_REGISTRY)


class TestB08_21(B08Case):
    """B08.21 Changing only the funding body of a centrally funded metro package keeps the named transit issuer."""

    def test_a_original(self):
        out = run_21()
        self.assertEqual({k: (v["issuer"], v["central_funding"]) for k, v in out.items()},
                         {"MRC-A-UG03": ("LEGAL-MRC-A", True), "RTC-B-P2": ("LEGAL-RTC-B", False)})
        self.assertEqual(digest(out), D21)

    def test_b_changed(self):
        original = run_21()
        out = run_21(central=True)
        self.assertEqual(out["MRC-A-UG03"]["issuer"], "LEGAL-MRC-A")
        self.assertEqual(out["MRC-A-UG03"]["financing"][2]["body"],
                         "Government of India (central subordinate debt, synthetic)")
        self.assertEqual(out["MRC-A-UG03"]["financing"][:2], original["MRC-A-UG03"]["financing"][:2])
        self.assertEqual(out["RTC-B-P2"], original["RTC-B-P2"])
        bare = run_21(rfps=[UNSIGNED])["MRC-A-UG04"]
        self.assertEqual((bare["issuer"], bare["issuer_status"], bare["central_funding"]), (None, "unresolved", True))

    def test_a_replay(self):
        self.assert_replay("b08-21", run_21, D21, changed=lambda: run_21(central=True))


class TestB08_22(B08Case):
    """B08.22 Replacing the handling operator keeps the public procurer and depot as separate roles."""

    def test_a_original(self):
        out = run_22()
        self.assertEqual((out["procurer"], out["depot"], out["operator"]),
                         ("LEGAL-PWC-A", "Depot 7, Town P (synthetic)", "Operator X Logistics (synthetic)"))
        self.assertEqual(digest(out), D22)

    def test_b_changed(self):
        original = run_22()
        out = run_22(replace=True)
        self.assertEqual((out["procurer"], out["depot"]), (original["procurer"], original["depot"]))
        self.assertEqual(out["operator"], "Operator Y Freight (synthetic)")
        self.assertEqual(out["operator_history"][0], original["operator_history"][0])
        self.assertEqual([h["from"] for h in out["operator_history"]], ["2026-04-01", "2026-10-01"])
        moved = F.handling_versions(True)
        moved[1] = dict(moved[1], schedule=moved[1]["schedule"].replace("Depot 7", "Depot 9"))
        self.assertEqual(self.rejected(run_22, versions=moved).reason, "buyer-or-depot-changed")
        nobuyer = [{"id": "HS-0", "schedule": "Depot: Depot 7\n"}]
        self.assertEqual(self.rejected(run_22, versions=nobuyer).reason, "procurer-missing")

    def test_a_replay(self):
        self.assert_replay("b08-22", run_22, D22, changed=lambda: run_22(replace=True))


class TestB08_23(B08Case):
    """B08.23 A second transport example needs a distinct issuer and its own traceable invitation; a mirror fails."""

    def test_a_original(self):
        out = run_23()
        self.assertEqual((out["accepted"], out["issuer"], out["reference"], out["trace"]["host"]),
                         (True, "LEGAL-AAI", "2026_AAI_270815_1", "aai.invalid"))
        self.assertEqual(digest(out), D23)

    def test_b_changed(self):
        first = F.clone(F.FIRST_EXAMPLE)
        err = self.rejected(run_23, mirror=True)
        self.assertEqual((err.reason, err.detail["brand"]), ("mirror-of-first", "Transport Tenders Hub (synthetic mirror)"))
        fresh = dict(F.second_example(True), body_sha256="3d" * 32, reference="TTH/2026/1")
        self.assertEqual(self.rejected(run_23, candidate=fresh).reason, "not-official-host")
        same = dict(F.second_example(), issuer="LEGAL-NHAI")
        self.assertEqual(self.rejected(run_23, candidate=same).reason, "same-issuer")
        self.assertEqual(F.FIRST_EXAMPLE, first)

    def test_a_replay(self):
        self.assert_replay("b08-23", run_23, D23, changed=lambda: run_23(mirror=True))


class TestB08_24(B08Case):
    """B08.24 A clause-only IHMCL addendum at a fixed cutoff counts as mirrored only when a later portal row carries it."""

    def test_a_original(self):
        out = run_24()
        self.assertEqual({k: [(r["rev"], r["kind"], r["portal"]) for r in v] for k, v in out.items()},
                         {"IHMCL/DL-05": [("Addendum 1", "deadline-only", "mirrored")],
                          "NHAI/AN-III": [("Corrigendum 1", "deadline-only", "mirrored")]})
        self.assertEqual(digest(out), D24)

    def test_b_changed(self):
        original = run_24()
        out = run_24(change=True)
        last = out["IHMCL/DL-05"][-1]
        self.assertEqual((last["rev"], last["kind"], last["changed_clauses"], last["deadline"], last["portal"]),
                         ("Addendum 2", "clause-only", ["4.1"], "2026-12-08T15:00", "agency-only"))
        self.assertEqual(out["IHMCL/DL-05"][0], original["IHMCL/DL-05"][0])
        self.assertEqual(out["NHAI/AN-III"], original["NHAI/AN-III"])
        posted = {"package": "DL-05", "date": "2026-11-21", "deadline": "2026-12-08T15:00", "rev": "Addendum 2"}
        by_digest = dict(posted, rev=None, clauses_sha256=digest(F.agency_revisions(True)[-1]["clauses"]))
        for row in (posted, by_digest):
            seen = U.compare_channels(F.agency_revisions(True), F.PORTAL_REVISIONS + [row])
            self.assertEqual((seen["IHMCL/DL-05"][-1]["rev"], seen["IHMCL/DL-05"][-1]["portal"]),
                             ("Addendum 2", "mirrored"))
            self.assertEqual(seen["IHMCL/DL-05"][0], original["IHMCL/DL-05"][0])
            self.assertEqual(seen["NHAI/AN-III"], original["NHAI/AN-III"])
        stale = [dict(posted, date="2026-11-19"), dict(posted, package="AN-III"), dict(posted, rev="Addendum 1"),
                 {"package": "DL-05", "date": "2026-11-21", "deadline": "2026-12-08T15:00"}]
        for row in stale:
            seen = U.compare_channels(F.agency_revisions(True), F.PORTAL_REVISIONS + [row])
            self.assertEqual(seen["IHMCL/DL-05"][-1]["portal"], "agency-only", row)

    def test_a_replay(self):
        self.assert_replay("b08-24", run_24, D24, changed=lambda: run_24(change=True))


class TestB08_25(B08Case):
    """B08.25 A PIU that loses its last verified notice link is listed with its region, corridor and packages."""

    def test_a_original(self):
        out = run_25()
        self.assertEqual(out["covered"], ["NHAI-PIU-AGR", "NHAI-PIU-KNP", "NHAI-RO-JMU", "NHAI-RO-LKO"])
        self.assertEqual([g["unit"] for g in out["gaps"]], ["NHAI-PIU-JMU"])
        self.assertEqual(digest(out), D25)

    def test_b_changed(self):
        original = run_25()
        out = run_25(drop=True)
        self.assertEqual(out["gaps"][0], {"unit": "NHAI-PIU-AGR", "kind": "PIU", "region": "NHAI-RO-LKO",
                                          "corridors": ["COR-NH19-AE"], "packages": ["Package-II", "Package-III"],
                                          "reason": "no-verified-route"})
        self.assertIn("NHAI-RO-LKO", out["covered"])
        self.assertEqual(out["gaps"][1], original["gaps"][0])
        self.assertEqual(out["unrostered_routes"], [])
        removed = U.gap_list(F.unit_roster(), [r for r in F.unit_routes() if r["unit"] != "NHAI-PIU-AGR"])
        self.assertEqual(removed["gaps"], out["gaps"])
        self.assertEqual(removed["covered"], out["covered"])

    def test_a_replay(self):
        self.assert_replay("b08-25", run_25, D25, changed=lambda: run_25(drop=True))


class TestGroupB08_5(B08Case):
    """B08-5 A metro package co-funded by the Centre keeps the issuing corporation as buyer; funders never become it."""

    def test_group_scenario(self):
        out = run_g5()
        self.assertEqual({k: (v["buyer"], v["status"]) for k, v in out["packages"].items()},
                         {"MRC-A-UG03": ("LEGAL-MRC-A", "resolved"), "RTC-B-P2": ("LEGAL-RTC-B", "resolved"),
                          "MRC-A-UG04": (None, "unresolved"), "handling": ("LEGAL-PWC-A", "resolved")})
        self.assertEqual(out["central_funded"], ["MRC-A-UG03", "MRC-A-UG04"])
        self.assertEqual(out["funder_as_buyer"], [])
        self.assertEqual(out["operator"], "Operator Y Freight (synthetic)")
        self.assertEqual(run_23()["issuer"], "LEGAL-AAI")
        self.assertEqual(run_24(True)["IHMCL/DL-05"][-1]["kind"], "clause-only")
        self.assertEqual(run_25(True)["gaps"][0]["unit"], "NHAI-PIU-AGR")
        self.assert_replay("b08-g5", run_g5, DG5)
