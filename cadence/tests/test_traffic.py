import unittest

from cadence.proofs import prove
from cadence.traffic import traffic


def hour(start, arrivals):
    return dict(start=f"2024-02-{start}:00:00+05:30", arrivals=arrivals)


class Profiles(unittest.TestCase):
    def test_traffic_examples(self):
        for n in range(5, 9):
            with self.subTest(n=n):
                prove(n)

    def test_no_cross_gap_bursts_or_calendar_rollover(self):
        hours = [hour("28T07", 2), hour("29T00", 8), hour("29T07", 4), hour("29T01", 8)]
        got = traffic(dict(hours=hours))
        self.assertEqual(got["bursts"], [])
        self.assertEqual(got["weekday"]["mean_arrivals"]["07:00"], 3)
        self.assertEqual(got["weekday"]["peak_bands"], ["00:00", "01:00"])
        self.assertEqual(got["month_end"], {"2024-02-29": 20})
        self.assertEqual(got, traffic(dict(hours=hours[::-1])))

    def test_bad_samples(self):
        first = hour("11T10", 4)
        for second in (first, hour("11T11", -1), dict(start="2024-02-11T11:00:00Z", arrivals=4)):
            with self.assertRaises(ValueError):
                traffic(dict(hours=[first, second]))
