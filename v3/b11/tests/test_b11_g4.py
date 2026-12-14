"""B11 group 4 (conflicting Bihar records): A, B and A-prime runs on the synthetic BSPTCL 46, GeM and district cases."""
from v3.b11 import fixtures as F
from v3.b11 import records as R
from v3.b11.common import digest
from v3.b11.tests.base import B11Case

D16 = "c04bf7b2a86f119d3df323f1be3ea9943b78268abd2ad7eae75797587235b164"
D17 = "2af1738616e15cf17cd9e546c35a3bf518358ee6e79f5ec5db7a0e87e96de9db"
D18 = "6e5bf03aa1a0ce281183bffc71965eec16aaf52db2da8ef5610fe6cd87738c3d"
D19 = "ca9e85aa670261d6f61290eda905d33d0102cf6fa435d81bf80d06124330ba4a"
D20 = "9f170804a1e96a126d034847f558bb69071fc427cfd9617af6eeeff58a8d12cf"
DG4 = "f40b8ba6b56e56f4c2b02eff8674504c023a533754eeb803178706097650d74d"
NIT12 = "%s|12/2026-27" % F.SAM_ISSUER
NIT13 = "%s|13/2026-27" % F.SAM_ISSUER


def run_16(alert_at=None):
    return R.late_change(F.timeline(alert_at), F.ORIGINAL_CLOSE, F.EXTENSION_CLOSE)


def run_17(confirmed=True, notice=None):
    return R.board_cancellation(F.gem_bids(), notice or F.CANCELLATION, F.marketplace(confirmed))


def run_18(later=False):
    return R.deadline_view(F.SCAN, F.listing(later), F.NOW)


def run_19(strip_issuer=False):
    return R.attachment_buyer(F.madhubani(strip_issuer), F.BODIES)


def run_20(rename_letter=False):
    return R.samastipur_results(F.samastipur(rename_letter))


def run_g4(correction=None, alert_at=None):
    return R.reconstruct_extension(F.invitations(), F.UTILITY_ORDERS, correction or F.correction(), F.timeline(alert_at),
                                   F.gem_bids(), F.CANCELLATION, F.marketplace(), F.SCAN, F.listing(), F.NOW)


class TestB11_16(B11Case):
    """B11.16 The BSPTCL 46 timeline flags an alert delivered after the original 4 December close."""

    def test_a_original(self):
        out = run_16()
        self.assertEqual([k for k, _ in out["order"]], ["publication", "discovery", "alert"])
        self.assertEqual((out["publication_lead_min"], out["discovery_lag_min"], out["alert_lag_min"]), (75, 20, 27))
        self.assertEqual((out["alert_minus_close_min"], out["late_alert"]), (-48, False))
        self.assertEqual(digest(out), D16)

    def test_b_changed(self):
        original = run_16()
        out = run_16(alert_at="2026-12-04T15:01")
        self.assertEqual((out["alert_minus_close_min"], out["late_alert"], out["found"]), (1, True, True))
        self.assertEqual(out["order"][:2], original["order"][:2])
        self.assertEqual((out["publication_lead_min"], out["discovery_lag_min"]), (75, 20))
        self.assertEqual(self.rejected(run_16, alert_at="2026-12-04T14:00").reason, "timeline-out-of-order")

    def test_a_replay(self):
        again = self.assert_replay("b11-16", run_16, D16)
        self.assertFalse(again["late_alert"])


class TestB11_17(B11Case):
    """B11.17 The board cancellation changes only the full GeM bid it prints and keeps marketplace state apart."""

    def test_a_original(self):
        out = run_17()
        self.assertEqual(out[F.GEM_ID], {"buyer": "BSPTCL", "status": "cancelled", "cancelled_by": "BSPTCL-SYN-CANC-1",
                                         "marketplace": "confirmed-cancelled"})
        self.assertEqual(out["GEM/2026/B/798757"]["status"], "active")
        self.assertEqual(digest(out), D17)

    def test_b_changed(self):
        out = run_17(confirmed=False)
        self.assertEqual((out[F.GEM_ID]["status"], out[F.GEM_ID]["marketplace"]), ("cancelled", "unresolved"))
        for sibling in ("GEM/2026/B/798757", "GEM/2026/B/7987574"):
            self.assertEqual(out[sibling], F.gem_bids()[sibling])
        two = dict(F.CANCELLATION, text=F.CANCELLATION["text"] + " Also GEM/2026/B/7987574.")
        self.assertEqual(self.rejected(run_17, notice=two).reason, "bid-id-not-unique")

    def test_a_replay(self):
        again = self.assert_replay("b11-17", run_17, D17)
        self.assertEqual(again[F.GEM_ID]["status"], "cancelled")


class TestB11_18(B11Case):
    """B11.18 A later Muzaffarpur display end suppresses the countdown and keeps both dated facts with references."""

    def test_a_original(self):
        out = run_18()
        self.assertEqual((out["state"], out["deadline"], out["countdown_min"]), ("agreed", "2026-12-22T15:00", 11820))
        self.assertEqual(digest(out), D18)

    def test_b_changed(self):
        original = run_18()
        out = run_18(later=True)
        self.assertEqual((out["state"], out["deadline"], out["countdown_min"]), ("conflict", None, None))
        self.assertEqual(out["facts"][0], original["facts"][0])
        self.assertEqual(out["facts"][0]["page"], 1)
        self.assertEqual(out["facts"][1], {"source": "district-listing", "url": F.listing()["url"],
                                           "value": "2026-12-27T15:00"})

    def test_a_replay(self):
        again = self.assert_replay("b11-18", run_18, D18)
        self.assertEqual(again["countdown_min"], 11820)


class TestB11_19(B11Case):
    """B11.19 A Madhubani attachment without issuer marks gets no buyer, never the collector of the hosting site."""

    def test_a_original(self):
        out = run_19()
        self.assertEqual((out["MDB-SYN-01"]["buyer"], out["MDB-SYN-02"]["buyer"]), ("RWD-MDB", "DM-MDB"))
        self.assertEqual(digest(out), D19)

    def test_b_changed(self):
        original = run_19()
        out = run_19(strip_issuer=True)
        self.assertEqual(out["MDB-SYN-01"], {"buyer": None, "state": "issuer-unresolved",
                                             "host": "madhubani.bihar.invalid"})
        self.assertEqual(out["MDB-SYN-02"], original["MDB-SYN-02"])
        mixed = [dict(F.madhubani()[0], attachment={"letterhead": "Collectorate, Madhubani",
                                                    "signature": "Rural Works Division, Madhubani"})]
        self.assertEqual(R.attachment_buyer(mixed, F.BODIES)["MDB-SYN-01"]["state"], "issuer-conflict")

    def test_a_replay(self):
        again = self.assert_replay("b11-19", run_19, D19)
        self.assertEqual(again["MDB-SYN-01"]["state"], "assigned")


class TestB11_20(B11Case):
    """B11.20 A renamed supplier letter stays out; two names for one Samastipur invitation stay one opportunity."""

    def test_a_original(self):
        out = run_20()
        self.assertEqual(out["opportunities"][NIT12]["files"], ["NIT_12_2026.pdf", "Tender_notice_copy.pdf"])
        self.assertEqual(len(out["opportunities"][NIT12]["contents"]), 1)
        self.assertEqual(out["excluded"], [{"file": "rates_letter.pdf", "reason": "no-invitation-clause"}])
        self.assertEqual(digest(out), D20)

    def test_b_changed(self):
        original = run_20()
        out = run_20(rename_letter=True)
        self.assertEqual(out["excluded"], [{"file": "NIT_12_2026_tender_notice.pdf", "reason": "no-invitation-clause"}])
        self.assertEqual(out["opportunities"], original["opportunities"])
        self.assertEqual(sorted(out["opportunities"]), [NIT12, NIT13])

    def test_a_replay(self):
        again = self.assert_replay("b11-20", run_20, D20)
        self.assertEqual(len(again["opportunities"]), 2)


class TestGroupB11_4(B11Case):
    """B11-4 The late BSPTCL 46 extension is rebuilt with its lag while unrelated lots and bids keep their values."""

    def test_group_check(self):
        out = run_g4()
        self.assertEqual(out["changed_lots"], [F.NIT46 + "#01", F.NIT46 + "#02"])
        self.assertEqual(out["invitations"][F.NIT35], F.invitations()[F.NIT35])
        self.assertEqual(out["invitations"][F.GEN46], F.invitations()[F.GEN46])
        self.assertEqual((out["timeline"]["publication_lead_min"], out["timeline"]["late_alert"]), (75, False))
        self.assertEqual(out["bids_changed"], [F.GEM_ID])
        self.assertEqual(out["muzaffarpur"]["state"], "agreed")
        one_lot = run_g4(correction=F.correction(lots=("02",)))
        self.assertEqual(one_lot["changed_lots"], [F.NIT46 + "#02"])
        self.assertEqual(one_lot["invitations"][F.NIT46]["lots"]["01"]["close"], "2026-12-04T15:00")
        self.assertEqual(self.rejected(run_g4, correction=F.correction(lots=())).reason, "lot-scope-missing")
        self.assertTrue(run_g4(alert_at="2026-12-04T15:01")["timeline"]["late_alert"])
        self.assert_replay("b11-g4", run_g4, DG4)
