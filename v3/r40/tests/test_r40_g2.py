"""R40 group 2 (operations board): A, B and A-prime runs on synthetic channel checks, clocks and registers."""
import tempfile
import unittest

from v3.r40 import board as B
from v3.r40.core import PrivateRecord, Rejected, digest

DAY = "2026-12-14T"
START, END = DAY + "08:00:00Z", DAY + "11:00:00Z"
CHANNELS = [{"id": "bsbccl:invitation", "source": "bsbccl", "interval_minutes": 60},
            {"id": "bsbccl:correction", "source": "bsbccl", "interval_minutes": 60}]


def at(hm):
    return f"{DAY}{hm}:00Z"


def checks(drop=()):
    return [{"channel": ch["id"], "source": ch["source"], "at": at(f"{h:02d}:05"), "ok": True, "complete": True}
            for ch in CHANNELS for h in (8, 9, 10) if (ch["id"], h) not in drop]


class TestR40_06(unittest.TestCase):
    """R40.06 A missed correction window stays visible while the invitation channel keeps succeeding."""

    def test_a_original(self):
        got = B.window_board(CHANNELS, checks(), START, END)
        self.assertEqual(got["missed"], [])
        self.assertEqual(got["channels"], {c["id"]: {"expected": 3, "observed": 3, "missed": 0} for c in CHANNELS})

    def test_b_changed(self):
        got = B.window_board(CHANNELS, checks(drop={("bsbccl:correction", 9)}), START, END)
        self.assertEqual(got["missed"], [{"channel": "bsbccl:correction", "source": "bsbccl", "start": at("09:00"),
                                          "end": at("10:00"), "observed": 0, "status": "missed"}])
        self.assertEqual(got["channels"]["bsbccl:invitation"], {"expected": 3, "observed": 3, "missed": 0})  # sibling
        self.assertEqual(got["channels"]["bsbccl:correction"], {"expected": 3, "observed": 2, "missed": 1})
        failed = checks() + [{"channel": "bsbccl:correction", "source": "bsbccl", "at": at("09:06"), "ok": False}]
        self.assertEqual(B.window_board(CHANNELS, [c for c in failed if c["at"] != at("09:05")
                                                   or c["channel"] != "bsbccl:correction"], START, END)["channels"]
                         ["bsbccl:correction"]["missed"], 1)  # a failed check does not fill the window

    def test_a_replay(self):
        first = B.window_board(CHANNELS, checks(), START, END)
        self.test_b_changed()  # B in between: A' must not see it
        again = B.window_board(CHANNELS, checks(), START, END)
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(len(again["windows"]), 6)


class TestR40_07(unittest.TestCase):
    """R40.07 A date-only publication leaves discovery lag unknown and outside minute statistics."""

    def records(self, second=at("09:00")):
        return [{"id": "N1", "published": at("08:00"), "discovered": at("08:12")},
                {"id": "N2", "published": second, "discovered": at("09:30")}]

    def test_a_original(self):
        got = B.discovery_lag(self.records())
        self.assertEqual([r["lag_minutes"] for r in got["rows"]], [12.0, 30.0])
        self.assertEqual(got["minute_stats"], {"count": 2, "unknown": 0, "median_minutes": 21.0, "max_minutes": 30.0})

    def test_b_changed(self):
        first = B.discovery_lag(self.records())
        got = B.discovery_lag(self.records(second="2026-12-14"))
        self.assertEqual(got["rows"][1], {"id": "N2", "basis": "date_only", "lag_minutes": None})
        self.assertEqual(got["minute_stats"], {"count": 1, "unknown": 1, "median_minutes": 12.0, "max_minutes": 12.0})
        self.assertEqual(got["rows"][0], first["rows"][0])  # sibling notice unchanged
        with self.assertRaises(Rejected) as bad:
            B.discovery_lag(self.records(second="14/12/2026"))
        self.assertEqual(bad.exception.reason, "unparsed_publication_time")

    def test_a_replay(self):
        first = B.discovery_lag(self.records())
        self.test_b_changed()  # B in between: A' must not see it
        again = B.discovery_lag(self.records())
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(len(again["rows"]), 2)


class TestR40_08(unittest.TestCase):
    """R40.08 Search delay starts at first observation even when the issue time is unknown."""

    OBS = [{"revision": "r-01", "at": at("08:20")}, {"revision": "r-01", "at": at("08:10")},
           {"revision": "r-02", "at": at("08:15")}]
    ISSUED = {"r-01": at("08:00"), "r-02": None}

    def seen(self, r02="08:21"):
        return [{"revision": "r-01", "at": at("08:16")}, {"revision": "r-02", "at": at(r02)}]

    def test_a_original(self):
        got = B.search_latency(self.OBS, self.seen(), self.ISSUED)
        self.assertEqual([(r["revision"], r["first_observed"], r["search_delay_seconds"],
                           r["issue_to_observation_seconds"]) for r in got],
                         [("r-01", at("08:10"), 360, 600), ("r-02", at("08:15"), 360, None)])

    def test_b_changed(self):
        first = B.search_latency(self.OBS, self.seen(), self.ISSUED)
        got = B.search_latency(self.OBS, self.seen(r02="08:51"), self.ISSUED)
        self.assertEqual((got[1]["search_delay_seconds"], got[1]["issue_time"]), (2160, None))
        self.assertEqual(got[0], first[0])  # sibling revision unchanged
        with self.assertRaises(Rejected) as bad:
            B.search_latency(self.OBS, self.seen(r02="08:14"), self.ISSUED)
        self.assertEqual(bad.exception.reason, "searchable_before_observed")

    def test_a_replay(self):
        first = B.search_latency(self.OBS, self.seen(), self.ISSUED)
        self.test_b_changed()  # B in between: A' must not see it
        again = B.search_latency(list(reversed(self.OBS)), self.seen(), self.ISSUED)
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(len(again), 2)


class TestR40_09(unittest.TestCase):
    """R40.09 A recovered amendment stays in historical misses while its conflict stays open separately."""

    def register(self):
        reg = B.MissRegister()
        reg.miss("A-7", at("08:00"))
        reg.conflict("K-3", "A-7", at("08:00"))
        reg.miss("A-8", at("09:00"))
        return reg

    def test_a_original(self):
        got = self.register().report()
        self.assertEqual((got["missed"], got["recovered"], got["unrecovered"], got["open_conflicts"]),
                         (2, 0, ["A-7", "A-8"], ["K-3"]))

    def test_b_changed(self):
        reg = self.register()
        sibling = dict(reg.misses["A-8"])
        reg.recover("A-7", at("10:30"))
        got = reg.report()
        self.assertEqual(got["historical_misses"][0], {"amendment": "A-7", "missed_at": at("08:00"),
                                                       "recovered_at": at("10:30")})
        self.assertEqual((got["missed"], got["recovered"], got["unrecovered"]), (2, 1, ["A-8"]))
        self.assertEqual((got["open_conflicts"], got["outstanding_conflicts"]), (["K-3"], 1))
        self.assertEqual(reg.misses["A-8"], sibling)
        reg.recover("A-7", at("11:00"))  # a later repeat does not move the recovery time
        self.assertEqual(reg.misses["A-7"]["recovered_at"], at("10:30"))

    def test_a_replay(self):
        first = self.register()
        self.test_b_changed()  # B in between: A' must not see it
        again = self.register()
        again.miss("A-7", at("08:30"))  # re-recording the same miss adds nothing
        self.assertEqual(digest(again.report()), digest(first.report()))
        self.assertEqual(again.report()["missed"], 2)


class TestR40_10(unittest.TestCase):
    """R40.10 A partial listing does not close an outage; its duration stays provisional."""

    def checks(self, complete=True):
        return [{"source": "bsbccl", "at": at("08:00"), "ok": True, "complete": True},
                {"source": "bsbccl", "at": at("09:00"), "ok": False},
                {"source": "bsbccl", "at": at("10:00"), "ok": False},
                {"source": "bsbccl", "at": at("11:00"), "ok": True, "complete": complete},
                {"source": "brpnnl", "at": at("09:00"), "ok": False},
                {"source": "brpnnl", "at": at("10:00"), "ok": True, "complete": True}]

    def test_a_original(self):
        got = B.outages(self.checks(), at("12:00"))
        self.assertEqual([(o["source"], o["start"], o["end"], o["duration_seconds"], o["provisional"]) for o in got],
                         [("brpnnl", at("09:00"), at("10:00"), 3600, False),
                          ("bsbccl", at("09:00"), at("11:00"), 7200, False)])

    def test_b_changed(self):
        first = B.outages(self.checks(), at("12:00"))
        got = B.outages(self.checks(complete=False), at("12:00"))
        self.assertEqual(got[1], {"source": "bsbccl", "channel": None, "start": at("09:00"), "end": None,
                                  "partial_checks": 1,
                                  "provisional": True, "duration_seconds": 10800})
        self.assertEqual(got[0], first[0])  # sibling source unchanged

    def test_a_replay(self):
        first = B.outages(self.checks(), at("12:00"))
        self.test_b_changed()  # B in between: A' must not see it
        again = B.outages(list(reversed(self.checks())), at("12:00"))
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(len(again), 2)


class TestGroupR40_2(unittest.TestCase):
    """R40-2 A stale source stays visible on the board while every other source is healthy."""

    SOURCES = ("brpnnl", "bsbccl", "upsidc")

    def scenario(self, root):
        channels = [{"id": f"{s}:{kind}", "source": s, "interval_minutes": 60}
                    for s in self.SOURCES for kind in ("invitation", "correction")]
        rows = [{"channel": c["id"], "source": c["source"], "at": at(f"{h:02d}:05"), "ok": True, "complete": True}
                for c in channels for h in (8, 9, 10, 11)
                if not (c["id"] == "bsbccl:correction" and h >= 10)]
        rows.append({"channel": "bsbccl:correction", "source": "bsbccl", "at": at("10:05"), "ok": False})
        rows.append({"channel": "bsbccl:correction", "source": "bsbccl", "at": at("11:05"), "ok": True,
                     "complete": False})
        view = B.board(channels, rows, at("08:00"), at("12:00"), stale_after_minutes=90)
        lag = B.discovery_lag([{"id": "brpnnl-1", "published": at("08:00"), "discovered": at("08:07")},
                               {"id": "bsbccl-c3", "published": "2026-12-14", "discovered": at("09:05")}])
        latency = B.search_latency([{"revision": "bsbccl-c3", "at": at("09:05")}],
                                   [{"revision": "bsbccl-c3", "at": at("09:11")}], {"bsbccl-c3": None})
        reg = B.MissRegister()
        reg.miss("bsbccl-c4", at("10:05"))
        result = {"board": view, "lag": lag["minute_stats"], "latency": latency, "misses": reg.report()}
        rec = PrivateRecord(root)
        wrote = (rec.write("r40-2-diff", result),
                 rec.write("r40-2-review", {"check": "R40-2", "result": digest(result), "reviewer": "pending"}))
        return result, wrote

    def test_group(self):
        with tempfile.TemporaryDirectory() as root:
            result, wrote = self.scenario(root)
            board = result["board"]
            self.assertEqual((board["stale"], board["healthy"], board["all_healthy"]),
                             (["bsbccl"], ["brpnnl", "upsidc"], False))
            top = board["rows"][0]
            self.assertEqual((top["source"], top["missed_windows"], top["open_outage"], top["state"]),
                             ("bsbccl", 2, at("10:05"), "stale"))
            self.assertEqual([r["age_minutes"] for r in board["rows"]], [55, 55, 55])  # fresh invitations do not hide it
            self.assertEqual(result["lag"], {"count": 1, "unknown": 1, "median_minutes": 7.0, "max_minutes": 7.0})
            self.assertEqual(result["latency"][0]["search_delay_seconds"], 360)
            self.assertEqual(result["misses"]["unrecovered"], ["bsbccl-c4"])
            self.assertEqual(wrote, (True, True))
            again, rewrote = self.scenario(root)
            self.assertEqual(digest(again), digest(result))
            self.assertEqual(rewrote, (False, False))


if __name__ == "__main__":
    unittest.main()
