"""B26 group 2 (Kerala): A, B and A-prime runs on channel checks, local works, board orders, sightings and dates."""
from v3.b26 import fixtures as F
from v3.b26 import kerala as K
from v3.b26.common import diff, digest
from v3.b26.tests.base import B26Case

D06 = "0f3d9871a040c31492045e9f05417ec2fae8d827c0e5b380b7ecd07eaf6ecfa5"
D07 = "9d390b218f08548b4bfb69cb3f4335dd522d93d9ec8ac15af90dcc96643cb3b3"
D08 = "ae9ff3c5c36904ca6f2839066abbea5478128196be42c264c796541762e1d506"
D09 = "e6eeeaef89c7481fb508a1a00aebab85793ea7aa7222efd40ffd51df7c563f59"
D10 = "f8f41a3631168c9cd7965ca88e6bd3b8a2f2614b43fac6ae8f2cc129652f0c7d"
DG2 = "37200fbeacfad03af3355f42fb45a62e98696e976267c60b80d8fd0f21eb793a"
GP31 = "SYN-GP-0712/WORKS/31/2026-27"
GP08 = "SYN-GP-0745/WORKS/08/2026-27"
MUN22 = "SYN-MUN-KL09/ENG/22/2026-27"
SUPERVISOR = "SYN Assistant Engineer, LSGD Sub Division, Perambra"


def run_06(omit=False):
    return K.channel_omissions(F.kl_local_sample(), F.kl_department_extract(omit), F.KL_PERIOD)


def run_07(supervisor=SUPERVISOR):
    return K.read_local_works(F.kl_local_works(supervisor), F.KL_PANCHAYATS)


def run_08(electricity_supplier=False):
    return [K.read_order(o, F.KL_BOARDS) for o in F.kl_orders(electricity_supplier)]


def run_09(later_copy=False):
    return K.add_sightings(F.kl_panchayat_bids(), F.kl_district_sightings(later_copy))


def run_10(moved=False):
    return K.submission_history(F.KL_ML_ORIGINAL, F.kl_ml_revisions(moved))


def run_g2(omit=False):
    return K.group_check(F.kl_local_sample(), F.kl_department_extract(omit), F.KL_PERIOD, F.kl_panchayat_bids(),
                         F.kl_district_sightings(), F.kl_local_works(), F.KL_PANCHAYATS)


class TestB26_06(B26Case):
    """B26.06 A local invitation missing from the department board is reported as a channel omission."""

    def test_a_original(self):
        out = run_06()
        self.assertEqual([(c["ref"], c["status"]) for c in out["checked"]],
                         [(GP31, "on-board"), (GP08, "on-board"), (MUN22, "on-board")])
        self.assertEqual(out["checked"][0]["board_tender"], "SYN-2026_LSGD_701233_1")
        self.assertEqual((out["counted"], out["omissions"]), (3, []))
        self.assertEqual(out["outside_period"], ["SYN-GP-0712/WORKS/19/2026-27"])
        self.assertEqual(digest(out), D06)

    def test_b_changed(self):
        original = run_06()
        out = run_06(omit=True)
        self.assertEqual(out["omissions"], [{"ref": GP08, "kind": "panchayat", "channel": "department-board",
                                             "reason": "absent-from-department-board",
                                             "local_source": F.KL_LSG + "/gp-0745/08"}])
        self.assertEqual(out["counted"], 3)
        self.assertEqual(out["checked"][1]["status"], "channel-omission")
        self.assertEqual([out["checked"][0], out["checked"][2]], [original["checked"][0], original["checked"][2]])
        self.assertEqual(out["outside_period"], original["outside_period"])

    def test_a_replay(self):
        again = self.assert_replay("b26-06", run_06, D06, between=lambda: run_06(omit=True))
        self.assertEqual(again["omissions"], [])


class TestB26_07(B26Case):
    """B26.07 The signed local works notice names the contracting panchayat apart from its supervising office."""

    def test_a_original(self):
        out = run_07()
        self.assertEqual(out["contracting"], {"id": "SYN-KL-GP-0712", "name": "SYN Grama Panchayat 0712",
                                              "code": "G-0712", "district": "Kozhikode", "signed_as": "Secretary"})
        self.assertEqual(out["supervising"], {"office": SUPERVISOR, "sanction_no": "SYN-TS/PBR/118/2026"})
        self.assertEqual(digest(out), D07)

    def test_b_changed(self):
        original = run_07()
        other = "SYN Assistant Executive Engineer, LSGD Sub Division, Vadakara"
        out = run_07(other)
        self.assertEqual(out["supervising"]["office"], other)
        self.assertEqual(out["contracting"], original["contracting"])
        self.assertEqual(out["ref"], original["ref"])
        notice = F.kl_local_works()
        notice["signatory"]["panchayat_code"] = "G-0999"
        err = self.rejected(K.read_local_works, notice, F.KL_PANCHAYATS)
        self.assertEqual((err.reason, err.detail), ("panchayat-code-unknown", {"ref": GP31, "code": "G-0999"}))

    def test_a_replay(self):
        other = "SYN Assistant Executive Engineer, LSGD Sub Division, Vadakara"
        again = self.assert_replay("b26-07", run_07, D07, between=lambda: run_07(other))
        self.assertEqual(again["contracting"]["id"], "SYN-KL-GP-0712")


class TestB26_08(B26Case):
    """B26.08 A water board buying from the electricity board keeps its buyer identity apart from the supplier."""

    def test_a_original(self):
        water, power = run_08()
        self.assertEqual((water["buyer"], water["supplier"], water["supplier_is_board"]),
                         ("SYN Kerala Water Authority", "SYN Pumpsets Private Limited", False))
        self.assertEqual((power["buyer"], power["supplier"]),
                         ("SYN Kerala State Electricity Board", "SYN Transformers and Switchgear Limited"))
        self.assertEqual(digest(run_08()), D08)

    def test_b_changed(self):
        original = run_08()
        water, power = run_08(electricity_supplier=True)
        self.assertEqual((water["buyer"], water["supplier"], water["supplier_is_board"]),
                         ("SYN Kerala Water Authority", "SYN Kerala State Electricity Board", True))
        self.assertEqual(power, original[1])
        order = F.kl_orders(True)[0]
        order["counterparty"] = "Supplier: SYN Kerala Water Authority"
        err = self.rejected(K.read_order, order, F.KL_BOARDS)
        self.assertEqual((err.reason, err.detail), ("buyer-and-supplier-identical", {"order": "ORD-KWA-1"}))

    def test_a_replay(self):
        again = self.assert_replay("b26-08", run_08, D08, between=lambda: run_08(electricity_supplier=True))
        self.assertEqual(again[0]["buyer"], "SYN Kerala Water Authority")


class TestB26_09(B26Case):
    """B26.09 A district register copy of a panchayat notice adds a source without adding an opportunity."""

    def test_a_original(self):
        out = run_09()
        self.assertEqual(out["opportunity_count"], 2)
        self.assertEqual([[s["role"] for s in b["sources"]] for b in out["bids"]],
                         [["panchayat", "district-register"], ["panchayat"]])
        self.assertEqual(out["review"], [])
        self.assertEqual(digest(out), D09)

    def test_b_changed(self):
        original = run_09()
        out = run_09(later_copy=True)
        self.assertEqual(out["opportunity_count"], 2)
        self.assertEqual([s["url"] for s in out["bids"][0]["sources"]],
                         [F.KL_LSG + "/gp-0712/31", "https://kl-district-kkd.invalid/register/2026/11/p3",
                          "https://kl-district-kkd.invalid/register/2026/11/p9"])
        self.assertEqual(out["bids"][1], original["bids"][1])
        sightings = F.kl_district_sightings(True)
        sightings[1]["scope"] = "Compound wall at ward 6 school"
        moved = K.add_sightings(F.kl_panchayat_bids(), sightings)
        self.assertEqual(moved["review"], [{"local_ref": GP31, "url": "https://kl-district-kkd.invalid/register/2026/11/p9",
                                            "reason": "scope-differs"}])
        self.assertEqual(moved["bids"], original["bids"])

    def test_a_replay(self):
        again = self.assert_replay("b26-09", run_09, D09, between=lambda: run_09(later_copy=True))
        doubled = K.add_sightings(F.kl_panchayat_bids(), F.kl_district_sightings() * 2)
        self.assertEqual(doubled, again)


class TestB26_10(B26Case):
    """B26.10 A Malayalam correction moving the closing date keeps the earlier deadline and its original wording."""

    def test_a_original(self):
        out = run_10()
        self.assertEqual((out["original"], out["current"]), ("2026-12-12T15:00", "2026-12-12T15:00"))
        self.assertEqual([(h["id"], h["deadline"]) for h in out["history"]],
                         [("ML-31-ORIG", "2026-12-12T15:00"), ("ML-31-CORR-1", "2026-12-12T15:00")])
        self.assertFalse(out["history"][1]["moves_deadline"])
        self.assertEqual(out["history"][0]["clause"], F.KL_ML_ORIGINAL["clause"])
        self.assertEqual(digest(out), D10)

    def test_b_changed(self):
        original = run_10()
        out = run_10(moved=True)
        self.assertEqual((out["original"], out["current"]), ("2026-12-12T15:00", "2026-12-14T15:00"))
        self.assertEqual(out["history"][0], original["history"][0])
        self.assertEqual((out["history"][1]["previous"], out["history"][1]["moves_deadline"]),
                         ("2026-12-12T15:00", True))
        self.assertIn("14.12.2026", out["history"][1]["clause"])
        late = [{"id": "ML-31-CORR-0", "issued_on": "2026-10-30", "clause": F.kl_ml_revisions()[0]["clause"]}]
        err = self.rejected(K.submission_history, F.KL_ML_ORIGINAL, late)
        self.assertEqual((err.reason, err.detail), ("revision-predates-history", {"revision": "ML-31-CORR-0"}))

    def test_a_replay(self):
        again = self.assert_replay("b26-10", run_10, D10, between=lambda: run_10(moved=True))
        twice = K.submission_history(F.KL_ML_ORIGINAL, F.kl_ml_revisions(False) * 2)
        self.assertEqual(twice, again)


class TestGroupB26_2(B26Case):
    """B26-2 A local self-government tender absent from the department board stays counted from its local source."""

    def test_group_check(self):
        out = run_g2()
        self.assertEqual((out["tender_count"], out["opportunity_count"], out["channel_gaps"]), (3, 2, []))
        changed = run_g2(omit=True)
        self.assertEqual(changed["tender_count"], 3)
        self.assertEqual([(t["ref"], t["board"], t["sources"]) for t in changed["tenders"]][1],
                         (GP08, "channel-omission", [F.KL_LSG + "/gp-0745/08"]))
        self.assertEqual([g["ref"] for g in changed["channel_gaps"]], [GP08])
        self.assertEqual(changed["tenders"][0], out["tenders"][0])
        self.assertEqual(len(changed["tenders"][0]["sources"]), 2)
        self.assertEqual((changed["contracting"], changed["supervising"]), ("SYN-KL-GP-0712", SUPERVISOR))
        self.assertEqual(sorted(diff(out, changed)), ["channel_gaps", "tenders"])
        again = self.assert_replay("b26-g2", run_g2, DG2, between=lambda: run_g2(omit=True))
        self.assertEqual(again["channel_gaps"], [])
