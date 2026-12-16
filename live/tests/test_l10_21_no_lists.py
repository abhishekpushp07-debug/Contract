"""L10.21 gepnic_run --no-lists (Run lists=False): only tender details are read, first-sight rows before second reads; the
feed, seeds, organisation lists and feed-again are not asked, the cursor stays byte for byte, and the registry learns from details. Synthetic
fixtures only; every test is offline (the tripwire in the support modules proves it)."""
import contextlib
import io
import json

import _l02_support as l2
import _l03_support as s
import _l04_support as f
from live import gepnic_run as run
from live import gepnic_store as st

CLOSE = "2027-02-01T05:30:00Z"
DETAIL = "tender-details"
LISTS = "front-end-latest-active-tenders-orgwise"
FEED = "get-home-page-active-tenders"
DISCOVERY = ["robots.txt", "/", "get-home-page-content-by-portal-url"]


class Harness(s.Offline):
    def entry(self, k, detail=None, published="2027-01-10T05:30:00Z"):
        page = f.fields(100000 + k, work_item_id=l2.work_id(k), published=published, closing=CLOSE,
                        org_chain=[s.ORG, "North Circle", "Works Division"])
        stored = f.detail(100000 + k, work_item_id=l2.work_id(k), closing=CLOSE) if detail else None
        return f.entry(page, stored, seen="2027-01-14T08:00:00Z")

    def portal(self, clock=None):
        return s.Fabric({s.ORIGIN: s.portal(orgs={s.ORG: list(range(1, 13))}, feed=[1])}, clock)

    def setup(self, rows, lists_run=True):
        """A stored portal with rows (k -> detail kwarg); by default a normal list run first wrote a cursor and a registry."""
        clock = s.Clock()
        r = run.Run(self.dir, run.Executor(self.portal(clock), clock, clock.sleep, clock), budget=40, wall=3600.0, details=0)
        if lists_run:
            run.run_portal(r, "demo", s.ORIGIN, "/")
        r.store = {"demo": {l2.tender_id(k): self.entry(k, d, published=f"2027-01-{20 - k}T05:30:00Z") for k, d in rows.items()}}
        r.save()
        for name in ("cursor", "registry") if lists_run else ():
            self.assertTrue(json.loads((self.dir / f"{name}.json").read_text()))

    def go(self, *, start=s.NOW, lists=False, details=0, backfill=2, more=2, budget=60, wall=3600.0):
        clock = s.Clock(start)
        fabric = self.portal(clock)
        r = run.Run(self.dir, run.Executor(fabric, clock, clock.sleep, clock), budget=budget, wall=wall, details=details,
                    backfill=backfill, backfill_more=more, lists=lists)
        r.stopped = None
        try:
            run.run_portal(r, "demo", s.ORIGIN, "/")
        except run.Stop as stop:
            r.stopped = stop.args[0]
        finally:
            r.save()
        return r, fabric, clock

    @staticmethod
    def path(entry):
        method, url, body = entry
        tail = url.rsplit("/", 1)[-1]
        return f"{tail}:{json.loads(body)['workItemId'][-2:]}" if tail == DETAIL else tail or "/"

    def sequence(self, fabric):
        return [self.path(e) for e in fabric.log]

    def files(self, *names):
        return {n: (self.dir / f"{n}.json").read_bytes() for n in names}


ROWS = {1: None, 2: None, 3: "old", 4: "old", 5: "old"}


class NoLists(Harness):
    def test_exact_requests_first_sight_then_second_reads(self):
        self.setup(ROWS)
        r, fabric, _ = self.go()
        self.assertEqual(self.sequence(fabric), DISCOVERY + ["tender-details:01", "tender-details:02",
                                                              "tender-details:03", "tender-details:04"])
        self.assertEqual(r.report["demo"]["lists"], False)
        self.assertEqual(r.report["demo"]["backfilled"], 4)
        self.assertEqual(r.report["demo"]["details"], 0)

    def test_nothing_but_details_and_discovery_goes_out(self):
        self.setup(ROWS)
        r, fabric, _ = self.go(details=0, backfill=9, more=9)
        tails = [e[1].rsplit("/", 1)[-1] for e in fabric.log]
        for forbidden in (FEED, LISTS):
            self.assertNotIn(forbidden, tails)
        self.assertEqual(sorted(set(tails)), sorted({"robots.txt", "", DETAIL, "get-home-page-content-by-portal-url"}))
        self.assertEqual(self.sequence(fabric)[3:], [f"tender-details:{k:02d}" for k in (1, 2, 3, 4, 5)])

    def test_first_sight_rows_come_before_second_reads_even_when_newer_are_old(self):
        self.setup({1: "old", 2: "old", 3: None, 4: None})  # old ones are newer published
        r, fabric, _ = self.go(backfill=2, more=2)
        self.assertEqual(self.sequence(fabric)[3:], ["tender-details:03", "tender-details:04",
                                                     "tender-details:01", "tender-details:02"])

    def test_cursor_unchanged_byte_for_byte_and_registry_learns_from_details(self):
        self.setup(ROWS)
        before = self.files("cursor", "registry")
        r, fabric, _ = self.go()
        self.assertEqual(self.files("cursor"), {"cursor": before["cursor"]})
        self.assertNotEqual(self.files("registry"), {"registry": before["registry"]})  # last_seen refreshed by the details
        self.assertEqual(sorted(st.load(self.dir / "registry.json", "registry")["demo"]), [s.ORG])
        self.assertNotEqual(self.files("store")["store"], b"")
        stored = st.load(self.dir / "store.json", "store")["demo"]
        self.assertTrue(all("detail" in e["fields"] for e in (stored[l2.tender_id(k)] for k in (1, 2, 3, 4))))

    def test_fresh_dir_cursor_stays_empty_and_details_teach_the_registry(self):
        self.setup(ROWS, lists_run=False)
        r, fabric, _ = self.go()
        self.assertEqual(r.cursor, {})
        self.assertEqual(json.loads((self.dir / "cursor.json").read_text())["data"], {})
        self.assertEqual(sorted(json.loads((self.dir / "registry.json").read_text())["data"]["demo"]), [s.ORG])

    def test_budget_wall_and_spacing_hold(self):
        self.setup(ROWS)
        r, fabric, clock = self.go(backfill=3, more=3, budget=5)  # 3 discovery requests + 2 details
        self.assertEqual(len(fabric.log), 5)
        self.assertEqual(r.stopped, "budget")
        times = fabric.times
        self.assertTrue(all(b - a >= 8 for a, b in zip(times, times[1:])), times)
        r, fabric, clock = self.go(backfill=3, more=3, wall=20.0)
        self.assertEqual(r.stopped, "wall")
        self.assertLess(len(fabric.log), 3 + 6)


class Normal(Harness):
    def test_a_normal_run_keeps_the_old_phase_order(self):
        self.setup({2: None, 3: None, 4: "old", 5: "old"}, lists_run=False)
        r, fabric, _ = self.go(start=s.NOW - 31 * 86400, lists=True, details=1, backfill=1, more=3)
        phases = []
        for p in self.sequence(fabric)[3:]:
            kind = "detail" if p.startswith("tender-details") else p
            if not phases or phases[-1] != kind:
                phases.append(kind)
        # (the clock is before the synthetic list rows close) feed (its new detail), backfill detail, lists, then the second read
        self.assertEqual(phases, [FEED, "detail", LISTS, "detail"], phases)
        self.assertNotIn("lists", r.report["demo"])
        self.assertTrue(json.loads((self.dir / "registry.json").read_text())["data"]["demo"])


class Entry(s.Offline):
    def call(self, *flags):
        (self.dir / "portals.json").write_text(json.dumps({"demo": s.ORIGIN + "/"}))
        out, clock = io.StringIO(), s.Clock()
        fabric = s.Fabric({s.ORIGIN: s.portal()}, clock)
        with contextlib.redirect_stdout(out):
            code = run.main(["--state-dir", str(self.dir / "state"), "--portals", str(self.dir / "portals.json"), *flags],
                            transport=fabric, clock=clock, sleep=clock.sleep)
        return code, json.loads(out.getvalue()), fabric

    def test_refused_with_zero_backfill_and_nothing_on_disk(self):
        for flags in (["--no-lists", "--details", "0"], ["--no-lists", "--details", "0", "--backfill", "0", "--backfill-more", "0"]):
            with self.subTest(flags), self.assertRaises(SystemExit) as stop, contextlib.redirect_stderr(io.StringIO()) as err:
                self.call(*flags)
            self.assertEqual(stop.exception.code, 2)
            self.assertIn("would read nothing", err.getvalue())
        self.assertFalse((self.dir / "state").exists())

    def test_the_flag_reaches_the_run(self):
        (self.dir / "state").mkdir()
        code, doc, fabric = self.call("--no-lists", "--details", "0", "--backfill", "1", "--budget", "10")
        self.assertEqual(code, 0)
        self.assertEqual(doc["portals"]["demo"]["lists"], False)
        self.assertEqual([e[1].rsplit("/", 1)[-1] for e in fabric.log if "front-end" in e[1] or "active-tenders" in e[1]], [])


if __name__ == "__main__":
    import unittest
    unittest.main()
