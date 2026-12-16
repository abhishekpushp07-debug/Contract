"""L10.26 --no-lists with --details N above 0 reads the home-page feed once, before the backfill, and details up to N of its
rows that are not stored yet; with --details 0 the pass is what L10.21 made it (no feed). The cursor stays byte for byte, the
registry learns the organisation, a refused or unknown feed is a reason and the backfill goes on. Offline, synthetic fixtures."""
import contextlib
import io
import json

import _l02_support as l2
import _l03_support as s
from test_l10_21_no_lists import DISCOVERY, FEED, Harness, ROWS
from live import gepnic_run as run
from live import gepnic_store as st


class NotJson(s.Fabric):
    def __call__(self, method, url, headers, body, timeout=None):
        if url.endswith("get-home-page-active-tenders"):
            self.log.append((method, url, None))
            self.times.append(self.clock() if self.clock else None)
            return 200, b"not json"
        return super().__call__(method, url, headers, body, timeout)


class Feeding(Harness):
    feed = [1, 6, 7, 8, 9]  # 1 is stored, 6-9 are not

    def portal(self, clock=None):
        return s.Fabric({s.ORIGIN: s.portal(orgs={s.ORG: list(range(1, 13))}, feed=self.feed, **self.extra)}, clock)

    extra = {}

    def test_one_feed_read_then_at_most_n_unseen_details_then_the_backfill(self):
        self.setup(ROWS, lists_run=False)
        r, fabric, _ = self.go(details=3, backfill=1, more=1)
        self.assertEqual(self.sequence(fabric), DISCOVERY + [FEED, "tender-details:06", "tender-details:07", "tender-details:08",
                                                              "tender-details:01", "tender-details:02"])
        self.assertEqual(r.report["demo"]["details"], 3)
        self.assertEqual(r.report["demo"]["backfilled"], 2)
        self.assertEqual(r.report["demo"]["lists"], False)
        self.assertEqual(r.report["demo"]["reasons"], [])

    def test_organisations_are_recorded_and_the_cursor_is_unchanged(self):
        self.setup(ROWS)
        cursor = self.files("cursor")
        (self.dir / "registry.json").unlink()
        r, fabric, _ = self.go(details=2, backfill=0, more=0)
        self.assertEqual(self.sequence(fabric), DISCOVERY + [FEED, "tender-details:06", "tender-details:07"])
        self.assertEqual(self.files("cursor"), cursor)
        self.assertEqual(sorted(st.load(self.dir / "registry.json", "registry")["demo"]), [s.ORG])
        stored = st.load(self.dir / "store.json", "store")["demo"]
        self.assertTrue(all("detail" in stored[l2.tender_id(k)]["fields"] for k in (6, 7)))

    def test_details_zero_asks_no_feed(self):
        self.setup(ROWS)
        r, fabric, _ = self.go(details=0)
        self.assertEqual(self.sequence(fabric), DISCOVERY + [f"tender-details:{k:02d}" for k in (1, 2, 3, 4)])
        self.assertEqual(r.report["demo"]["details"], 0)

    def test_stored_feed_rows_are_not_read_again(self):
        self.setup(ROWS, lists_run=False)
        r, fabric, _ = self.go(details=5, backfill=0, more=0)
        self.assertEqual(self.sequence(fabric)[3:], [FEED] + [f"tender-details:{k:02d}" for k in (6, 7, 8, 9)])
        r, fabric, _ = self.go(details=5, backfill=0, more=0)
        self.assertEqual(self.sequence(fabric)[3:], [FEED])
        self.assertEqual(r.report["demo"]["details"], 0)

    def test_a_refused_feed_is_a_reason_and_the_backfill_goes_on(self):
        self.extra = {"status": {FEED: 302}}
        self.setup(ROWS, lists_run=False)
        r, fabric, _ = self.go(details=3, backfill=2, more=0)
        self.assertEqual(r.report["demo"]["reasons"], ["feed-redirect"])
        self.assertEqual(self.sequence(fabric), DISCOVERY + [FEED, "tender-details:01", "tender-details:02"])

    def test_an_unknown_feed_is_a_reason_and_the_backfill_goes_on(self):
        self.setup(ROWS, lists_run=False)
        clock = s.Clock(s.NOW)
        fabric = NotJson({s.ORIGIN: s.portal(orgs={s.ORG: list(range(1, 13))}, feed=self.feed)}, clock)
        r = run.Run(self.dir, run.Executor(fabric, clock, clock.sleep, clock), budget=60, wall=3600.0, details=3,
                    backfill=2, backfill_more=0, lists=False)
        run.run_portal(r, "demo", s.ORIGIN, "/")
        self.assertEqual(r.report["demo"]["reasons"], ["feed-unknown"])
        self.assertEqual(self.sequence(fabric), DISCOVERY + [FEED, "tender-details:01", "tender-details:02"])


class Entry(s.Offline):
    def call(self, *flags):
        (self.dir / "portals.json").write_text(json.dumps({"demo": s.ORIGIN + "/"}))
        out, clock = io.StringIO(), s.Clock()
        fabric = s.Fabric({s.ORIGIN: s.portal()}, clock)
        with contextlib.redirect_stdout(out):
            code = run.main(["--state-dir", str(self.dir / "state"), "--portals", str(self.dir / "portals.json"), *flags],
                            transport=fabric, clock=clock, sleep=clock.sleep)
        return code, json.loads(out.getvalue()), fabric

    def test_details_alone_is_accepted_and_reads_the_feed(self):
        (self.dir / "state").mkdir()
        code, doc, fabric = self.call("--no-lists", "--details", "3", "--backfill", "0", "--backfill-more", "0", "--budget", "20")
        self.assertEqual(code, 0)
        self.assertEqual(doc["portals"]["demo"]["lists"], False)
        self.assertEqual(len(fabric.urls("get-home-page-active-tenders")), 1)
        self.assertEqual(len(fabric.urls("front-end-latest-active-tenders-orgwise")), 0)

    def test_all_three_zero_still_refuses(self):
        with self.assertRaises(SystemExit) as stop, contextlib.redirect_stderr(io.StringIO()) as err:
            self.call("--no-lists", "--details", "0", "--backfill", "0", "--backfill-more", "0")
        self.assertEqual(stop.exception.code, 2)
        self.assertIn("would read nothing", err.getvalue())
        self.assertFalse((self.dir / "state").exists())


if __name__ == "__main__":
    import unittest
    unittest.main()
