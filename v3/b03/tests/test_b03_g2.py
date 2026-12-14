"""B03 group 2 (row accounting): A, B and A-prime runs on synthetic listing rows, dispositions and a ledger."""
from v3.b03 import accounting as A
from v3.b03 import fixtures as F
from v3.b03.common import Rejected, digest
from v3.b03.tests.base import B03Case

D06 = "2a91135357005b96520f41c54f66b90326a592f56238a52c88995bf66125ec83"
D07 = "ef3280fab8ac92a12c7df439914063e9d5812e0762fcdfacc55098d4670a856b"
D08 = "fa20a9f4b2e5befcbc12735171f2a3602f721007a56bfb41d45c5c63c0875ad6"
D09 = "a826375b781b6b9526322ff3434855efa8503205a25d1cc9e0f38e6b2dd45298"
D10 = "f902d7a5e36a9456e48d523f6414b232559a80aaee85af32f8a5b82cf9a7344d"
DG2 = "8c03bf1fe73ecb71919f1c240c6f1931757643794c8cfbdae83714b8f1cd49dd"


def run_06():
    return A.observe_pages([(F.WINDOW, 1, F.page_one()), (F.WINDOW, 2, F.page_two())])


def run_07():
    return A.accept(F.classified_rows())


def run_08():
    return A.exclude(F.coded_rows())


def run_09():
    return A.dispositions(F.duplicate_records())


def run_10():
    rows, disposition = F.window_rows()
    return A.reconcile(rows, disposition, F.independent_ledger())


class TestB03_06(B03Case):
    """B03.06 A retried page adds no second observation; identical rows at two offsets stay two."""

    def test_a_original(self):
        out = run_06()
        self.assertEqual(out["counts"], {f"{F.WINDOW}|p1": 5, f"{F.WINDOW}|p2": 3})
        self.assertEqual(out["added"], [5, 3])
        self.assertEqual(len(out["observations"]), 8)
        self.assertEqual(digest(out), D06)

    def test_b_changed(self):
        original = run_06()
        retried = A.observe_pages([(F.WINDOW, 1, F.page_one()), (F.WINDOW, 2, F.page_two()),
                                   (F.WINDOW, 1, F.page_one())])
        self.assertEqual(retried["added"], [5, 3, 0])
        self.assertEqual(retried["counts"][f"{F.WINDOW}|p1"], 5)
        twins = [o for o in retried["observations"] if o.startswith(f"{F.WINDOW}|p1|") and o.endswith(("|2", "|3"))]
        self.assertEqual(len(twins), 2)
        self.assertEqual(retried["counts"][f"{F.WINDOW}|p2"], original["counts"][f"{F.WINDOW}|p2"])
        self.assertEqual(retried["observations"], original["observations"])
        self.assertEqual(retried["snapshot_changed"], [])

    def test_a_replay(self):
        self.assert_replay("b03-06", run_06, D06)


class TestB03_07(B03Case):
    """B03.07 Accepted totals equal invitation rows after awards and amendments are excluded."""

    def test_a_original(self):
        out = run_07()
        self.assertEqual(out["accepted"], ["T-01", "T-02", "T-03", "T-05", "T-07"])
        self.assertEqual(out["groups"], {"amendment": 1, "award": 2, "invitation": 5})
        self.assertTrue(A.reconcile_accepted(F.classified_rows(), out["accepted"])["matches"])
        self.assertEqual(digest(out), D07)

    def test_b_changed(self):
        stored = run_07()["accepted"]
        rows = F.classified_rows()
        rows[2]["kind"] = "extension"
        stale = A.reconcile_accepted(rows, stored)
        self.assertEqual((stale["matches"], stale["stale"], stale["unaccepted"]), (False, ["T-03"], []))
        out = A.accept(rows)
        self.assertEqual(out["accepted_total"], 4)
        self.assertEqual(out["groups"], {"amendment": 2, "award": 2, "invitation": 4})
        self.assertTrue(A.reconcile_accepted(rows, out["accepted"])["matches"])
        self.assertEqual([i for i in out["accepted"]], [i for i in stored if i != "T-03"])

    def test_a_replay(self):
        self.assert_replay("b03-07", run_07, D07)


class TestB03_08(B03Case):
    """B03.08 Every removed disposal stays tied to its row and exclusion reason."""

    def test_a_original(self):
        out = run_08()
        self.assertEqual(out["reasons"], {"AMENDMENT": 1, "AWARD": 2, "DISPOSAL": 1})
        self.assertIn({"row": "T-09", "code": "DISPOSAL", "kind": "disposal"}, out["excluded"])
        self.assertEqual((out["invitation_total"], out["unreconciled"], out["reconciled"]), (5, [], True))
        self.assertEqual(digest(out), D08)

    def test_b_changed(self):
        original = run_08()
        rows = F.coded_rows() + [{"id": "T-10", "kind": "disposal"}]
        out = A.exclude(rows)
        self.assertEqual(out["unreconciled"], ["T-10"])
        self.assertFalse(out["reconciled"])
        self.assertNotIn("T-10", [e["row"] for e in out["excluded"]])
        self.assertEqual(out["excluded"], original["excluded"])
        self.assertEqual(out["reasons"], original["reasons"])
        self.assertEqual(out["invitation_total"] + len(out["excluded"]) + len(out["unreconciled"]), len(rows))

    def test_a_replay(self):
        self.assert_replay("b03-08", run_08, D08)


class TestB03_09(B03Case):
    """B03.09 Confirmed copies and an uncertain match keep distinct duplicate and unresolved dispositions."""

    def test_a_original(self):
        out = run_09()
        self.assertEqual(out["records"]["R2"], {"disposition": "duplicate", "canonical": "R1"})
        self.assertEqual(out["records"]["R6"], {"disposition": "unresolved", "candidates": ["R5"],
                                                "signals": ["shared-reference", "title-closing"]})
        self.assertEqual(out["counts"], {"accepted": 3, "duplicate": 1, "unresolved": 1})
        self.assertEqual(digest(out), D09)

    def test_b_changed(self):
        original = run_09()
        records = F.duplicate_records()
        records[4]["refs"] = ["WRD-5A/2026-27"]
        out = A.dispositions(records)
        self.assertEqual(out["records"]["R6"], {"disposition": "unresolved", "candidates": ["R5"],
                                                "signals": ["title-closing"]})
        self.assertEqual(out["records"]["R2"], original["records"]["R2"])
        self.assertEqual(out["records"]["R1"], {"disposition": "accepted"})
        self.assertEqual(out["counts"], original["counts"])

    def test_a_replay(self):
        self.assert_replay("b03-09", run_09, D09)


class TestB03_10(B03Case):
    """B03.10 Counts reconcile to rows and ledger differences are listed both ways even when totals match."""

    def test_a_original(self):
        out = run_10()
        self.assertEqual(out["counts"], {"accepted": 7, "excluded": 3, "duplicate": 1, "unresolved": 1})
        self.assertEqual((out["rows"], out["rows_reconciled"], out["ledger_match"]), (12, True, True))
        self.assertEqual(digest(out), D10)

    def test_b_changed(self):
        original = run_10()
        rows, disposition = F.window_rows()
        ledger = [("T-99" if i == "T-07" else i) for i in F.independent_ledger()]
        out = A.reconcile(rows, disposition, ledger)
        self.assertTrue(out["totals_equal"])
        self.assertFalse(out["ledger_match"])
        self.assertEqual((out["ledger_omissions"], out["product_misses"]), (["T-07"], ["T-99"]))
        self.assertEqual(out["counts"], original["counts"])
        self.assertTrue(out["rows_reconciled"])
        with self.assertRaises(Rejected) as caught:
            A.reconcile(rows, disposition, ledger + ["T-01"])
        self.assertEqual(caught.exception.detail, {"ids": ["T-01"]})

    def test_a_replay(self):
        self.assert_replay("b03-10", run_10, D10)


def run_g2(drop_code=False):
    rows = F.coded_rows()
    if drop_code:
        rows[-1].pop("exclusion_code")
    excluded = A.exclude(rows)
    decided = {r["id"]: "accepted" for r in rows if r["kind"] == "invitation"}
    decided.update({e["row"]: "excluded" for e in excluded["excluded"]})
    return {"claim": A.page_claim("W-2026-03-02|p1", rows, decided), "reconciled": excluded["reconciled"]}


class TestGroupB03_2(B03Case):
    """B03-2 One unclassified row prevents a complete-page claim."""

    def test_group_check(self):
        whole = run_g2()
        self.assertEqual((whole["claim"]["claim"], whole["claim"]["rows"], whole["reconciled"]), ("complete", 9, True))
        broken = run_g2(drop_code=True)
        self.assertEqual(broken["claim"], {"page": "W-2026-03-02|p1", "rows": 9, "claim": "incomplete",
                                           "unclassified": ["T-09"]})
        self.assertFalse(broken["reconciled"])
        self.assert_replay("b03-g2", run_g2, DG2)
