from live.tests import _b03_1_support as S  # arms the tripwire before live code loads
import copy
from datetime import UTC, datetime
import unittest

from live.scan import ScanRefused, canonical, check_plan, freeze_plan, ist_day, locate

Tripwire = S.Tripwire
LOW = "RWD-DIV-ARARIA-07"


class Partitions(unittest.TestCase):
    def test_fixed_plan_represents_zero_observed_office(self):
        plan = freeze_plan(S.spec())
        self.assertEqual([g["group"] for g in plan["groups"]], [
            "2026-04-01/goods", "2026-04-01/works", "2026-04-02/goods", "2026-04-02/works"])
        goods, works = plan["groups"][0], plan["groups"][1]
        self.assertEqual(goods["named"], ["PWD-DIV-PATNA-01"])
        self.assertEqual(goods["pooled"], ["PWD-DIV-GAYA-02", LOW])
        self.assertEqual(works["named"], ["PWD-DIV-PATNA-01", "WRD-DIV-KOTA-03"])
        self.assertEqual(works["pooled"], ["PWD-DIV-GAYA-02", LOW])
        # IST midnight 2026-04-01 is 2026-03-31T18:30Z.
        self.assertEqual((works["start_utc"], works["end_utc"]),
                         ("2026-03-31T18:30:00Z", "2026-04-01T18:30:00Z"))
        self.assertEqual(plan["sha256"],
                         "599ead9691b7f155d45086fa8744ae146265a1b100922331024c8db94fd872c3")

    def test_ist_calendar_day_not_utc_day(self):
        late = datetime(2026, 4, 1, 19, 0, tzinfo=UTC)  # 00:30 IST on 2 April
        self.assertEqual(ist_day(late), "2026-04-02")
        plan = freeze_plan(S.spec())
        self.assertEqual(locate(plan, late, "works", LOW), "2026-04-02/works")

    def test_mutation_is_refused_without_state_change(self):
        plan = freeze_plan(S.spec())
        before = canonical(plan)
        cases = [
            lambda: locate(plan, datetime(2026, 4, 3, 1, 0, tzinfo=UTC), "works", LOW),
            lambda: locate(plan, datetime(2026, 4, 1, 1, 0, tzinfo=UTC), "goods", "WRD-DIV-KOTA-03"),
            lambda: locate(plan, datetime(2026, 4, 1, 1, 0, tzinfo=UTC), "works", "UNKNOWN-OFFICE"),
        ]
        for case in cases:
            with self.assertRaises(ScanRefused):
                case()
        tampered = copy.deepcopy(plan)
        tampered["groups"][0]["pooled"].remove(LOW)  # drop the low-volume office
        with self.assertRaises(ScanRefused):
            check_plan(tampered)
        with self.assertRaises(ScanRefused):
            check_plan(plan, expected="0" * 64)
        bad = S.spec()
        bad["offices"][3]["categories"] = ["roads"]
        with self.assertRaises(ScanRefused):
            freeze_plan(bad)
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


if __name__ == "__main__":
    unittest.main()
