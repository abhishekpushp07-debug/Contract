import _b03_1_support as S  # arms the tripwire before live code loads
import copy
from datetime import UTC, datetime
import unittest

from live.scan import ScanRefused, canonical, check_plan, freeze_plan, ist_day, locate

Tripwire = S.Tripwire
LOW = "RWD-DIV-ARARIA-07"
LATE = datetime(2026, 4, 1, 19, 0, tzinfo=UTC)  # 00:30 IST on 2 April


class Partitions(unittest.TestCase):
    def test_fixed_plan_represents_zero_observed_office(self):
        plan = freeze_plan(S.spec())
        self.assertEqual([g["group"] for g in plan["groups"]], [
            "2026-04-01/goods", "2026-04-01/works", "2026-04-02/goods", "2026-04-02/works"])
        goods, works = plan["groups"][0], plan["groups"][1]
        self.assertEqual(goods["named"], ["MPD-DIV-REWA-09", "PWD-DIV-PATNA-01"])
        self.assertEqual(goods["pooled"], ["DEO-DIV-SAHARSA-05", "PWD-DIV-GAYA-02", LOW])
        self.assertEqual(works["named"], ["MPD-DIV-REWA-09", "PWD-DIV-PATNA-01", "WRD-DIV-KOTA-03"])
        self.assertEqual(works["pooled"], ["DEO-DIV-SAHARSA-05", "PWD-DIV-GAYA-02", LOW])
        self.assertEqual((goods["named_buyers"], goods["pooled_buyers"]),
                         (["BR-PWD", "MP-MPD"], ["BR-DEO", "BR-RWD"]))
        self.assertEqual((works["named_buyers"], works["pooled_buyers"]),
                         (["BR-PWD", "MP-MPD", "RJ-WRD"], ["BR-DEO", "BR-RWD"]))
        # IST midnight 2026-04-01 is 2026-03-31T18:30Z.
        self.assertEqual((works["start_utc"], works["end_utc"], works["window_id"]),
                         ("2026-03-31T18:30:00Z", "2026-04-01T18:30:00Z",
                          "2026-03-31T18:30:00Z/2026-04-01T18:30:00Z"))
        self.assertEqual((plan["valid_from"], plan["valid_until"]),
                         ("2026-03-01T00:00:00Z", "2026-06-01T00:00:00Z"))
        self.assertEqual(plan["sha256"], "25a0c90b92b3551d0e1402ec8ba07ab7fc142ae614d50740d86c18456f982e41")

    def test_threshold_is_inclusive_for_offices_and_buyers(self):
        works = freeze_plan(S.spec())["groups"][1]
        # observed == low_volume_max (2) is low volume; 3 is not.
        self.assertIn("DEO-DIV-SAHARSA-05", works["pooled"])
        self.assertIn("MPD-DIV-REWA-09", works["named"])
        self.assertIn("BR-DEO", works["pooled_buyers"])
        self.assertIn("MP-MPD", works["named_buyers"])

    def test_ist_calendar_day_not_utc_day(self):
        self.assertEqual(ist_day(LATE), "2026-04-02")
        plan = freeze_plan(S.spec())
        self.assertEqual(locate(plan, plan["sha256"], LATE, "works", LOW), "2026-04-02/works")

    def test_mutation_is_refused_without_state_change(self):
        plan = freeze_plan(S.spec())
        sha, before = plan["sha256"], canonical(plan)
        early = datetime(2026, 4, 3, 1, 0, tzinfo=UTC)
        mid = datetime(2026, 4, 1, 1, 0, tzinfo=UTC)
        for case in (lambda: locate(plan, sha, early, "works", LOW),
                     lambda: locate(plan, sha, mid, "goods", "WRD-DIV-KOTA-03"),
                     lambda: locate(plan, sha, mid, "works", "UNKNOWN-OFFICE"),
                     lambda: locate(plan, sha, datetime(2026, 4, 1, 1, 0), "works", LOW),
                     lambda: ist_day(datetime(2026, 4, 1)),
                     lambda: check_plan(plan, None),
                     lambda: check_plan(plan, "0" * 64)):
            with self.assertRaises(ScanRefused):
                case()
        tampered = copy.deepcopy(plan)
        tampered["groups"][0]["pooled"].remove(LOW)  # drop the low-volume office
        with self.assertRaises(ScanRefused):
            check_plan(tampered, sha)
        for key, value in (("categories", "works"), ("dates", "2026-04-01"), ("offices", "x"),
                           ("events", None), ("valid_until", "2026-02-01T00:00:00Z"),
                           ("valid_from", "2026-03-01T00:00:00"), ("low_volume_max", True),
                           ("route", 7)):
            with self.assertRaises(ScanRefused, msg=key):
                freeze_plan(dict(S.spec(), **{key: value}))
        bad = S.spec()
        bad["offices"][3]["categories"] = ["roads"]
        with self.assertRaises(ScanRefused):
            freeze_plan(bad)
        for junk in (None, [], {"dates": []}, dict(S.spec(), offices=[3])):
            with self.assertRaises(ScanRefused):
                freeze_plan(junk)
        self.assertEqual(canonical(plan), before)

    def test_replay_is_byte_identical(self):
        one, two = freeze_plan(S.spec()), freeze_plan(copy.deepcopy(S.spec()))
        self.assertEqual(canonical(one).encode(), canonical(two).encode())
        store = {}
        for plan in (one, two):
            store.setdefault(plan["sha256"], canonical(plan))
        self.assertEqual(len(store), 1)
        shuffled = S.spec()
        shuffled["offices"].reverse()
        self.assertEqual(freeze_plan(shuffled)["sha256"], one["sha256"])



class Validity(unittest.TestCase):
    def test_validity_compares_instants_not_strings(self):
        # Fractional seconds sort wrongly as text ("0.5Z" < "0Z" is false, "00.5" < "00Z" is true).
        for low, high in (("2026-03-01T00:00:00.5Z", "2026-03-01T00:00:00Z"),
                          ("2026-03-01T00:00:00Z", "2026-03-01T00:00:00Z")):
            with self.assertRaises(ScanRefused):
                freeze_plan(dict(S.spec(), valid_from=low, valid_until=high))
        plan = freeze_plan(dict(S.spec(), valid_until="2026-06-01T00:00:00.250Z"))
        self.assertEqual(plan["valid_until"], "2026-06-01T00:00:00.250000Z")


if __name__ == "__main__":
    unittest.main()
