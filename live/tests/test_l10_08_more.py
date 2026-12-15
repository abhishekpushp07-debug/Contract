"""L10.08 --backfill-more N: after the organisations' lists, up to N more stored open tenders without a detail are read
from a fresh backfill list, while budget and wall last. Synthetic fixtures only; every test is offline (the tripwire in
the support modules proves it)."""
import contextlib
import io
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
HOUR = 3600
START = s.NOW - 31 * 86400  # 2026-12-15: before the synthetic organisation rows close (22-Dec-2026), so the lists keep rows open
T = {k: l2.tender_id(k) for k in range(1, 8)}
ROWS = range(1, 7)


class More(s.Offline):
    def entry(self, k, closing=CLOSE):
        page = f.fields(100000 + k, work_item_id=l2.work_id(k), published=f"2027-01-{20 - k}T05:30:00Z", closing=closing,
                        org_chain=[s.ORG, "North Circle", "Works Division"])
        return f.entry(page, seen="2027-01-14T08:00:00Z")

    def setup_store(self, directory=None, rows=ROWS):
        if directory:
            directory.mkdir(exist_ok=True)
        r = s.make_run(directory or self.dir, s.Fabric({s.ORIGIN: s.portal(feed=[1])}, s.Clock()), s.Clock(), details=0)
        r.store = {"demo": {l2.tender_id(k): self.entry(k) for k in rows}}
        r.save()

    def go(self, *, more=None, backfill=1, budget=60, at=0, bad=(), directory=None, listed=ROWS):
        """One portal run; returns the run, the work item numbers asked for in order, and every endpoint hit in order.
        `more` None leaves the option out of the Run call (the constructor as it was)."""
        clock, asked, order = s.Clock(START + at), [], []
        base = s.Fabric({s.ORIGIN: s.portal(feed=[1], orgs={s.ORG: list(listed)})}, clock)

        def fabric(method, url, headers, body, timeout=None):
            order.append(url.rsplit("/", 1)[-1])
            if url.endswith("tender-details"):
                n = int(json.loads(body)["workItemId"][-10:])
                asked.append(n)
                if n in bad:
                    return 200, b"not json"
            return base(method, url, headers, body, timeout)
        extra = {} if more is None else dict(backfill_more=more)
        r = run.Run(directory or self.dir, run.Executor(fabric, clock, clock.sleep, clock), budget=budget, wall=3600.0,
                    details=0, backfill=backfill, **extra)
        r.stopped = None
        try:
            run.run_portal(r, "demo", s.ORIGIN, "/")
        except run.Stop as stop:
            r.stopped = stop.args[0]
        finally:
            r.save()
        return r, asked, order

    def detailed(self, directory=None):
        store = st.load((directory or self.dir) / "store.json", "store")
        return sorted(t for t, e in store["demo"].items() if "detail" in e["fields"])

    def misses(self):
        return st.load(self.dir / "misses.json", "misses")


class Extra(More):
    def test_fixed_input_exact_order_count_and_stored_details(self):
        self.setup_store()
        r, asked, order = self.go(more=3)
        self.assertEqual(asked, [1, 2, 3, 4])  # row 1 first, then the lists, then rows 2-4 (newest published first)
        lists = "front-end-latest-active-tenders-orgwise"
        self.assertEqual(order[order.index("tender-details"):], ["tender-details", lists] + ["tender-details"] * 3)
        self.assertEqual(r.report["demo"]["backfilled"], 4)
        self.assertEqual(r.report["demo"]["details"], 0)
        self.assertIsNone(r.stopped)
        self.assertEqual(self.detailed(), [T[1], T[2], T[3], T[4]])
        self.assertFalse((self.dir / "misses.json").exists())

    def test_the_cap_is_n_and_a_short_list_is_just_exhausted(self):
        self.setup_store()
        r, asked, _ = self.go(more=1)
        self.assertEqual((asked, r.report["demo"]["backfilled"]), ([1, 2], 2))
        self.setup_store(self.dir / "b", rows=range(1, 4))
        r, asked, _ = self.go(more=10, directory=self.dir / "b", listed=range(1, 4))
        self.assertEqual((asked, r.report["demo"]["backfilled"], r.stopped), ([1, 2, 3], 3, None))

    def test_default_zero_matches_the_option_omitted_and_asks_nothing_after_the_lists(self):
        self.setup_store()
        copy = self.dir.parent / (self.dir.name + "-copy")
        shutil.copytree(self.dir, copy)
        self.addCleanup(shutil.rmtree, copy, True)
        a, asked_a, order_a = self.go(more=None)
        b, asked_b, order_b = self.go(more=0, directory=copy)
        self.assertEqual((asked_a, order_a), (asked_b, order_b))
        self.assertEqual(asked_a, [1])
        self.assertEqual(order_a[order_a.index("tender-details") + 1:].count("tender-details"), 0)
        names = sorted(p.name for p in self.dir.iterdir())
        self.assertEqual(names, sorted(p.name for p in copy.iterdir()))
        for name in names:
            self.assertEqual((self.dir / name).read_bytes(), (copy / name).read_bytes(), name)
        self.assertEqual((a.backfill_more, b.backfill_more), (0, 0))
        self.assertEqual(a.report, b.report)

    def test_a_miss_in_the_extra_loop_is_recorded_and_held_like_l10_05(self):
        self.setup_store()
        r, asked, _ = self.go(more=3, bad=(3,))
        self.assertEqual(asked, [1, 2, 3, 4])
        self.assertEqual(r.report["demo"]["backfilled"], 3)
        held = self.misses()
        self.assertEqual(list(held["demo"]), [T[3]])
        self.assertEqual(self.detailed(), [T[1], T[2], T[4]])
        r, asked, _ = self.go(more=3, at=HOUR)  # held for 24 h: row 3 is skipped, 5 and 6 are next
        self.assertEqual(asked, [5, 6])
        self.assertEqual(self.misses(), held)
        r, asked, _ = self.go(more=3, at=86400 + 600)  # the hold ended; the success clears the miss and the portal key
        self.assertEqual(asked, [3])
        self.assertEqual(self.misses(), {})

    def test_a_row_without_a_request_is_not_a_miss_in_the_extra_loop(self):
        self.setup_store()
        clock, asked = s.Clock(START), []
        robots = (200, b"User-agent: *\nDisallow: /nggepnic_home_service/home/tender-details\n")
        base = s.Fabric({s.ORIGIN: s.portal(feed=[1], robots=robots)}, clock)

        def fabric(method, url, headers, body, timeout=None):
            if url.endswith("tender-details"):
                asked.append(url)
            return base(method, url, headers, body, timeout)
        r = run.Run(self.dir, run.Executor(fabric, clock, clock.sleep, clock), budget=60, wall=3600.0, details=0,
                    backfill=1, backfill_more=2)
        run.run_portal(r, "demo", s.ORIGIN, "/")
        r.save()
        self.assertEqual((asked, r.misses, r.report["demo"]["backfilled"]), ([], {}, 0))
        self.assertFalse((self.dir / "misses.json").exists())

    def test_the_extra_loop_reads_a_fresh_list_after_the_organisation_lists_changed_the_rows(self):
        self.setup_store()
        r, asked, _ = self.go(more=5, listed=range(1, 4))  # rows 4-6 are no longer listed once the list finishes
        self.assertEqual(asked, [1, 2, 3])
        self.assertEqual(self.detailed(), [T[1], T[2], T[3]])
        self.setup_store(self.dir / "b")
        r, asked, _ = self.go(more=2, bad=(1,), directory=self.dir / "b")  # the row missed this run is not asked again
        self.assertEqual(asked, [1, 2, 3])

    def test_a_row_detailed_in_the_first_loop_is_not_asked_again(self):
        self.setup_store()
        r, asked, _ = self.go(more=5, backfill=2)
        self.assertEqual(asked, [1, 2, 3, 4, 5, 6])
        self.assertEqual(len(set(asked)), len(asked))
        self.assertEqual(r.report["demo"]["backfilled"], 6)

    def test_a_budget_that_ends_in_the_extra_loop_stops_and_keeps_what_was_stored(self):
        self.setup_store()
        full, asked, order = self.go(more=3)
        used = full.ex.count
        self.setup_store(self.dir / "b")
        r, asked, _ = self.go(more=3, budget=used - 1, directory=self.dir / "b")  # the last detail cannot be sent
        self.assertEqual((r.stopped, asked), ("budget", [1, 2, 3]))
        self.assertEqual(self.detailed(self.dir / "b"), [T[1], T[2], T[3]])
        self.assertEqual(r.report["demo"]["backfilled"], 3)
        self.assertEqual(st.load(self.dir / "b" / "store.json", "store")["demo"][T[4]]["fields"].keys(), {"page"})

    def test_replay_from_identical_state_gives_identical_files_and_no_duplicates(self):
        self.setup_store()
        other = Path(self.enterContext(tempfile.TemporaryDirectory())) / "copy"
        shutil.copytree(self.dir, other)
        self.go(more=2, bad=(2,))
        self.go(more=2, bad=(2,), directory=other)
        names = sorted(p.name for p in self.dir.iterdir())
        self.assertEqual(names, sorted(p.name for p in other.iterdir()))
        for name in names:
            self.assertEqual((self.dir / name).read_bytes(), (other / name).read_bytes(), name)
        self.assertEqual(self.detailed(), [T[1], T[3]])
        self.assertEqual(list(self.misses()["demo"]), [T[2]])
        before = {n: (self.dir / n).read_bytes() for n in names}
        self.go(more=0, at=1)  # nothing further without the option, and the stored details stay single
        self.assertEqual(self.detailed(), sorted(set(self.detailed())))
        self.assertEqual(list(self.misses()["demo"]), [T[2]])
        self.assertEqual(sorted(before), names)


class Entry(s.Offline):
    def call(self, *flags):
        (self.dir / "portals.json").write_text(json.dumps({"demo": s.ORIGIN + "/"}))
        out, clock = io.StringIO(), s.Clock()
        fabric = s.Fabric({s.ORIGIN: s.portal()}, clock)
        with contextlib.redirect_stdout(out):
            code = run.main(["--state-dir", str(self.dir / "state"), "--portals", str(self.dir / "portals.json"), *flags],
                            transport=fabric, clock=clock, sleep=clock.sleep)
        return code, json.loads(out.getvalue()), fabric

    def test_a_negative_or_non_integer_value_is_an_argparse_error_and_nothing_is_created(self):
        for value in ("-1", "x", "1.5"):
            with self.subTest(value), self.assertRaises(SystemExit) as stop, contextlib.redirect_stderr(io.StringIO()):
                self.call("--backfill-more", value)
            self.assertEqual(stop.exception.code, 2)
        self.assertFalse((self.dir / "state").exists())
        (self.dir / "state").mkdir()
        (self.dir / "state" / "keep.txt").write_bytes(b"x")
        before = self.snapshot()
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            self.call("--backfill-more", "-1")
        self.assertEqual(self.snapshot(), before | {"portals.json": (self.dir / "portals.json").read_bytes()})

    def test_the_flag_reaches_the_run_and_is_reported_through_backfilled(self):
        (self.dir / "state").mkdir()
        r = s.make_run(self.dir / "state", s.Fabric({s.ORIGIN: s.portal()}, s.Clock()), s.Clock(), details=0)
        r.store = {"demo": {l2.tender_id(k): f.entry(
            f.fields(100000 + k, work_item_id=l2.work_id(k), closing=CLOSE), seen="2027-01-14T08:00:00Z") for k in (1, 2, 3)}}
        r.save()
        code, doc, fabric = self.call("--details", "0", "--backfill-more", "2", "--budget", "60")
        asked = [json.loads(b)["workItemId"] for _, u, b in fabric.log if u.endswith("tender-details")]
        self.assertEqual((code, doc["portals"]["demo"]["backfilled"]), (0, 2))
        self.assertEqual(asked[-2:], [l2.work_id(1), l2.work_id(2)])


if __name__ == "__main__":
    import unittest
    unittest.main()
