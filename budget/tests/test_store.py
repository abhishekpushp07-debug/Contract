from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from budget import Budget


def plan(**options):
    return dict(hosts={"docs.example": dict(dict(per_minute=12, concurrent=20), **options)},
                sources={name: dict(per_minute=10, tenants={
                    tenant: dict(buyer="parks", hosts=["docs.example"], per_minute=8, evidence="rules-4")
                    for tenant in ("north", "south")}) for name in ("exchange", "directory")})


def job(key, **kwargs):
    return dict(dict(id=str(key), buyer="parks", source_id="exchange", tenant="north",
                     url="https://DOCS.example/public/x", kind="listing"), **kwargs)


class StoreTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "allowance.sqlite"
        self.now = datetime(2026, 1, 1, tzinfo=UTC)

    def open(self, config=None):
        return Budget(self.path, plan=config, clock=lambda: self.now)

    def test_limits_are_nested(self):
        db = self.open(plan())
        for i in range(8):
            self.assertEqual(db.admit("a", job(i))["state"], "active")
        self.assertEqual(self.open().admit("b", job(9))["reason"], "tenant_minute")
        for i in range(10, 12):
            db.admit("b", job(i, tenant="south"))
        self.assertEqual(db.admit("a", job(12, tenant="south"))["reason"], "source_minute")
        for i in range(13, 15):
            db.admit("b", job(i, source_id="directory"))
        self.now += timedelta(seconds=59, microseconds=999999)
        self.assertEqual(db.admit("a", job(9))["reason"], "host_minute")
        self.now += timedelta(microseconds=1)
        self.assertEqual(self.open().admit("a", job(9))["state"], "active")

    def test_concurrency_survives_restart_and_minute_boundary(self):
        self.open(plan(concurrent=1)).admit("worker1", job(1))
        self.now += timedelta(hours=2)
        self.assertEqual(self.open().admit("worker2", job(2, source_id="directory"))["reason"], "concurrent")

    def test_unknown_scope_bad_url_spent_id_and_plan_change_fail(self):
        db = self.open(plan())
        for change in (dict(url="https://docs.example/%78"), dict(url="https://docs.example/a?x=s"),
                       dict(url="https://a.example"), dict(tenant="other"), dict(buyer="other")):
            with self.assertRaises(ValueError):
                db.admit("w", job(1, **change))
        db.admit("w", job(1))
        with self.assertRaises(ValueError):
            db.admit("b", job(1))
        with self.assertRaises(ValueError):
            self.open(plan(concurrent=2))
        self.now -= timedelta(seconds=1)
        with self.assertRaises(ValueError):
            db.admit("b", job(2))

    def test_reservation_and_class_ceilings(self):
        db = self.open(plan(per_minute=5, classes={"listing": 1, "file": 2, "amendment": 2},
                            amendment_reserve=2))
        for i in range(2):
            db.admit("f", job(i, kind="file"))
        self.assertEqual(db.admit("f", job(3, kind="file"))["reason"], "class_minute")
        self.assertEqual(db.admit("l", job(4))["remaining"], 2)
        for i in range(5, 7):
            db.admit("a", job(i, kind="amendment"))
        self.assertEqual(db.admit("a", job(7, kind="amendment"))["reason"], "host_minute")

    def test_burst_resets_and_reserve_survives_cross_worker(self):
        db = self.open(plan(per_minute=4, burst=2, amendment_reserve=1))
        db.admit("a", job(1))
        db.admit("b", job(2))
        self.assertEqual(db.admit("c", job(3))["reason"], "burst")
        self.now += timedelta(seconds=1)
        self.assertEqual(self.open().admit("b", job(3))["remaining"], 1)
        self.assertEqual(db.admit("b", job(4))["reason"], "amendment_reserve")
        self.assertEqual(db.admit("a", job(5, kind="amendment"))["remaining"], 0)

    def test_maintenance_wraps_midnight_and_bytes_are_reserved(self):
        db = self.open(plan(bytes_per_day=400, maintenance=dict(utc_minute=1439,
                                                               duration_minutes=2, evidence="hours-2")))
        self.assertEqual(db.admit("d", job(1, max_bytes=399))["reason"], "maintenance")
        self.now += timedelta(minutes=1)
        self.assertEqual(db.admit("d", job(1, max_bytes=399))["state"], "active")
        self.assertEqual(db.admit("d", job(2, max_bytes=2))["reason"], "bytes_day")
        with self.assertRaises(ValueError):
            db.admit("d", job(3))

    def test_parallel_last_request_and_one_use(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier

        self.open(plan(per_minute=1))
        gate = Barrier(10)
        def compete(i):
            db = self.open()
            gate.wait(timeout=10)
            return db.admit("w" + str(i), job(i))

        with ThreadPoolExecutor(max_workers=10) as pool:
            results = list(pool.map(compete, range(10)))
        winner, = [row for row in results if row["state"] == "active"]
        self.assertEqual([row["remaining"] for row in results], [0] * 10)
        with self.assertRaises(ValueError):
            self.open().finish("other", winner["token"], 1)
        self.open().finish(winner["worker"], winner["token"], 1)
        with self.assertRaises(ValueError):
            self.open().finish(winner["worker"], winner["token"], 1)
        self.assertEqual(self.open().admit("new", job(20))["reason"], "host_minute")

    def test_hold_expiry_and_immediate_completion(self):
        db = self.open(plan(concurrent=1))
        hold = db.reserve("a", job(1), 3)
        self.assertEqual(db.admit("b", job(2))["state"], "pending")
        self.now += timedelta(seconds=3)
        with self.assertRaises(ValueError):
            db.start("a", hold["token"])
        active = self.open().admit("b", job(2))
        self.assertEqual(active["remaining"], 11)
        db.finish("b", active["token"], 20)
        next_hold = db.reserve("a", job(1), 2)
        active = db.start("a", next_hold["token"])
        self.assertNotEqual(next_hold["token"], active["token"])
        self.assertEqual(active["remaining"], 10)
        with self.assertRaises(ValueError):
            db.start("a", next_hold["token"])

    def test_held_work_rechecks_maintenance(self):
        self.now -= timedelta(seconds=1)
        db = self.open(plan(maintenance=dict(utc_minute=0, duration_minutes=1, evidence="rules")))
        hold = db.reserve("a", job(1), 10)
        self.now += timedelta(seconds=1)
        self.assertEqual(db.start("a", hold["token"])["reason"], "maintenance")

    def test_redirect_retry_and_browser_cost_one_each(self):
        cfg = plan()
        cfg["hosts"]["links.example"] = dict(per_minute=2, concurrent=2)
        cfg["sources"]["exchange"]["tenants"]["north"]["hosts"].append("links.example")
        db = self.open(cfg)
        for i in range(4):
            nav = db.admit("browser", job(i, via="browser", navigation="nav1"))
            self.assertEqual(nav["remaining"], 11 - i)
        db.finish("browser", nav["token"], 42, outcome="redirect")
        addr = "https://links.example/new"
        hop = db.admit("reader", job(4, via="redirect", previous="3", url=addr))
        self.assertEqual(hop["remaining"], 1)
        db.finish("reader", hop["token"], 0, outcome="transient")
        with self.assertRaises(ValueError):
            db.admit("reader", job(5, via="retry", previous="4"))
        self.assertEqual(db.admit("reader", job(5, via="retry", previous="4", url=addr))["remaining"], 0)

    def test_stream_reconciliation_and_overrun(self):
        db = self.open(plan(bytes_per_day=400))
        first = db.admit("files", job(1, max_bytes=400))
        self.assertFalse(db.finish("files", first["token"], 300)["exceeded"])
        second = db.admit("files", job(2, max_bytes=100))
        self.assertTrue(db.finish("files", second["token"], 101)["exceeded"])
        self.assertEqual(db.admit("files", job(3, max_bytes=1))["reason"], "bytes_day")

    def test_all_path_prefixes_and_repeated_retry_after(self):
        db = self.open(plan(paths={"/public": 2, "/public/x": 1}))
        one = db.admit("a", job(1))
        self.assertEqual(db.admit("b", job(2, url="https://docs.example/Public/x/1"))["reason"], "path_minute")
        two = db.admit("b", job(3, url="https://docs.example/public/xy"))
        self.assertEqual(db.admit("b", job(4, url="https://docs.example/public/t"))["reason"], "path_minute")
        db.finish("a", one["token"], 24, retry_after=60)
        self.now += timedelta(seconds=59)
        db.finish("b", two["token"], 30, retry_after=3)
        self.now += timedelta(seconds=1)
        self.assertEqual(self.open().admit("b", job(5))["reason"], "retry_after")
        self.now += timedelta(seconds=2)
        self.assertEqual(db.admit("b", job(5))["state"], "active")

    def test_daily_block_urgency_age_and_suppression(self):
        db = self.open(plan(per_day=1))
        db.admit("a", job(0))
        due = int((self.now - timedelta(hours=36)).timestamp()) * 1_000_000
        old = job(1, kind="archive", urgent=True, due_us=due)
        for w in ("b", "a"):
            self.assertEqual(self.open().admit(w, old)["reason"], "host_day")
        summary = db.summary()
        self.assertEqual(summary["pending"], {"archive": dict(count=1, oldest_us=129600000000)})
        self.assertEqual(summary["suppressed"], 2)
        self.now += timedelta(days=1)
        self.assertEqual(db.admit("b", old)["state"], "active")
        self.assertEqual(db.summary()["pending"], {})
        self.assertEqual(len(db.ledger(after=2)), 3)
        self.assertFalse(any("token" in item for item in db.ledger()))

    def test_override_expires_to_previous_limit(self):
        db = self.open(plan())
        host = "docs.example"
        for invalid in (13, 0, True):
            with self.assertRaises(ValueError):
                db.override(host, invalid, 5, "lead", "ops")
        db.override(host, 1, 5, "lead", "ops")
        with self.assertRaises(ValueError):
            db.override(host, 2, 5, "lead", "ops")
        db.admit("a", job(1))
        self.assertEqual(self.open().admit("b", job(2))["reason"], "host_minute")
        self.now += timedelta(seconds=5)
        self.assertEqual(self.open().admit("b", job(2))["remaining"], 10)
        changes = db.history(host)
        self.assertEqual([c["per_minute"] for c in changes], [12, 1, 12])
        self.assertEqual([c["previous"] for c in changes], [None, 1, 2])
        self.assertEqual(changes[-1]["reason"], "expired")

    def test_rollback_keeps_pending_active_and_spent(self):
        db = self.open(plan())
        host = "docs.example"
        active = db.admit("a", job(1))
        change = db.override(host, 1, 60, "shift", "load")
        self.assertEqual(db.admit("b", job(2))["reason"], "host_minute")
        version = change["change"]["version"]
        self.open().rollback(host, version, "lead", "normal")
        self.assertEqual(db.summary()["pending"]["listing"]["count"], 1)
        self.assertEqual(db.admit("b", job(2))["remaining"], 10)
        db.finish("a", active["token"], 0)
        db.override(host, 3, 30, "shift", "load")
        with self.assertRaises(ValueError):
            db.rollback(host, version, "lead", "stale")
