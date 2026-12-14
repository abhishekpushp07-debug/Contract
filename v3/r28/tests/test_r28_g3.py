"""R28 group 3 (calendar ranges): A, B and A-prime runs on synthetic notices in issuer time."""
import unittest

from v3.r28 import dates as D
from v3.r28 import engine as E
from v3.r28 import fixtures as F
from v3.r28.core import Rejected, digest
from v3.r28.decision import Filters

LATE = "2026-12-14T18:20:00Z"  # 23:50 in the issuer's zone


def by_id(notices, nid):
    return next(n for n in notices if n["id"] == nid)


class TestR28_11(unittest.TestCase):
    """R28.11 Both boundary dates qualify; the preceding day and the next midnight fall outside."""

    def run_original(self):
        return {n["id"]: D.published_in(n, "2026-12-01", "2026-12-07") for n in F.g3_publications()}

    def test_a_original(self):
        self.assertEqual(self.run_original(), {"P-FROM": True, "P-LAST": True, "P-BEFORE": False})
        window = D.day_window("2026-12-01", "2026-12-07", F.TZ)
        self.assertEqual((window["start"].isoformat(), window["end"].isoformat()),
                         ("2026-11-30T18:30:00+00:00", "2026-12-07T18:30:00+00:00"))

    def test_b_changed(self):
        base = self.run_original()
        notices = F.g3_publications()
        by_id(notices, "P-LAST")["published"] = "2026-12-08T00:00:00"
        changed = {n["id"]: D.published_in(n, "2026-12-01", "2026-12-07") for n in notices}
        self.assertFalse(changed["P-LAST"])
        # Siblings: the from-boundary and the preceding day are unchanged.
        self.assertEqual({k: v for k, v in changed.items() if k != "P-LAST"},
                         {k: v for k, v in base.items() if k != "P-LAST"})
        self.assertTrue(D.published_in(by_id(notices, "P-LAST"), "2026-12-01", "2026-12-08"))
        with self.assertRaises(Rejected) as refused:
            D.day_window("2026-12-07", "2026-12-01", F.TZ)
        self.assertEqual(refused.exception.reason, "empty_date_range")

    def test_a_replay(self):
        first = self.run_original()
        notices = F.g3_publications()
        by_id(notices, "P-LAST")["published"] = "2026-12-08T00:00:00"
        D.published_in(by_id(notices, "P-LAST"), "2026-12-01", "2026-12-07")
        self.assertEqual(digest(self.run_original()), digest(first))


class TestR28_12(unittest.TestCase):
    """R28.12 A publication date never fills a missing or unverified submission start."""

    RANGE = ("2026-12-01", "2026-12-07")

    def run_original(self, notices=None):
        notices = notices or F.g3_starts()
        states = {n["id"]: D.start_in(n, n["lots"][0], *self.RANGE) for n in notices}
        f = Filters({"start_from": self.RANGE[0], "start_to": self.RANGE[1]})
        return states, E.search(notices, f, F.registry(), F.NOW)["ids"]

    def test_a_original(self):
        states, ids = self.run_original()
        self.assertEqual(states, {"S-1": True, "S-2": True, "S-3": None})
        self.assertEqual(ids, ["S-1", "S-2"])

    def test_b_changed(self):
        base_states, _ = self.run_original()
        notices = F.g3_starts()
        target = by_id(notices, "S-1")
        target["lots"][0]["start"] = None
        self.assertTrue(D.published_in(target, *self.RANGE))
        states, ids = self.run_original(notices)
        self.assertIsNone(states["S-1"])
        self.assertIsNone(D.verified_start(target, target["lots"][0]))
        self.assertEqual(ids, ["S-2"])
        # Sibling: S-2's verified start is unchanged; S-3's unverified start stays unknown.
        self.assertEqual((states["S-2"], states["S-3"]), (base_states["S-2"], None))

    def test_a_replay(self):
        first = self.run_original()
        notices = F.g3_starts()
        notices[0]["lots"][0]["start"] = None
        self.run_original(notices)
        self.assertEqual(digest(self.run_original()), digest(first))


class TestR28_13(unittest.TestCase):
    """R28.13 The latest verified extension beyond the closing interval removes the notice."""

    RANGE = ("2026-12-15", "2026-12-21")

    def run_original(self, notices=None):
        notices = notices or F.g3_closings()
        f = Filters({"closing_from": self.RANGE[0], "closing_to": self.RANGE[1]})
        return E.search(notices, f, F.registry(), F.NOW)["lots"]

    def test_a_original(self):
        self.assertEqual(self.run_original(), {"C-1": ["01"], "C-2": ["01"]})
        c1 = F.g3_closings()[0]
        self.assertEqual(D.effective_closing(c1, c1["lots"][0]), "2026-12-20T15:00")

    def test_b_changed(self):
        base = self.run_original()
        notices = F.g3_closings()
        notices[0]["corrections"].append(F.g3_extension())
        self.assertEqual(D.effective_closing(notices[0], notices[0]["lots"][0]), "2026-12-22T15:00")
        changed = self.run_original(notices)
        self.assertEqual(changed, {"C-2": ["01"]})
        self.assertEqual(D.closing_lots(notices[0], "2026-12-15", "2026-12-22"), ["01"])
        # Siblings: C-2 and C-1's lot 02 keep their deadlines.
        self.assertEqual(changed["C-2"], base["C-2"])
        self.assertEqual(D.effective_closing(notices[0], notices[0]["lots"][1]), "2027-01-15T15:00")

    def test_a_replay(self):
        first = self.run_original()
        notices = F.g3_closings()
        notices[0]["corrections"].append(F.g3_extension())
        self.run_original(notices)
        again = self.run_original()
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(len(F.g3_closings()[0]["corrections"]), 1)


class TestR28_14(unittest.TestCase):
    """R28.14 Closing-today is computed in issuer time from a fixed instant; the device zone is display only."""

    def run_original(self, device="Asia/Kolkata"):
        return D.closing_soon(F.g3_today(), LATE, "today", device_tz=device)

    def test_a_original(self):
        result = self.run_original()
        self.assertEqual(result["ids"], ["T-1"])
        self.assertEqual(result["device_clock"], "2026-12-14 23:50")

    def test_b_changed(self):
        base = self.run_original()
        for device, clock in (("Asia/Tokyo", "2026-12-15 03:20"), ("America/Los_Angeles", "2026-12-14 10:20")):
            moved = self.run_original(device)
            self.assertEqual(moved["device_clock"], clock)
            self.assertEqual(moved["ids"], base["ids"])
            # Sibling: the seven-day preset is equally unaffected.
            self.assertEqual(D.closing_soon(F.g3_today(), LATE, "7d", device_tz=device)["ids"], ["T-1", "T-2"])
        with self.assertRaises(Rejected) as refused:
            D.closing_soon(F.g3_today(), LATE, "tomorrow")
        self.assertEqual(refused.exception.reason, "unknown_preset")

    def test_a_replay(self):
        first = self.run_original()
        self.run_original("Asia/Tokyo")
        self.assertEqual(digest(self.run_original()), digest(first))


class TestR28_15(unittest.TestCase):
    """R28.15 A date-only deadline matches the final selected day and keeps its day precision."""

    RANGE = ("2026-12-14", "2026-12-20")

    def run_original(self, notices=None):
        notices = notices or F.g3_precision()
        return {n["id"]: (D.closing_in(n, n["lots"][0], *self.RANGE), D.deadline_view(n, n["lots"][0]))
                for n in notices}

    def test_a_original(self):
        result = self.run_original()
        self.assertEqual(result["D-1"], (True, {"date": "2026-12-20", "time": "17:00", "precision": "minute",
                                                "text": "20 Dec 2026, 17:00 IST"}))
        self.assertFalse(result["D-3"][0])

    def test_b_changed(self):
        base = self.run_original()
        notices = F.g3_precision()
        notices[0]["lots"][0]["closing"] = "2026-12-20"
        result = self.run_original(notices)
        self.assertEqual(result["D-1"], (True, {"date": "2026-12-20", "time": None, "precision": "day",
                                                "text": "20 Dec 2026 (time not stated)"}))
        self.assertNotIn(":", result["D-1"][1]["text"])
        self.assertEqual(D.closing_lots(notices[0], "2026-12-20", "2026-12-20"), ["01"])
        self.assertEqual(D.closing_lots(notices[0], "2026-12-21", "2026-12-21"), [])
        # Siblings: D-2's timed view and D-3's exclusion are unchanged.
        self.assertEqual(result["D-2"], base["D-2"])
        self.assertEqual(result["D-3"], base["D-3"])

    def test_a_replay(self):
        first = self.run_original()
        notices = F.g3_precision()
        notices[0]["lots"][0]["closing"] = "2026-12-20"
        self.run_original(notices)
        self.assertEqual(digest(self.run_original()), digest(first))


class TestGroupR28_3(unittest.TestCase):
    """R28-3 An invitation published today without a start date stays unknown for start ranges."""

    def scenario(self):
        today = F.notice("TODAY-1", "auth-br-bcd", [F.lot("01")], published="2026-12-14T09:30")
        notices = [today] + F.g3_starts()
        day = "2026-12-14"
        return {
            "published": E.search(notices, Filters({"published_from": day, "published_to": day}),
                                  F.registry(), F.NOW)["ids"],
            "started": E.search(notices, Filters({"start_from": day, "start_to": day}), F.registry(), F.NOW)["ids"],
            "start": D.start_in(today, today["lots"][0], day, day),
            "wide": E.search(notices, Filters({"start_from": "2026-12-01", "start_to": day}),
                             F.registry(), F.NOW)["ids"],
            "deadline": D.deadline_view(today, today["lots"][0]),
        }

    def test_group(self):
        first = self.scenario()
        self.assertEqual(first["published"], ["TODAY-1"])
        self.assertEqual(first["started"], [])
        self.assertIsNone(first["start"])
        self.assertEqual(first["wide"], ["S-1", "S-2"])
        self.assertEqual(first["deadline"]["precision"], "unknown")
        again = self.scenario()
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(len(again["published"]), 1)


if __name__ == "__main__":
    unittest.main()
