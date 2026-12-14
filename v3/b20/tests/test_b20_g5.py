"""B20 group 5 (regional): A, B and A-prime runs on synthetic Hindi notices, samples, feeds and gap weights."""
from v3.b20 import fixtures as F
from v3.b20 import regional as R
from v3.b20.common import digest, review_record
from v3.b20.tests.base import B20Case

D21 = "142ae55d21927f5a45fa99baba531a74831b9f7b387928122126d7811222e3ea"
D22 = "11bea0faab70c313f2a047a93dd1790776c80c4796a3e62038c0a36a5d5cb337"
D23 = "5f747d7cdd1fb5f1d9ca9112c726d4f0c5ef8511987ea0a1728cbbf8ec3a9887"
D24 = "1a44781716cca905e0357d469975de306c27b9895b5f76774102aa46973618e5"
D25 = "f62b2ecf43033bf75f8a3323fcfb75ca07ad7ad339d347c21614b0585d1b6c8b"
DG5 = "5e2d01d447f5637694e0a48fdeee3e2441558c2762ababf19b9e1a7cfb5e7526"


def run_21(changed=False):
    return R.hindi_vs_official(F.hindi_records(changed))


def run_22(drop=False):
    return R.coverage_rates(F.coverage_sample(), F.coverage_matches(drop))


def run_23(hide=None):
    return R.omission_sample(F.LOCAL_SAMPLE, F.local_feed(hide))


def run_24(serial="87"):
    return R.cross_state_records(F.cross_state_notices(serial))


def run_25(double=False):
    return R.gap_breakdown(F.GAP_DENOMINATORS, F.gap_misses(double))


def run_g5():
    return R.full_value_check(F.hindi_records(True) + [F.GROUP5_EXTRA], F.hindi_serial_notices())


class TestB20_21(B20Case):
    """B20.21 Hindi numerals keep leading reference zeros and the exact rupee value after lakh conversion."""

    def test_a_original(self):
        out = run_21()
        self.assertEqual(out["HI-01"], {"ref": "12/2026-27", "ref_source": "निविदा सं. १२/२०२६-२७", "rupees": "200000",
                                        "amount_source": "₹ २ लाख", "unit": "lakh", "ref_match": True,
                                        "amount_match": True})
        self.assertEqual((out["HI-02"]["ref"], out["HI-02"]["rupees"]), ("031/2026-27", "450000"))
        self.assertEqual(digest(out), D21)

    def test_b_changed(self):
        original = run_21()
        out = run_21(changed=True)
        self.assertEqual(out["HI-01"], {"ref": "007/2026-27", "ref_source": "निविदा सं. ००७/२०२६-२७",
                                        "rupees": "125000", "amount_source": "₹ १.२५ लाख", "unit": "lakh",
                                        "ref_match": True, "amount_match": True})
        self.assertEqual(out["HI-02"], original["HI-02"])
        dropped = R.hindi_vs_official([{"id": "Z", "hindi": F.hindi_records(True)[0]["hindi"],
                                        "official": {"ref": "NIT No. 7/2026-27", "amount": "₹ 1,25,000"}}])
        self.assertEqual((dropped["Z"]["ref_match"], dropped["Z"]["amount_match"]), (False, True))
        self.assertEqual(R.read_amount("₹ १.१५ लाख")["rupees"], "115000")
        self.assertEqual(self.rejected(R.read_amount, "१.25 लाख").reason, "unreadable-amount")

    def test_a_replay(self):
        again = self.assert_replay("b20-21", run_21, D21, between=lambda: run_21(changed=True))
        self.assertEqual(again["HI-01"]["rupees"], "200000")


class TestB20_22(B20Case):
    """B20.22 Removing one state's supply matches lowers only that supply rate; its works rate is intact."""

    def test_a_original(self):
        out = run_22()
        self.assertEqual(out["UP|works"], {"rows": 4, "sampled": "4.5", "matched": "3.5", "rate": "0.7778"})
        self.assertEqual(out["UP|supply"], {"rows": 4, "sampled": "4.5", "matched": "3.5", "rate": "0.7778"})
        self.assertEqual(out["CG|supply"]["rate"], "0.4000")
        self.assertEqual(len(out), 8)
        self.assertEqual(digest(out), D22)

    def test_b_changed(self):
        original = run_22()
        out = run_22(drop=True)
        self.assertEqual(out["UP|supply"], {"rows": 4, "sampled": "4.5", "matched": "0", "rate": "0.0000"})
        self.assertEqual(out["UP|works"], original["UP|works"])
        for cell, row in original.items():
            if cell != "UP|supply":
                self.assertEqual(out[cell], row)
        self.assertEqual(self.rejected(R.coverage_rates, F.coverage_sample(), {"UP-S9"}).reason,
                         "match-outside-sample")

    def test_a_replay(self):
        again = self.assert_replay("b20-22", run_22, D22, between=lambda: run_22(drop=True))
        self.assertEqual(again["BR|works"]["rate"], "0.7778")


class TestB20_23(B20Case):
    """B20.23 Withholding a sampled district invitation from the feed yields exactly one omission."""

    def test_a_original(self):
        out = run_23()
        self.assertEqual(out, {"sample": 3, "omissions": 0, "omitted": [], "title_only_lookalikes": [],
                               "feed_rows": 4})
        self.assertEqual(digest(out), D23)

    def test_b_changed(self):
        out = run_23(("DRDA Muzaffarpur", "12/2026-27"))
        self.assertEqual((out["omissions"], out["omitted"]), (1, ["DRDA Muzaffarpur|12/2026-27"]))
        self.assertEqual(out["title_only_lookalikes"], ["DRDA Muzaffarpur|12/2026-27"])
        self.assertEqual((out["sample"], out["feed_rows"]), (3, 3))
        late = dict(F.LOCAL_SAMPLE, selected_at="2026-12-09T11:00")
        self.assertEqual(self.rejected(R.omission_sample, late, F.local_feed()).reason, "sample-not-independent")

    def test_a_replay(self):
        again = self.assert_replay("b20-23", run_23, D23, between=lambda: run_23(("DRDA Muzaffarpur", "12/2026-27")))
        self.assertEqual(again["omissions"], 0)


class TestB20_24(B20Case):
    """B20.24 The same fiscal year and serial in two states stay two procurement records."""

    def test_a_original(self):
        out = run_24()
        self.assertEqual(out["count"], 2)
        self.assertEqual(out["records"]["BR|building construction department|2026-27|112"]["hosts"],
                         ["br-district", "br-state"])
        self.assertEqual(digest(out), D24)

    def test_b_changed(self):
        original = run_24()
        out = run_24("112")
        self.assertEqual(out["count"], 2)
        self.assertEqual(sorted(out["records"]), ["BR|building construction department|2026-27|112",
                                                  "UP|building construction department|2026-27|112"])
        br = "BR|building construction department|2026-27|112"
        self.assertEqual(out["records"][br], original["records"][br])
        self.assertEqual(out["records"]["UP|building construction department|2026-27|112"]["title"],
                         "Tehsil record room (synthetic)")

    def test_a_replay(self):
        again = self.assert_replay("b20-24", run_24, D24, between=lambda: run_24("112"))
        self.assertEqual(again["count"], 2)


class TestB20_25(B20Case):
    """B20.25 Each state's misses reconcile by one primary channel over its disclosed sample weight."""

    def test_a_original(self):
        out = run_25()
        self.assertEqual(out["BR"], {"denominator": "40", "missed_weight": "4.5", "miss_rate": "0.1125",
                                     "by_channel": {"gem": {"weight": "1", "share": "0.0250"},
                                                    "sealed": {"weight": "3.5", "share": "0.0875"}},
                                     "unassigned": [], "reconciles": True})
        self.assertEqual(out["UP"]["by_channel"]["authority-board"], {"weight": "3", "share": "0.0600"})
        self.assertEqual(sorted(out), ["BR", "CG", "MP", "UP"])
        self.assertEqual(digest(out), D25)

    def test_b_changed(self):
        original = run_25()
        out = run_25(double=True)
        br = out["BR"]
        self.assertEqual(br["by_channel"], {"gem": {"weight": "1", "share": "0.0250"},
                                            "sealed": {"weight": "2", "share": "0.0500"}})
        self.assertEqual(br["unassigned"], [{"id": "M-BR-3", "weight": "1.5", "reason": "not-exactly-one-primary-channel",
                                             "channels": ["pr", "sealed"]}])
        self.assertEqual((br["missed_weight"], br["denominator"]), ("4.5", "40"))
        channel_sum = sum(float(v["weight"]) for v in br["by_channel"].values())
        self.assertEqual(channel_sum + 1.5, 4.5)
        for state in ("UP", "MP", "CG"):
            self.assertEqual(out[state], original[state])

    def test_a_replay(self):
        again = self.assert_replay("b20-25", run_25, D25, between=lambda: run_25(double=True))
        self.assertTrue(all(s["reconciles"] for s in again.values()))


class TestGroupB20_5(B20Case):
    """B20-5 A Hindi numeral in an amount keeps its full value; serial zeros keep records apart."""

    def test_group_check(self):
        out = run_g5()
        self.assertTrue(out["all_match"])
        self.assertEqual(out["compared"]["HI-01"]["rupees"], "125000")
        self.assertEqual(out["compared"]["HI-02"]["rupees"], "450000")
        self.assertEqual(out["compared"]["HI-03"], {"ref": "045/2026-27", "ref_source": "निविदा सं. ०४५/२०२६-२७",
                                                    "rupees": "1234567", "amount_source": "₹ १२.३४५६७ लाख",
                                                    "unit": "lakh", "ref_match": True, "amount_match": True})
        self.assertEqual((out["records"], out["serials"]), (2, ["007", "7"]))
        self.assertEqual(R.read_amount("२.५ करोड़")["rupees"], "25000000")
        self.assertEqual(R.read_amount("₹ ०.७५ लाख")["rupees"], "75000")
        record = review_record("B20-5", out, run_g5())
        self.assertEqual((record["diff"], record["review"]), ([], "pending-private-review"))
        ledger = self.ledger()
        self.assertEqual(ledger.put("b20-g5", record), "written")
        self.assertEqual(ledger.put("b20-g5", review_record("B20-5", out, run_g5())), "duplicate")
        self.assertEqual(digest(out), DG5)
