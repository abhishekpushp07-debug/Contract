"""B28 group 5 (India reconciliation): A, B and A-prime runs on state and UT codes, buyers, registers and issuer gaps."""
from v3.b28 import fixtures as F
from v3.b28 import india as I
from v3.b28.common import diff, digest
from v3.b28.tests.base import B28Case

D21 = "171e0a1cd91db59a914bb478fe6412fb0a99c2b41d92dbfce239992c15c0044c"
D22 = "091440c197ee6e7dda7022e67ea9be6320b5d4b67e8b94c1fec79befb261900f"
D23 = "ecbae2c050b00311a5c73d38bf7fda6cd3254c4a1b00f54b08ea216e9ec20813"
D24 = "02f0cbd949b1b335263447fe25261928638c99f736ab43cc3964e2ee337df488"
D25 = "ce8e9cf70b60d508fdf5aec957540b9fea9f5d5c316c092c48237c820753cef4"
DG5 = "f3f3bf938ffb6ed116b191ccb90b5602955e8c82c2fcf7196253e223b5b24c4d"


def run_21(duplicate=False):
    return I.reconcile_states(F.state_roster(duplicate), F.state_reference())


def run_22(second_legacy=False):
    return I.reconcile_uts(F.ut_roster(second_legacy), F.ut_reference())


def run_23(central_local=False):
    return I.tally_buyers(F.buyer_listings(central_local), F.BUYER_REGISTER)


def run_24(switch=False):
    return I.register_gaps(F.authority_registers(switch))


def run_25(drop=False):
    return I.issuer_gaps(F.GAP_ISSUERS, F.gap_evidence(drop))


def run_g5(twice=False):
    return I.reconcile_india(F.master_list(twice_for_missing=twice), F.state_reference(), F.ut_reference())


class TestB28_21(B28Case):
    """B28.21 A duplicate state in place of another fails reconciliation although the roster keeps 28 rows."""

    def test_a_original(self):
        out = run_21()
        self.assertEqual((out["rows"], out["distinct"], out["status"]), (28, 28, "reconciled"))
        self.assertEqual((out["missing"], out["extra"], out["duplicates"]), ([], [], []))
        self.assertEqual(digest(out), D21)

    def test_b_changed(self):
        original = run_21()
        out = run_21(duplicate=True)
        self.assertEqual((out["rows"], out["distinct"]), (28, 27))
        self.assertEqual((out["missing"], out["duplicates"], out["extra"], out["status"]), (["MN"], ["MZ"], [], "failed"))
        self.assertEqual(out["edition"], original["edition"])
        self.assertEqual(F.state_roster(True)[:14], F.state_roster()[:14])
        short = F.state_reference()
        del short["codes"]["TR"]
        err = self.rejected(I.reconcile_states, F.state_roster(), short)
        self.assertEqual((err.reason, err.detail), ("reference-not-28", {"edition": "SYN-JUR-REF-2026-12-01", "size": 27}))

    def test_a_replay(self):
        again = self.assert_replay("b28-21", run_21, D21, between=lambda: run_21(duplicate=True))
        self.assertEqual(again["status"], "reconciled")


class TestB28_22(B28Case):
    """B28.22 All eight UT codes match one by one after the merged territory's historical names are consolidated."""

    def test_a_original(self):
        out = run_22()
        self.assertEqual(out["status"], "reconciled")
        self.assertEqual(out["table"]["DH"], {"status": "matched", "names": ["Daman and Diu"]})
        self.assertEqual(sorted(c for c, v in out["table"].items() if v["status"] == "matched"),
                         ["AN", "CH", "DH", "DL", "JK", "LA", "LD", "PY"])
        self.assertEqual(digest(out), D22)

    def test_b_changed(self):
        original = run_22()
        out = run_22(second_legacy=True)
        self.assertEqual(out["rows"], 8)
        self.assertEqual(out["table"]["DH"], {"status": "consolidated", "names": ["Daman and Diu", "Dadra and Nagar Haveli"]})
        self.assertEqual(out["table"]["LA"], {"status": "missing", "names": []})
        self.assertEqual((out["missing"], out["status"]), (["LA"], "failed"))
        for code in ("AN", "CH", "DL", "JK", "LD", "PY"):
            self.assertEqual(out["table"][code], original["table"][code])
        early = F.ut_reference()
        early["mergers"][0]["effective"] = "2027-01-01"
        pending = I.reconcile_uts(F.ut_roster(), early)
        self.assertEqual((pending["unmapped"], pending["missing"], pending["status"]), (["Daman and Diu"], ["DH"], "failed"))

    def test_a_replay(self):
        again = self.assert_replay("b28-22", run_22, D22, between=lambda: run_22(second_legacy=True))
        self.assertEqual(again["missing"], [])


class TestB28_23(B28Case):
    """B28.23 Legal-ID join puts a centrally controlled buyer in the central tier only."""

    def test_a_original(self):
        out = run_23()
        self.assertEqual(out["national_counts"], {"central": 2, "state": 2, "local": 1})
        self.assertEqual(out["local_totals"], {"MN": 2, "TR": 1})
        self.assertEqual((out["central_listed_locally"], out["unmatched"]), ([], []))
        self.assertEqual(digest(out), D23)

    def test_b_changed(self):
        original = run_23()
        out = run_23(central_local=True)
        self.assertEqual(out["central_listed_locally"], [{"listing": "L-MN-3", "legal_id": "SYN-LID-CPWD", "state": "MN"}])
        self.assertEqual(out["national_roster"], original["national_roster"])
        self.assertEqual(out["national_counts"]["central"], 2)
        self.assertEqual(out["local_totals"], {"MN": 2, "TR": 1})
        self.assertEqual(list(diff(original, out)), ["central_listed_locally"])
        listings = F.buyer_listings(True)
        listings[0]["state"] = "TR"
        err = self.rejected(I.tally_buyers, listings, F.BUYER_REGISTER)
        self.assertEqual((err.reason, err.detail), ("listing-state-differs", {"listing": "L-MN-1"}))

    def test_a_replay(self):
        again = self.assert_replay("b28-23", run_23, D23, between=lambda: run_23(central_local=True))
        self.assertEqual(again["local_totals"], {"MN": 2, "TR": 1})


class TestB28_24(B28Case):
    """B28.24 Paper-only registers and restricted digital boards stay separate gaps, each naming its authority."""

    def test_a_original(self):
        out = run_24()
        self.assertEqual(out["gaps"], {"paper-only": ["SYN-MN-ADC-UKHRUL", "SYN-NL-VC-KHONOMA"],
                                       "restricted-digital": ["SYN-MZ-VC-REIEK"]})
        self.assertEqual(out["counts"], {"paper-only": 2, "restricted-digital": 1})
        self.assertEqual(digest(out), D24)

    def test_b_changed(self):
        original = run_24()
        out = run_24(switch=True)
        self.assertEqual(out["gaps"], {"paper-only": ["SYN-NL-VC-KHONOMA"],
                                       "restricted-digital": ["SYN-MN-ADC-UKHRUL", "SYN-MZ-VC-REIEK"]})
        self.assertEqual(out["log"][0], {"authority": "SYN-MN-ADC-UKHRUL", "medium": "digital", "access": "restricted"})
        self.assertEqual(out["log"][1:], original["log"][1:])
        self.assertNotIn("SYN-TR-ULB-AGT", out["gaps"]["paper-only"] + out["gaps"]["restricted-digital"])
        rows = F.authority_registers(True)
        del rows[0]["access"]
        err = self.rejected(I.register_gaps, rows)
        self.assertEqual((err.reason, err.detail), ("medium-or-access-unknown", {"authority": "SYN-MN-ADC-UKHRUL"}))

    def test_a_replay(self):
        again = self.assert_replay("b28-24", run_24, D24, between=lambda: run_24(switch=True))
        self.assertEqual(again["counts"]["paper-only"], 2)


class TestB28_25(B28Case):
    """B28.25 Missing issuer event kinds surface as distinct named gaps and hold back the national claim."""

    def test_a_original(self):
        out = run_25()
        self.assertEqual(out["unmatched_issuers"], {"SYN-MZ-PWD-AWD": ["cancellation"],
                                                    "SYN-NL-PWD": ["amendment", "cancellation"]})
        self.assertEqual((len(out["rows"]), out["national_statement"]), (12, "withheld"))
        self.assertEqual(digest(out), D25)

    def test_b_changed(self):
        original = run_25()
        out = run_25(drop=True)
        self.assertEqual(out["unmatched_issuers"]["SYN-MN-PWD"], ["cancellation"])
        mn = [r for r in out["rows"] if r["issuer"] == "SYN-MN-PWD"]
        self.assertEqual([(r["event"], r["status"]) for r in mn],
                         [("invitation", "matched"), ("amendment", "matched"), ("cancellation", "gap")])
        self.assertEqual([r for r in out["rows"] if r["issuer"] != "SYN-MN-PWD"],
                         [r for r in original["rows"] if r["issuer"] != "SYN-MN-PWD"])
        self.assertEqual(out["gaps"], ["SYN-MN-PWD|cancellation"] + original["gaps"])
        self.assertEqual(out["national_statement"], "withheld")
        rest = [{"issuer": "SYN-MZ-PWD-AWD", "event": "cancellation", "sample": "S-MZ-C1"},
                {"issuer": "SYN-NL-PWD", "event": "amendment", "sample": "S-NL-A1"},
                {"issuer": "SYN-NL-PWD", "event": "cancellation", "sample": "S-NL-C1"}]
        only_mn = I.issuer_gaps(F.GAP_ISSUERS, F.gap_evidence(True) + rest)
        self.assertEqual((only_mn["gaps"], only_mn["national_statement"]), (["SYN-MN-PWD|cancellation"], "withheld"))
        complete = I.issuer_gaps(F.GAP_ISSUERS, F.gap_evidence() + rest)
        self.assertEqual((complete["gaps"], complete["unmatched_issuers"], complete["national_statement"]),
                         ([], {}, "permitted-offline"))
        bad = F.gap_evidence() + [{"issuer": "SYN-MN-PWD", "event": "award", "sample": "S-MN-X1"}]
        err = self.rejected(I.issuer_gaps, F.GAP_ISSUERS, bad)
        self.assertEqual((err.reason, err.detail), ("event-type-unknown", {"sample": "S-MN-X1"}))

    def test_a_replay(self):
        again = self.assert_replay("b28-25", run_25, D25, between=lambda: run_25(drop=True))
        self.assertEqual(len(again["gaps"]), 3)


class TestGroupB28_5(B28Case):
    """B28-5 Reconciliation is per code, so a repeated territory leaves the absent one as a named gap."""

    def test_group_check(self):
        original = run_g5()
        self.assertEqual((original["rows"], original["measured_count"], original["status"], original["gaps"]),
                         (36, 36, "reconciled", []))
        changed = run_g5(twice=True)
        self.assertEqual((changed["rows"], changed["states"], changed["uts"]), (36, "reconciled", "failed"))
        self.assertEqual(changed["gaps"], ["missing-UT:LA", "duplicate-UT:PY"])
        self.assertEqual((changed["measured_count"], changed["india_statement"]), (35, "withheld"))
        self.assertNotIn("LA", changed["measured"])
        self.assertEqual(sorted(diff(original, changed)), ["gaps", "india_statement", "measured", "measured_count",
                                                           "status", "uts"])
        self.assert_replay("b28-g5", run_g5, DG5, between=lambda: run_g5(twice=True))
