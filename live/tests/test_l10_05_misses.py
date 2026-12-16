"""L10.05 A backfilled detail that was asked for and not stored is a miss (misses.json): the row is left alone for
MISS_HOLD (24 h) so a failing row cannot take a backfill slot in every run. Synthetic fixtures only; every test is
offline (the tripwire in the support modules proves it)."""
import json
import shutil
import tempfile
from pathlib import Path

import _l02_support as l2
import _l03_support as s
import _l04_support as f
from live import gepnic_run as run
from live import gepnic_store as st

CLOSE = "2027-02-01T05:30:00Z"
HOUR, DAY = 3600, 86400
T1, T2, T3 = (l2.tender_id(k) for k in (1, 2, 3))


class Misses(s.Offline):
    def entry(self, k, closing=CLOSE, detail=False, absent=None):
        page = f.fields(100000 + k, work_item_id=l2.work_id(k), published=f"2027-01-1{3 - k}T05:30:00Z", closing=closing,
                        org_chain=[s.ORG, "North Circle", "Works Division"])
        read = {"worksite_read": True, "detail_version": 4} if detail == "read" else {}  # L10.12 "read": a detail stored by the current reader (3 since L10.31, 4 since L10.35)
        return f.entry(page, f.detail(100000 + k, work_item_id=l2.work_id(k), closing=closing, **read) if detail else None,
                       seen="2027-01-14T08:00:00Z", absent=absent)

    def setup_store(self, rows=None, directory=None):
        d = directory or self.dir
        r = s.make_run(d, s.Fabric({s.ORIGIN: s.portal(feed=[1])}, s.Clock()), s.Clock(), details=0)
        r.store = {"demo": {l2.tender_id(k): self.entry(k, **kw) for k, kw in (rows or {1: {}, 2: {}, 3: {}}).items()}}
        r.save()

    def go(self, *, at=0, bad=(1,), backfill=2, budget=None, directory=None):
        """One portal run `at` seconds after the fake clock's start; detail answers for the numbers in `bad` are
        not JSON. Returns the run and the numbers asked for. The default budget is the four opening requests and
        `backfill` details; pass a smaller one when fewer details are due, so no organisation listing rewrites the rows."""
        clock, asked = s.Clock(s.NOW + at), []
        base = s.Fabric({s.ORIGIN: s.portal(feed=[1])}, clock)

        def fabric(method, url, headers, body, timeout=None):
            if url.endswith("tender-details"):
                n = int(json.loads(body)["workItemId"][-10:])
                asked.append(n)
                if n in bad:
                    return 200, b"not json"
            return base(method, url, headers, body, timeout)
        r = run.Run(directory or self.dir, run.Executor(fabric, clock, clock.sleep, clock),
                    budget=4 + backfill if budget is None else budget, wall=3600.0, details=0, backfill=backfill)
        r.stopped = None
        try:
            run.run_portal(r, "demo", s.ORIGIN, "/")
        except run.Stop as stop:
            r.stopped = stop.args[0]
        finally:
            r.save()
        return r, asked

    def misses(self, directory=None):
        return st.load((directory or self.dir) / "misses.json", "misses")

    def put_misses(self, data):
        st.save(self.dir / "misses.json", "misses", data)

    def stamp(self, at, past=0):
        return st.utc(s.NOW + at + past)


class Hold(Misses):
    def test_fixed_input_exact_requests_and_exact_misses(self):
        self.setup_store()
        r, asked = self.go()
        self.assertEqual(asked, [1, 2])  # newest published first: row 1 fails, row 2 stores
        self.assertEqual(r.report["demo"]["backfilled"], 1)
        first = self.misses()
        self.assertEqual(list(first), ["demo"])
        self.assertEqual(list(first["demo"]), [T1])
        stamp = first["demo"][T1]
        self.assertEqual(stamp[:11], "2027-01-15T")
        self.assertTrue(st.utc(s.NOW) <= stamp <= st.utc(s.NOW + 600), stamp)
        self.assertEqual((self.dir / "misses.json").read_bytes(), st._seal("misses", {"demo": {T1: stamp}}))
        r, asked = self.go(at=HOUR, budget=5)  # row 1 is held, row 2 has its detail
        self.assertEqual(asked, [3])
        self.assertEqual(self.misses(), {"demo": {T1: stamp}})
        r, asked = self.go(at=DAY + 600, budget=5)  # held for 24 h only
        self.assertEqual(asked, [1])
        again = self.misses()["demo"]
        self.assertEqual(list(again), [T1])
        self.assertGreater(again[T1], stamp)

    def test_the_hold_edge_is_exclusive_at_exactly_24_hours(self):
        class Stub:
            store = {"demo": {T1: self.entry(1)}}
            now = lambda self: "2027-01-16T08:00:00Z"  # noqa: E731
        Stub.misses = {"demo": {T1: "2027-01-15T08:00:01Z"}}  # 86399 s old: still held
        self.assertEqual(run._backfill(Stub(), "demo"), [])
        self.assertEqual(Stub.misses, {"demo": {T1: "2027-01-15T08:00:01Z"}})
        Stub.misses = {"demo": {T1: "2027-01-15T08:00:00Z"}}  # exactly 86400 s: free, and dropped
        self.assertEqual(run._backfill(Stub(), "demo"), [(T1, l2.work_id(1))])
        self.assertEqual(Stub.misses, {})

    def test_a_future_stamp_is_clamped_to_now_and_holds_for_24_h_at_most(self):
        self.setup_store()
        self.put_misses({"demo": {T1: "2030-01-01T00:00:00Z"}})
        r, asked = self.go(bad=())
        self.assertEqual(asked, [2, 3])
        clamped = self.misses()["demo"][T1]
        self.assertTrue(clamped <= st.utc(s.NOW + 600), clamped)
        r, asked = self.go(at=DAY + 600, bad=(), budget=5)
        self.assertEqual(asked, [1])
        self.assertEqual(self.misses(), {})

    def test_a_success_leaves_no_miss_and_an_emptied_record_is_still_written(self):
        self.setup_store()
        self.put_misses({"demo": {T1: self.stamp(0, -DAY - 1)}})
        r, asked = self.go(bad=(), backfill=3)
        self.assertEqual(asked, [1, 2, 3])
        self.assertEqual((self.dir / "misses.json").read_bytes(), st._seal("misses", {}))

    def test_pruning_drops_rows_that_got_a_detail_closed_unlisted_or_gone(self):
        self.setup_store({1: dict(detail="read"), 2: dict(closing="2027-01-15T07:00:00Z"), 3: dict(absent="2027-01-14T08:00:00Z"),
                          4: {}})
        self.put_misses({"demo": {T1: self.stamp(0), T2: self.stamp(0), T3: self.stamp(0), l2.tender_id(4): self.stamp(0),
                                  l2.tender_id(5): self.stamp(0)}})
        r, asked = self.go(budget=4)
        self.assertEqual(self.misses(), {"demo": {l2.tender_id(4): self.stamp(0)}})
        self.assertEqual(asked, [])

    def test_an_old_miss_is_pruned_and_the_portal_key_goes_with_the_last_one(self):
        self.setup_store()
        self.put_misses({"demo": {T1: self.stamp(0, -DAY)}, "elsewhere": {T1: self.stamp(0)}})
        r, asked = self.go(budget=4)
        self.assertEqual(self.misses(), {"elsewhere": {T1: self.stamp(0)}})  # other portals are not touched
        self.put_misses({"demo": {T1: self.stamp(0, -DAY)}})
        self.go(budget=4)
        self.assertEqual(self.misses(), {})

    def test_a_dir_that_never_missed_writes_no_misses_file(self):
        self.setup_store()
        r, asked = self.go(bad=())
        self.assertEqual(asked, [1, 2])
        self.assertFalse((self.dir / "misses.json").exists())
        self.assertEqual(r.misses, {})

    def test_backfill_zero_never_prunes_or_writes(self):
        self.setup_store()
        r, asked = self.go(backfill=0, bad=())
        self.assertEqual((asked, (self.dir / "misses.json").exists()), ([], False))

    def test_a_stop_before_the_request_records_nothing(self):
        self.setup_store()
        r, asked = self.go(budget=4)  # robots, home, portal, feed: the budget ends before the first detail
        self.assertEqual((r.stopped, asked, r.misses), ("budget", [], {}))
        self.assertFalse((self.dir / "misses.json").exists())
        r, asked = self.go(budget=5)  # row 1 is asked and fails; row 2 stops before sending
        self.assertEqual((r.stopped, asked), ("budget", [1]))
        self.assertEqual(list(self.misses()["demo"]), [T1])
        self.assertEqual(r.ex.count, 5)

    def test_a_row_the_robots_rules_forbid_is_not_a_miss_because_no_request_went_out(self):
        self.setup_store()
        clock, asked = s.Clock(), []
        robots = (200, b"User-agent: *\nDisallow: /nggepnic_home_service/home/tender-details\n")
        base = s.Fabric({s.ORIGIN: s.portal(feed=[1], robots=robots)}, clock)

        def fabric(method, url, headers, body, timeout=None):
            if url.endswith("tender-details"):
                asked.append(url)
            return base(method, url, headers, body, timeout)
        r = run.Run(self.dir, run.Executor(fabric, clock, clock.sleep, clock), budget=6, wall=3600.0, details=0, backfill=2)
        try:
            run.run_portal(r, "demo", s.ORIGIN, "/")
        except run.Stop:  # the budget may end in the organisation listings that follow
            pass
        r.save()
        self.assertEqual((asked, r.report["demo"]["reasons"].count("detail-unread"), r.misses), ([], 2, {}))
        self.assertFalse((self.dir / "misses.json").exists())

    def test_replay_from_identical_state_gives_identical_files(self):
        self.setup_store()
        self.go(at=0)
        other = Path(self.enterContext(tempfile.TemporaryDirectory())) / "copy"
        shutil.copytree(self.dir, other)
        self.go(at=HOUR, budget=5)
        self.go(at=HOUR, directory=other, budget=5)
        names = sorted(p.name for p in self.dir.iterdir())
        self.assertEqual(names, sorted(p.name for p in other.iterdir()))
        self.assertIn("misses.json", names)
        for name in names:
            self.assertEqual((self.dir / name).read_bytes(), (other / name).read_bytes(), name)
        before = self.snapshot()
        self.go(at=HOUR, budget=5)  # the same input again adds no entry
        self.assertEqual(list(self.misses()["demo"]), [T1])
        self.assertEqual(self.misses(), json.loads((other / "misses.json").read_text())["data"])
        self.assertEqual(before["misses.json"], self.snapshot()["misses.json"])


class Refused(Misses):
    BAD = [{"demo": {T1: "2026-02-31T00:00:00Z"}}, {"demo": {T1: "2026-02-01 00:00:00"}}, {"demo": {T1: 5}},
           {"demo": {"not a tender id": "2026-02-01T00:00:00Z"}}, {"BAD CODE": {T1: "2026-02-01T00:00:00Z"}},
           {"demo": ["x"]}, {"demo": {T1: "0000-00-00T00:00:00Z"}}]

    def test_a_bad_stamp_tender_id_or_portal_code_is_corrupt_and_nothing_changes(self):
        self.setup_store()
        for bad in self.BAD:
            with self.subTest(bad):
                (self.dir / "misses.json").write_bytes(st._seal("misses", bad))
                before = self.snapshot()
                with self.assertRaises(st.Corrupt):
                    s.make_run(self.dir, s.Fabric({s.ORIGIN: s.portal(feed=[1])}, s.Clock()), s.Clock())
                self.assertEqual(self.snapshot(), before)

    def test_a_good_record_loads_into_the_run(self):
        self.setup_store()
        self.put_misses({"demo": {T1: "2027-01-15T08:00:00Z"}})
        r = s.make_run(self.dir, s.Fabric({s.ORIGIN: s.portal(feed=[1])}, s.Clock()), s.Clock())
        self.assertEqual(r.misses, {"demo": {T1: "2027-01-15T08:00:00Z"}})

    def test_misses_alone_without_hosts_do_not_start_fresh(self):
        self.put_misses({"demo": {T1: "2027-01-15T08:00:00Z"}})
        with self.assertRaises(run.OldFormat):
            s.make_run(self.dir, s.Fabric({s.ORIGIN: s.portal(feed=[1])}, s.Clock()), s.Clock())
        self.assertEqual(sorted(self.snapshot()), ["misses.json"])


if __name__ == "__main__":
    import unittest
    unittest.main()
