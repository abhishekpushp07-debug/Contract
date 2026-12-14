"""B04 group 2 (traffic limits): A, B and A-prime runs over synthetic host buckets, change lists and day plans."""
from datetime import timedelta

from v3.b04 import fixtures as F
from v3.b04 import traffic as T
from v3.b04.common import Rejected, digest, plus
from v3.b04.tests.base import B04Case

D06 = "078bf559af83e6e01609420dbc9b47dcfa073cd7a672ab38dd1288958be514ad"
D07 = "233e3d9ac4f2c7c7fc37f13ad75b7c3434a7fa1454e9644f25fc1d65d3e88e62"
D08 = "031d80157a99c0b49e7810b661a4ffe757c65420deda806fcf0cc4fd7fe1b738"
D09 = "e44997e0624c155162f7c6a3139aa872591745aa40b5dbd6df378d1b6530c4b7"
D10 = "564ecb978f02a942f361e784af12b376b1037ce0cf3aa9ca4308d87cbd129674"
DG2 = "7d4b4bde69c37d3cb977242862fe0eea80f7b812cb6e08c5e7e7398f03673bdd"
LISTING, FILES, ENERGY, GEM = f"{F.BR}:listing", f"{F.BR}:files", "SYN-BR-ENERGY:listing", f"{F.GEM}:listing"


def budget(path, capacity=4, refill_s=3600, start=F.T0):
    conn = T.open_budget(path)
    T.set_host(conn, F.HOST_BR, capacity, refill_s, start)
    T.set_host(conn, F.HOST_GEM, 10, 3600, start)
    for route, host in sorted(F.ROUTES.items()):
        T.alias(conn, route, host)
    return conn


def run_06(folder, capacity=5):
    conn = budget(folder / "budget.sqlite", capacity)
    runs = [T.fetch_register(conn, LISTING, "REG-ACTIVE", 5, plus(F.T0, minutes=1))]
    if runs[0]["outstanding"]:
        runs.append(T.fetch_register(conn, LISTING, "REG-ACTIVE", 5, plus(F.T0, minutes=30)))
        runs.append(T.fetch_register(conn, LISTING, "REG-ACTIVE", 5, plus(F.T0, minutes=60)))
    out = {"runs": runs, "spends": T.spends(conn, F.HOST_BR), "br": T.tokens(conn, F.HOST_BR),
           "gem": T.tokens(conn, F.HOST_GEM)}
    conn.close()
    return out


def run_07(folder, simultaneous=False):
    path = folder / "budget.sqlite"
    a = budget(path)
    log = [T.spend(a, LISTING, F.T0, f"listing:p{n}") for n in (1, 2, 3)]
    seen = None
    if simultaneous:
        b = T.open_budget(path)
        seen = [T.tokens(a, F.HOST_BR)["tokens"], T.tokens(b, F.HOST_BR)["tokens"]]
        log += [T.spend(a, LISTING, plus(F.T0, seconds=1), "listing:p4"),
                T.spend(b, FILES, plus(F.T0, seconds=1), "files:doc-1")]
        b.close()
    else:
        log.append(T.spend(a, FILES, plus(F.T0, seconds=1), "files:doc-1:retry"))
    energy = [T.spend(a, ENERGY, plus(F.T0, seconds=2), f"energy:p{n}") for n in (1, 2, 3, 4)]
    out = {"log": log, "seen": seen, "energy": energy, "br": T.tokens(a, F.HOST_BR), "gem": T.tokens(a, F.HOST_GEM),
           "spent": len(T.spends(a, F.HOST_BR))}
    a.close()
    return out


def run_08(folder=None, repeat=False):
    plan = T.change_list_plan(F.change_pages(repeat), True, "W-BR-changes-1130", set(), F.ACTIVE)
    again = T.change_list_plan(F.change_pages(repeat), True, "W-BR-changes-1130", set(plan["read_windows"]), F.ACTIVE)
    return {"plan": plan, "again": again}


def run_09(folder=None, paged=False):
    return T.final_day_plan(F.CLOSE, paged_from=F.CLOSE - timedelta(hours=1) if paged else None, host=F.HOST_BR)


def run_10(folder=None, archive=10):
    return T.admit(F.hour_requests(archive), 40, {"discovery": 4, "urgent": 12})


class TestB04_06(B04Case):
    """B04.06 At the host ceiling the next register page waits with its cursor and refill time persisted."""

    def test_a_original(self):
        out = run_06(self.folder())
        self.assertEqual(out["runs"], [{"register": "REG-ACTIVE", "served": [1, 2, 3, 4, 5], "outstanding": None}])
        self.assertEqual(out["br"], {"tokens": 0, "refill_at": "2026-06-14T07:00:00Z"})
        self.assertEqual(len(out["spends"]), 5)
        self.assertEqual(digest(out), D06)

    def test_b_changed(self):
        original = run_06(self.folder())
        out = run_06(self.folder(), capacity=4)
        self.assertEqual(out["runs"][0], {"register": "REG-ACTIVE", "served": [1, 2, 3, 4],
                                          "outstanding": {"cursor": 5, "wait_until": "2026-06-14T07:00:00Z"}})
        self.assertEqual(out["runs"][1], {"register": "REG-ACTIVE", "served": [],
                                          "outstanding": {"cursor": 5, "wait_until": "2026-06-14T07:00:00Z"}})
        self.assertEqual(out["runs"][2], {"register": "REG-ACTIVE", "served": [5], "outstanding": None})
        self.assertEqual([s["purpose"] for s in out["spends"]], [f"REG-ACTIVE:p{n}" for n in (1, 2, 3, 4, 5)])
        self.assertEqual(out["spends"][:4], original["spends"][:4])
        self.assertEqual(out["spends"][4]["at"], "2026-06-14T07:00:00Z")
        self.assertEqual(out["gem"], original["gem"])

    def test_a_replay(self):
        again = self.assert_replay("b04-06", run_06, D06)
        self.assertEqual(len(again["spends"]), 5)


class TestB04_07(B04Case):
    """B04.07 Channels and portals that share a host debit one budget, so together they cannot exceed it."""

    def test_a_original(self):
        out = run_07(self.folder())
        self.assertTrue(all(r["served"] and r["host"] == F.HOST_BR for r in out["log"]))
        self.assertEqual([r["served"] for r in out["energy"]], [False] * 4)
        self.assertEqual({r["wait_until"] for r in out["energy"]}, {"2026-06-14T07:00:00Z"})
        self.assertEqual((out["spent"], out["br"]["tokens"]), (4, 0))
        self.assertEqual(out["gem"]["tokens"], 10)
        self.assertEqual(digest(out), D07)

    def test_b_changed(self):
        original = run_07(self.folder())
        out = run_07(self.folder(), simultaneous=True)
        self.assertEqual(out["seen"], [1, 1])
        self.assertEqual([(r["route"], r["served"]) for r in out["log"][3:]], [(LISTING, True), (FILES, False)])
        self.assertEqual((out["spent"], out["br"]["tokens"]), (4, 0))
        self.assertEqual(out["log"][:3], original["log"][:3])
        self.assertEqual(out["energy"], original["energy"])
        self.assertEqual(out["gem"], original["gem"])

    def test_a_replay(self):
        again = self.assert_replay("b04-07", run_07, D07)
        self.assertEqual(again["spent"], 4)


class TestB04_08(B04Case):
    """B04.08 One permitted change list per window queues each distinct changed notice once."""

    def test_a_original(self):
        out = run_08()
        plan = out["plan"]
        self.assertEqual(plan["enqueued"], ["SYN-BR-2026-0103", "SYN-BR-2026-0105", "SYN-BR-2026-0107"])
        self.assertEqual((plan["list_requests"], plan["detail_requests"], len(plan["not_downloaded"])), (2, 3, 5))
        self.assertEqual(out["again"]["read"], False)
        self.assertEqual(out["again"]["enqueued"], [])
        with self.assertRaises(Rejected) as caught:
            T.change_list_plan(F.change_pages(), False, "W-BR-changes-1130", set(), F.ACTIVE)
        self.assertEqual(caught.exception.reason, "change-list-not-permitted")
        self.assertEqual(digest(out), D08)

    def test_b_changed(self):
        original = run_08()
        out = run_08(repeat=True)
        self.assertEqual(out["plan"]["enqueued"], original["plan"]["enqueued"])
        self.assertEqual(out["plan"]["repeats"], [{"notice": "SYN-BR-2026-0105", "page": 2}])
        self.assertEqual(out["plan"]["detail_requests"], 3)
        self.assertEqual(out["plan"]["not_downloaded"], original["plan"]["not_downloaded"])
        self.assertIn("SYN-BR-2026-0101", out["plan"]["not_downloaded"])

    def test_a_replay(self):
        again = self.assert_replay("b04-08", run_08, D08)
        self.assertEqual(len(again["plan"]["enqueued"]), 3)


class TestB04_09(B04Case):
    """B04.09 Final-day cadence of 15 then 5 minutes is 112 checks, with paging charged on top."""

    def test_a_original(self):
        out = run_09()
        self.assertEqual((out["checks"], out["normal_checks"], out["final_checks"]), (112, 88, 24))
        self.assertEqual((out["first"], out["last"]), ("2026-06-14T09:30:00Z", "2026-06-15T09:25:00Z"))
        self.assertEqual((out["extra_pages"], out["retries"], out["total"]), (0, 0, 112))
        self.assertEqual(digest(out), D09)

    def test_b_changed(self):
        original = run_09()
        out = run_09(paged=True)
        self.assertEqual((out["checks"], out["extra_pages"], out["total"], out["host"]), (112, 12, 124, F.HOST_BR))
        for key in ("first", "last", "normal_checks", "final_checks", "base_requests"):
            self.assertEqual(out[key], original[key])

    def test_a_replay(self):
        again = self.assert_replay("b04-09", run_09, D09)
        self.assertEqual(again["total"], 112)


class TestB04_10(B04Case):
    """B04.10 A resumed archive backlog only takes capacity left after discovery and urgent reserves."""

    def test_a_original(self):
        out = run_10()
        self.assertEqual(out["summary"], {"archive": {"granted": 10, "deferred": 0},
                                          "discovery": {"granted": 4, "deferred": 0},
                                          "urgent": {"granted": 12, "deferred": 0}})
        self.assertEqual(out["left"], 14)
        self.assertEqual(digest(out), D10)

    def test_b_changed(self):
        original = run_10()
        out = run_10(archive=500)
        self.assertEqual(out["summary"]["archive"], {"granted": 24, "deferred": 476})
        self.assertEqual(out["summary"]["discovery"], original["summary"]["discovery"])
        self.assertEqual(out["summary"]["urgent"], original["summary"]["urgent"])
        self.assertEqual(out["decisions"][24], ("ARC-0025", "deferred", "reserved-for-priority"))
        self.assertEqual(out["decisions"][-1], ("URG-55", "granted", "reserve"))
        self.assertEqual((out["left"], out["reserve_left"]), (0, {"discovery": 0, "urgent": 0}))

    def test_a_replay(self):
        again = self.assert_replay("b04-10", run_10, D10)
        self.assertEqual(again["left"], 14)


def run_group2(folder):
    paged = F.CLOSE - timedelta(hours=1)
    feed = {"id": "SYN-FEED-BR-CHANGES", "requests": 24}
    out = {"roomy": T.choose_cadence(130, F.CLOSE, paged, host=F.HOST_BR),
           "tight": T.choose_cadence(120, F.CLOSE, paged, host=F.HOST_BR),
           "feed": T.choose_cadence(120, F.CLOSE, paged, sanctioned_feed=feed, host=F.HOST_BR)}
    executed = {}
    for name, plan in (("full", out["roomy"]["plan"]), ("slower", out["tight"]["plan"])):
        conn = budget(folder / f"{name}.sqlite", capacity=120, refill_s=86400, start=F.CLOSE - timedelta(hours=24))
        moment, served = F.CLOSE - timedelta(hours=24), 0
        for n in range(plan["total"]):
            route = LISTING if n % 2 == 0 else FILES       # both channels draw on the one host allowance
            served += T.spend(conn, route, plus(moment, seconds=n), f"{name}:{n}")["served"]
        executed[name] = {"requests": plan["total"], "served": served, "unserved": plan["total"] - served}
        conn.close()
    out["executed"] = executed
    out["changes"] = T.change_list_plan(F.change_pages(), True, "W-BR-feed-1130", set(), F.ACTIVE)["detail_requests"]
    out["final_hour"] = T.admit(F.hour_requests(500, discovery=1, urgent=6), 20, {"discovery": 1, "urgent": 6})["summary"]
    return out


class TestGroupB04_2(B04Case):
    """B04-2 Demand above the final-day allowance switches to a sanctioned feed or a slower disclosed tier."""

    def test_group_scenario(self):
        out = run_group2(self.folder())
        self.assertEqual((out["roomy"]["mode"], out["roomy"]["plan"]["total"]), ("full-cadence", 124))
        self.assertEqual((out["tight"]["mode"], out["tight"]["tier"], out["tight"]["full_demand"]),
                         ("slower-tier", "slower-30-10", 124))
        self.assertEqual((out["tight"]["plan"]["checks"], out["tight"]["plan"]["extra_pages"],
                          out["tight"]["plan"]["total"]), (56, 6, 62))
        self.assertEqual(out["tight"]["exposure_minutes"], {"before_final_two_hours": 30, "final_two_hours": 10})
        self.assertTrue(out["tight"]["disclosure"].startswith("checks every 30 min"))
        self.assertEqual((out["feed"]["mode"], out["feed"]["feed"]), ("sanctioned-feed", "SYN-FEED-BR-CHANGES"))
        self.assertEqual(out["executed"]["full"]["unserved"], 4)      # why full cadence is refused at 120
        self.assertEqual(out["executed"]["slower"], {"requests": 62, "served": 62, "unserved": 0})
        self.assertEqual(out["changes"], 3)
        self.assertEqual(out["final_hour"]["discovery"], {"granted": 1, "deferred": 0})
        self.assertEqual(out["final_hour"]["urgent"], {"granted": 6, "deferred": 0})
        self.assert_replay("b04-g2", run_group2, DG2)
