"""B29 group 3 (buyer-first omission scan): A, B and A-prime runs on the draw, ledgers, press, vendors and reports."""
from v3.b29 import fixtures as F
from v3.b29 import omissions as M
from v3.b29.common import diff, digest
from v3.b29.tests.base import B29Case

D11 = "455d3e0db6de88de43c760147c6572c46edfbdfd3c107e4220cc2d4e4a9880a9"
D12 = "44573856da519347b80acc21add855eee4906d210fb27e7790b4527f1897cfdb"
D13 = "e3a8463cc5ba529fe210d9566e81b4da3d8ef4d67c7ac1096cf36c9936986f44"
D14 = "bd6e0fe6d4401cfab73ec8d4a57ffe66017a0b94e0c189f7dda86335f276f2b7"
D15 = "dece09d5c9827556e16fb4e1e674eb5fd9897040063b12edf50cc9f434f858f2"
DG3 = "128e9f49a59d5754112d88b990f9ab1744bb5e8f3b3fbc0dbc1c790f356499f1"


def run_11(new_rural=False):
    return M.buyer_first_round(F.buyer_frame(), F.monitored_exports(), F.STRATUM_QUOTAS, F.DRAW_SEED, F.DRAW_CLOSED_AT,
                               F.late_finds(new_rural))


def run_12(drop_basis=False):
    return M.ledger_denominator(F.ledger_rows(drop_basis), F.tender_windows())


def run_13(translated=False):
    return M.press_leads(F.clippings(translated), F.issuer_notices())


def run_14(teaser=False):
    return M.vendor_leads(F.vendor_leads(teaser), F.vendor_terms(), F.VENDOR_AT)


def run_15(submitted=False):
    return M.missing_department(F.department_reports(submitted), F.gazette_entries(), F.directory_entries(),
                                F.PARENT_SITES)


def run_g3(stress=False):
    return M.group_check(F.group3(stress))


class TestB29_11(B29Case):
    """B29.11 A late-found buyer is a current omission for the next draw; the frozen denominator does not move."""

    def test_a_original(self):
        out = run_11()
        self.assertEqual(out["frozen"]["excluded_monitored"], ["BY-01", "BY-05", "BY-08", "BY-12"])
        self.assertEqual(out["frozen"]["selected"], {"large/rural": ["BY-04"], "large/urban": ["BY-02"],
                                                     "small/rural": ["BY-09", "BY-10"], "small/urban": ["BY-06"]})
        self.assertEqual((out["denominator"], out["current_gaps"], out["next_frame"]), (5, [], []))
        self.assertEqual(digest(out), D11)

    def test_b_changed(self):
        original = run_11()
        out = run_11(new_rural=True)
        self.assertEqual(out["current_gaps"], [{"buyer": "BY-13", "found_at": "2026-11-20T10:30",
                                                "source": "SYN district panchayat directory",
                                                "status": "current-omission"}])
        self.assertEqual(out["next_frame"], [{"buyer": "BY-13", "stratum": "small/rural", "queued_for": "next-draw"}])
        self.assertEqual((out["frozen"], out["frozen_digest"], out["denominator"]),
                         (original["frozen"], original["frozen_digest"], 5))
        self.assertEqual(sorted(diff(original, out)), ["current_gaps", "next_frame"])
        early = dict(F.late_finds(True)[0], found_at="2026-11-14T09:00")
        err = self.rejected(M.buyer_first_round, F.buyer_frame(), F.monitored_exports(), F.STRATUM_QUOTAS, F.DRAW_SEED,
                            F.DRAW_CLOSED_AT, [early])
        self.assertEqual((err.reason, err.detail), ("frame-edited-before-close", {"buyer": "BY-13"}))

    def test_a_replay(self):
        again = self.assert_replay("b29-11", run_11, D11, between=lambda: run_11(new_rural=True))
        self.assertEqual(again["denominator"], 5)


class TestB29_12(B29Case):
    """B29.12 An unmatched ledger row leaves the denominator only with a documented procurement basis."""

    def test_a_original(self):
        out = run_12()
        self.assertEqual(out["denominator"], 4)
        self.assertEqual([m["id"] for m in out["matched"]], ["PAY-1", "AWD-2"])
        self.assertEqual(out["candidate_misses"], [{"id": "PRJ-4", "reason": "no-prior-window"},
                                                   {"id": "PAY-5", "reason": "window-after-ledger-date"}])
        self.assertEqual(out["excluded"], [{"id": "PAY-3", "basis": "direct-purchase",
                                            "document": "SYN purchase file DP/2026/14"}])
        self.assertEqual(digest(out), D12)

    def test_b_changed(self):
        original = run_12()
        out = run_12(drop_basis=True)
        self.assertEqual((out["denominator"], out["excluded"]), (5, []))
        self.assertEqual(out["candidate_misses"][0], {"id": "PAY-3", "reason": "no-reference"})
        self.assertEqual(out["matched"], original["matched"])
        self.assertEqual(out["candidate_misses"][1:], original["candidate_misses"])
        rows = F.ledger_rows()
        rows[2]["basis"] = {"kind": "direct-purchase", "document": ""}
        self.assertEqual(M.ledger_denominator(rows, F.tender_windows())["denominator"], 5)

    def test_a_replay(self):
        again = self.assert_replay("b29-12", run_12, D12, between=lambda: run_12(drop_basis=True))
        self.assertEqual(again["denominator"], 4)


class TestB29_13(B29Case):
    """B29.13 A regional-language lead traces to its signed issuer notice; a translated reprint is not a second source."""

    def test_a_original(self):
        out = run_13()
        self.assertEqual(out["sources"], 2)
        kd = out["leads"][1]
        self.assertEqual((kd["origin"], kd["language"], kd["edition"], kd["traced_to"], kd["status"]),
                         ("KD-2026-11-04-17", "kn", "Bengaluru", "IN-1", "traced"))
        self.assertEqual(digest(out), D13)

    def test_b_changed(self):
        original = run_13()
        out = run_13(translated=True)
        self.assertEqual(out["sources"], 2)
        self.assertEqual(out["leads"][1]["clippings"], ["C1", "C3"])
        self.assertEqual((out["leads"][1]["publisher"], out["leads"][1]["traced_to"]), ("SYN Kannada Daily", "IN-1"))
        self.assertEqual(out["leads"][0], original["leads"][0])
        notices = [n for n in F.issuer_notices() if n["id"] != "IN-1"]
        self.assertEqual(M.press_leads(F.clippings(True), notices)["leads"][1]["status"], "untraced")

    def test_a_replay(self):
        again = self.assert_replay("b29-13", run_13, D13, between=lambda: run_13(translated=True))
        self.assertEqual(again["sources"], 2)


class TestB29_14(B29Case):
    """B29.14 A subscriber-only vendor teaser stays unobserved; only permitted and confirmed leads count."""

    def test_a_original(self):
        out = run_14()
        self.assertEqual(out["observed"], 2)
        self.assertEqual({k: (v["rights"], v["observation"]) for k, v in out["leads"].items()},
                         {"V1": ("allow", "observed"), "V2": ("allow", "permitted-unconfirmed"),
                          "V3": ("allow", "observed")})
        self.assertEqual(digest(out), D14)

    def test_b_changed(self):
        original = run_14()
        out = run_14(teaser=True)
        self.assertEqual(out["leads"]["V1"], {"buyer": "SYN Taluk Panchayat Hunsur", "rights": "pending",
                                              "confirmed": True, "observation": "unobserved"})
        self.assertEqual(out["observed"], 1)
        self.assertEqual((out["leads"]["V2"], out["leads"]["V3"]), (original["leads"]["V2"], original["leads"]["V3"]))

    def test_a_replay(self):
        again = self.assert_replay("b29-14", run_14, D14, between=lambda: run_14(teaser=True))
        self.assertEqual(again["observed"], 2)


class TestB29_15(B29Case):
    """B29.15 Submitted URLs are quarantined; a supplied page never proves government ownership."""

    def test_a_original(self):
        out = run_15()
        self.assertEqual(out["MDR-1"]["route"], {"status": "verified-parent-site",
                                                 "url": "https://fisheries.ka-gov.invalid/tenders",
                                                 "parent": "ka-gov.invalid"})
        self.assertEqual(out["MDR-1"]["quarantine"], [{"url": "https://inland-fisheries-tenders.invalid/list",
                                                       "status": "quarantined-unfetched"}])
        self.assertEqual((out["MDR-1"]["office"], out["MDR-1"]["gazette"]), ("confirmed", ["SYN Gazette part IV-A 2026/311"]))
        self.assertEqual(digest(out), D15)

    def test_b_changed(self):
        original = run_15()
        out = run_15(submitted=True)
        self.assertEqual(out["MDR-1"]["route"], {"status": "rejected", "reason": "supplied-page-not-proof", "url": None})
        self.assertEqual([q["url"] for q in out["MDR-1"]["quarantine"]],
                         ["https://fisheries-ka-tenders.invalid/index", "https://inland-fisheries-tenders.invalid/list"])
        self.assertFalse(out["MDR-1"]["government_route"])
        self.assertEqual((out["MDR-1"]["office"], out["MDR-1"]["gazette"]), ("confirmed", original["MDR-1"]["gazette"]))
        self.assertEqual(out["MDR-2"], original["MDR-2"])
        reports = F.department_reports()
        reports[0]["website"]["url"] = "https://fisheries.ka-gov.invalid.example-mirror.invalid/tenders"
        self.assertEqual(M.missing_department(reports, F.gazette_entries(), F.directory_entries(),
                                              F.PARENT_SITES)["MDR-1"]["route"]["status"], "rejected")

    def test_a_replay(self):
        again = self.assert_replay("b29-15", run_15, D15, between=lambda: run_15(submitted=True))
        self.assertTrue(again["MDR-1"]["government_route"])


class TestGroupB29_3(B29Case):
    """B29-3 Late recoveries and new leads are reported apart; the frozen discovery score does not improve."""

    def test_group_check(self):
        original = run_g3()
        self.assertEqual(original["frozen_score"], {"found": 2, "denominator": 5, "text": "2 of 5"})
        self.assertEqual(original["missed_at_freeze"], ["BY-02", "BY-09", "BY-10"])
        stressed = run_g3(stress=True)
        self.assertEqual(stressed["frozen_score"], original["frozen_score"])
        self.assertEqual(stressed["missed_at_freeze"], original["missed_at_freeze"])
        self.assertEqual(stressed["recovered_late"], ["BY-09", "BY-10"])
        self.assertEqual(stressed["current_gaps"], ["BY-13"])
        self.assertEqual(stressed["ledger_misses"], ["PAY-3", "PRJ-4", "PAY-5"])
        self.assertEqual((stressed["press_sources"], stressed["vendor_observed"], stressed["unverified_routes"]),
                         (2, 1, ["MDR-1"]))
        self.assertEqual(sorted(diff(original, stressed)), ["current_gaps", "ledger_misses", "recovered_late",
                                                            "unverified_routes", "vendor_observed"])
        self.assert_replay("b29-g3", run_g3, DG3, between=lambda: run_g3(stress=True))
