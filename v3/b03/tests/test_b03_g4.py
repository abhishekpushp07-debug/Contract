"""B03 group 4 (field normalization): A, B and A-prime runs on synthetic amounts, schedules, dates and PDFs."""
from v3.b03 import fields as X
from v3.b03 import fixtures as F
from v3.b03.common import Rejected, digest
from v3.b03.tests.base import B03Case

D16 = "5970bae01091a44f9dca045c68c2fa599224005af5c043344b6e2c5f48259701"
D17 = "e55a19e003986c2fa7bf408b5276aaf4b375808dd3de0e3be7e13a12cbc78eee"
D18 = "209b4e215fe3966143be6c7c81998f692bf4f70b4e29dc0059d2b33706145d16"
D19 = "5535c9c3ced1e2260857866afa77b9c95442222b6eec90a9d1d187bf5952a048"
D20 = "aa9e3c286b97258df6b27b2ccd486b11535266040ad7d3564df5240377314df5"
DG4 = "76695e1e04d367c1b01fd75b4193b2e6fc800686cab33a7acbe62afa94f1516f"
URL = "https://notice.invalid/syn-nit-31.pdf"


def run_16():
    return [X.amount("₹1,25,000"), X.amount("₹1.25 lakh")]


def run_17():
    return X.money_fields(F.fee_rows())


def run_18():
    return X.schedule(F.schedule_rows(), F.PORTAL_FORMAT)


def run_19():
    reading = X.read_date("04/05/2026", F.PORTAL_FORMAT)
    return {"reading": reading, "days_left": X.countdown(reading, "2026-04-20")}


def run_20():
    store = X.SourceStore()
    first = X.cite_deadline(store, store.capture(URL, F.notice_pdf(), "2026-05-05T10:00Z"), 1)
    return {"citation": first, "trace": X.trace(store, first)}


class TestB03_16(B03Case):
    """B03.16 Indian grouping and lakh/crore units agree numerically while raw expressions stay."""

    def test_a_original(self):
        grouped, lakh = run_16()
        self.assertTrue(X.agree(grouped, lakh))
        self.assertEqual((grouped["amount"], lakh["amount"]), ("125000", "125000"))
        self.assertEqual((grouped["raw"], lakh["raw"], lakh["unit"], lakh["original"]), ("₹1,25,000", "₹1.25 lakh", "lakh", "1.25"))
        self.assertEqual(digest([grouped, lakh]), D16)

    def test_b_changed(self):
        original = run_16()
        crore, grouped, bad = X.amount("0.125 crore"), X.amount("12,50,000"), X.amount("1,250,00")
        self.assertTrue(X.agree(crore, grouped))
        self.assertEqual((crore["amount"], crore["original"], crore["unit"]), ("1250000", "0.125", "crore"))
        self.assertEqual((bad["state"], bad["amount"], bad["raw"]), ("unknown", None, "1,250,00"))
        self.assertFalse(X.agree(bad, grouped))
        self.assertEqual(run_16(), original)

    def test_a_replay(self):
        self.assert_replay("b03-16", lambda: run_16(), D16)


class TestB03_17(B03Case):
    """B03.17 A fee never fills an absent estimate; blank, exempt and zero deposits stay distinct."""

    def test_a_original(self):
        out = run_17()
        self.assertEqual({k: (v["state"], v["amount"]) for k, v in out.items() if k != "unmapped"},
                         {"fee": ("number", "1180"), "emd": ("number", "25000"), "estimate": ("number", "1250000")})
        self.assertEqual(digest(out), D17)

    def test_b_changed(self):
        original = run_17()
        out = X.money_fields(F.changed_fee_rows())
        self.assertEqual((out["fee"]["state"], out["fee"]["amount"]), ("zero", "0"))
        self.assertEqual((out["emd"]["state"], out["emd"]["raw"]), ("exempt", "Exempted"))
        self.assertEqual(out["estimate"], {"state": "absent", "amount": None, "raw": None, "label": None})
        blank = X.money_fields([("Tender Fee", "₹500"), ("EMD", "")])
        self.assertEqual(blank["emd"]["state"], "blank")
        self.assertNotEqual(blank["emd"]["state"], out["emd"]["state"])
        self.assertEqual((X.known(blank["emd"]), X.known(out["emd"])), (False, True))
        self.assertEqual(blank["estimate"]["state"], "absent")
        self.assertEqual(run_17(), original)
        with self.assertRaises(Rejected) as caught:
            X.money_fields([("EMD", "₹1"), ("EMD Amount", "₹2")])
        self.assertEqual(caught.exception.reason, "duplicate-label")

    def test_a_replay(self):
        self.assert_replay("b03-17", run_17, D17)


class TestB03_18(B03Case):
    """B03.18 Submission start is read from its own label; other milestones never move with it."""

    def test_a_original(self):
        out = run_18()
        self.assertEqual({k: v["utc"] for k, v in out.items() if k != "checks"},
                         {"published": "2026-05-04T04:30Z", "download_start": "2026-05-04T04:30Z",
                          "submission_start": "2026-05-06T04:30Z", "closing": "2026-05-20T09:30Z",
                          "opening": "2026-05-21T10:00Z"})
        self.assertEqual(out["checks"], [])
        self.assertEqual(digest(out), D18)

    def test_b_changed(self):
        original = run_18()
        moved = X.schedule(F.schedule_rows(download="03/05/2026 10:00"), F.PORTAL_FORMAT)
        self.assertEqual(moved["download_start"]["utc"], "2026-05-03T04:30Z")
        for name in ("published", "submission_start", "closing", "opening"):
            self.assertEqual(moved[name], original[name])
        later = X.schedule(F.schedule_rows(start="07/05/2026 10:00"), F.PORTAL_FORMAT)
        self.assertEqual(later["submission_start"]["utc"], "2026-05-07T04:30Z")
        self.assertEqual((later["published"], later["closing"]), (original["published"], original["closing"]))
        missing = X.schedule([r for r in F.schedule_rows() if r[0] != "Bid Submission Start Date"], F.PORTAL_FORMAT)
        self.assertIsNone(missing["submission_start"])

    def test_a_replay(self):
        self.assert_replay("b03-18", run_18, D18)


class TestB03_19(B03Case):
    """B03.19 Without a documented format a numeric date stays unresolved and cannot drive a countdown."""

    def test_a_original(self):
        out = run_19()
        self.assertEqual((out["reading"]["state"], out["reading"]["date"], out["days_left"]), ("resolved", "2026-05-04", 14))
        self.assertEqual(digest(out), D19)

    def test_b_changed(self):
        original = run_19()
        bare = X.read_date("04/05/2026")
        self.assertEqual((bare["state"], bare["readings"]), ("unresolved", ["2026-04-05", "2026-05-04"]))
        with self.assertRaises(Rejected) as caught:
            X.countdown(bare, "2026-04-20")
        self.assertEqual(caught.exception.reason, "unresolved-date")
        other = X.read_date("14/05/2026")
        self.assertEqual((other["state"], other["readings"]), ("unresolved", ["2026-05-14"]))
        self.assertEqual(X.read_date("14/05/2026", F.PORTAL_FORMAT)["date"], "2026-05-14")
        self.assertEqual(run_19(), original)

    def test_a_replay(self):
        self.assert_replay("b03-19", run_19, D19)


class TestB03_20(B03Case):
    """B03.20 A replaced PDF at the same URL leaves the earlier deadline traceable to its own bytes."""

    def test_a_original(self):
        out = run_20()
        c = out["citation"]
        self.assertEqual((c["raw"], c["page"], c["span"], c["url"]), ("20/05/2026 15:00", 2, [34, 50], URL))
        self.assertEqual(out["trace"]["matches"], True)
        self.assertEqual(digest(out), D20)

    def test_b_changed(self):
        original = run_20()
        store = X.SourceStore()
        first = X.cite_deadline(store, store.capture(URL, F.notice_pdf(), "2026-05-05T10:00Z"), 1)
        second = X.cite_deadline(store, store.capture(URL, F.notice_pdf("27/05/2026 15:00"), "2026-05-15T10:00Z"), 2)
        self.assertEqual(first["url"], second["url"])
        self.assertNotEqual(first["version"], second["version"])
        challenged = X.trace(store, first)
        self.assertEqual((challenged["excerpt"], challenged["matches"], challenged["page"]), ("20/05/2026 15:00", True, 2))
        self.assertEqual(challenged["version"], original["citation"]["version"])
        self.assertEqual(X.trace(store, second)["excerpt"], "27/05/2026 15:00")
        self.assertEqual(first, original["citation"])
        self.assertEqual(len(store.blobs), 2)

    def test_a_replay(self):
        self.assert_replay("b03-20", run_20, D20)


def run_g4():
    return {"blank": X.money_fields([("Tender Fee", "₹590"), ("EMD", "")])["emd"],
            "waived": X.money_fields([("Tender Fee", "₹590"), ("EMD", "Waived")])["emd"]}


class TestGroupB03_4(B03Case):
    """B03-4 A blank deposit remains unknown and a waived deposit remains exempt."""

    def test_group_check(self):
        out = run_g4()
        self.assertEqual((out["blank"]["state"], X.known(out["blank"]), out["blank"]["amount"]), ("blank", False, None))
        self.assertEqual((out["waived"]["state"], X.known(out["waived"]), out["waived"]["raw"]), ("exempt", True, "Waived"))
        self.assert_replay("b03-g4", run_g4, DG4)
