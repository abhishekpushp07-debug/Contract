"""L10.09 --feed-again: after the organisation lists, the feed is read once more and its new rows are detailed, so new
organisations are found twice as often. Synthetic fixtures only; every test is offline (the tripwire proves it)."""
import contextlib
import io
import json
import shutil
import tempfile
from pathlib import Path

import _l02_support as l2
import _l03_support as s
from live import gepnic_run as run
from live import gepnic_store as st

START = s.NOW - 31 * 86400  # before the synthetic rows close, so the lists keep them open
NEW = "Demo Roads Wing"
THIRD = "Demo Canal Wing"
ORGS = {s.ORG: [1, 2, 3, 4], NEW: [7, 8], THIRD: [9, 10]}
FEEDS = ([1], [1, 2, 7, 8])  # the second feed adds rows 7 and 8, which no list has stored yet (2 the list stored)
LISTS = "front-end-latest-active-tenders-orgwise"
FEED, DETAIL = "get-home-page-active-tenders", "tender-details"


class Again(s.Offline):
    def go(self, *, again=None, feeds=FEEDS, details=2, backfill_more=1, budget=60, directory=None, second=None, at=0):
        """One portal run; returns the run and every endpoint hit in order (details as `tender-details:N`). `again` None
        leaves the option out of the Run call; `second` replaces the answer to the second feed request."""
        clock, order, seen = s.Clock(START + at), [], []
        base = s.Fabric({s.ORIGIN: s.portal(orgs=ORGS, feed=feeds[0])}, clock)

        def fabric(method, url, headers, body, timeout=None):
            name = url.rsplit("/", 1)[-1]
            order.append(name)
            if name == FEED:
                seen.append(1)
                if len(seen) > 1:
                    if second is not None:
                        return second
                    base.portals[s.ORIGIN]["feed"] = feeds[1]
            if name == DETAIL:
                order[-1] = f"{name}:{int(json.loads(body)['workItemId'][-10:])}"
            return base(method, url, headers, body, timeout)
        extra = {} if again is None else dict(feed_again=again)
        r = run.Run(directory or self.dir, run.Executor(fabric, clock, clock.sleep, clock), budget=budget, wall=3600.0,
                    details=details, backfill_more=backfill_more, **extra)
        r.stopped = None
        try:
            run.run_portal(r, "demo", s.ORIGIN, "/")
        except run.Stop as stop:
            r.stopped = stop.args[0]
        finally:
            r.save()
        return r, order

    def stored(self, directory=None):
        store = st.load((directory or self.dir) / "store.json", "store")["demo"]
        return sorted(t for t, e in store.items() if "detail" in e["fields"])

    def orgs(self, directory=None):
        return sorted(st.load((directory or self.dir) / "registry.json", "registry")["demo"])

    def asked(self, order):
        return [o for o in order if o.startswith(DETAIL)]


def tail(order):  # the requests from the first feed on
    return order[order.index(FEED):]


class Fixed(Again):
    def test_fixed_input_exact_sequence_count_registry_and_details(self):
        r, order = self.go(again=True)
        self.assertEqual(tail(order), [FEED, "tender-details:1", LISTS, FEED, "tender-details:7", "tender-details:8",
                                       "tender-details:2"])  # row 2, stored by the list, is not asked by the feed
        self.assertEqual(r.report["demo"]["details"], 3)  # row 1, then rows 7 and 8 of the second read
        self.assertEqual(r.report["demo"]["backfilled"], 1)
        self.assertEqual(r.report["demo"]["reasons"], [])
        self.assertIsNone(r.stopped)
        self.assertEqual(self.orgs(), sorted([s.ORG, NEW]))  # the new organisation is learned
        self.assertEqual(self.stored(), [l2.tender_id(k) for k in (1, 2, 7, 8)])

    def test_default_off_is_identical_to_the_option_omitted_and_reads_the_feed_once(self):
        a_dir, b_dir = self.dir / "a", self.dir / "b"
        a_dir.mkdir(), b_dir.mkdir()
        a, order_a = self.go(again=None, directory=a_dir)
        b, order_b = self.go(again=False, directory=b_dir)
        self.assertEqual(order_a, order_b)
        self.assertEqual(order_a.count(FEED), 1)
        self.assertFalse(a.feed_again or b.feed_again)
        self.assertEqual(a.report, b.report)
        names = sorted(p.name for p in a_dir.iterdir())
        self.assertEqual(names, sorted(p.name for p in b_dir.iterdir()))
        for name in names:
            self.assertEqual((a_dir / name).read_bytes(), (b_dir / name).read_bytes(), name)
        self.assertEqual(self.orgs(a_dir), [s.ORG])
        self.assertEqual(a.report["demo"]["details"], 1)

    def test_a_second_feed_that_is_not_json_gives_feed_again_unknown_and_the_backfill_goes_on(self):
        r, order = self.go(again=True, second=(200, b"not json"))
        self.assertEqual(r.report["demo"]["reasons"], ["feed-again-unknown"])
        self.assertEqual(tail(order), [FEED, "tender-details:1", LISTS, FEED, "tender-details:2"])  # the backfill-more row
        self.assertEqual((r.report["demo"]["backfilled"], r.report["demo"]["details"]), (1, 1))

    def test_a_refused_second_feed_gives_feed_again_and_the_refusal(self):
        r, order = self.go(again=True, second=(302, b""))
        self.assertEqual(r.report["demo"]["reasons"], ["feed-again-redirect"])
        self.assertEqual(tail(order)[-2:], [FEED, "tender-details:2"])  # the backfill-more row follows
        self.assertEqual(self.orgs(), [s.ORG])

    def test_the_first_read_keeps_its_own_reasons(self):
        clock = s.Clock(START)
        fabric = s.Fabric({s.ORIGIN: s.portal(orgs=ORGS, feed=[1], status={FEED: 302})}, clock)
        r = run.Run(self.dir, run.Executor(fabric, clock, clock.sleep, clock), budget=60, wall=3600.0, details=1,
                    feed_again=True)
        run.run_portal(r, "demo", s.ORIGIN, "/")
        self.assertEqual(r.report["demo"]["reasons"][:2], ["feed-redirect", "feed-again-redirect"])

    def test_rows_already_stored_are_not_asked_again_and_the_cap_is_the_second_reads_own(self):
        r, order = self.go(again=True, feeds=([1, 7], [1, 7, 2, 9]), details=2, backfill_more=0)
        self.assertEqual(self.asked(order), [f"tender-details:{k}" for k in (1, 7, 9)])  # 1 and 7 (first read), 2 (listed) not again
        self.assertEqual(r.report["demo"]["details"], 3)
        self.assertEqual(self.orgs(), sorted([s.ORG, NEW, THIRD]))
        d = self.dir / "b"
        d.mkdir()
        r, order = self.go(again=True, feeds=([1], [1, 9, 10]), details=1, backfill_more=0, directory=d)
        self.assertEqual(self.asked(order), ["tender-details:1", "tender-details:9"])  # the cap of 1 applies to the second read alone
        r, order = self.go(again=True, feeds=([1], [1, 9, 10]), details=1, backfill_more=0, directory=d, at=60)
        self.assertEqual(self.asked(order), [])  # the lists of the organisation learned by 9 stored row 10: nothing is new
        self.assertEqual(r.report["demo"]["details"], 0)

    def test_a_budget_stop_inside_the_organisation_lists_means_no_second_feed(self):
        _, order = self.go(again=True)
        d = self.dir / "b"
        d.mkdir()
        r, order = self.go(again=True, budget=order.index(LISTS), directory=d)  # the first list request cannot be sent
        self.assertEqual((r.stopped, order.count(FEED), order[-1]), ("budget", 1, "tender-details:1"))
        self.assertEqual(self.orgs(d), [s.ORG])

    def test_a_budget_stop_at_the_second_feed_propagates_even_with_nothing_after_it(self):
        _, order = self.go(again=True, backfill_more=0)
        d = self.dir / "b"
        d.mkdir()
        cut = len(order) - len(tail(order)) + tail(order).index(FEED, 1)  # requests before the second feed
        r, order = self.go(again=True, backfill_more=0, budget=cut, directory=d)
        self.assertEqual((r.stopped, order.count(FEED), order[-1]), ("budget", 1, LISTS))

    def test_replay_from_identical_state_gives_identical_files_and_no_duplicates(self):
        other = Path(self.enterContext(tempfile.TemporaryDirectory())) / "copy"
        self.go(again=True)
        shutil.copytree(self.dir, other)
        self.go(again=True, at=60)
        self.go(again=True, directory=other, at=60)
        names = sorted(p.name for p in self.dir.iterdir())
        self.assertEqual(names, sorted(p.name for p in other.iterdir()))
        for name in names:
            self.assertEqual((self.dir / name).read_bytes(), (other / name).read_bytes(), name)
        self.assertEqual(self.stored(), sorted(set(self.stored())))
        self.assertEqual(self.orgs(), sorted([s.ORG, NEW]))


class Entry(s.Offline):
    def call(self, *flags):
        (self.dir / "portals.json").write_text(json.dumps({"demo": s.ORIGIN + "/"}))
        out, clock = io.StringIO(), s.Clock()
        fabric = s.Fabric({s.ORIGIN: s.portal()}, clock)
        with contextlib.redirect_stdout(out):
            code = run.main(["--state-dir", str(self.dir / "state"), "--portals", str(self.dir / "portals.json"), *flags],
                            transport=fabric, clock=clock, sleep=clock.sleep)
        return code, json.loads(out.getvalue()), fabric

    def test_a_value_given_to_the_flag_is_an_argparse_error_and_nothing_is_created(self):
        for flags in (["--feed-again=x"], ["--feed-again", "1"]):
            with self.subTest(flags), self.assertRaises(SystemExit) as stop, contextlib.redirect_stderr(io.StringIO()):
                self.call(*flags)
            self.assertEqual(stop.exception.code, 2)
        self.assertFalse((self.dir / "state").exists())

    def test_the_flag_reaches_the_run(self):
        feeds = lambda f: sum(u.endswith(FEED) for _, u, _ in f.log)  # noqa: E731
        self.assertEqual(feeds(self.call("--feed-again", "--details", "0", "--budget", "60")[2]), 2)
        shutil.rmtree(self.dir / "state")
        self.assertEqual(feeds(self.call("--details", "0", "--budget", "60")[2]), 1)


if __name__ == "__main__":
    import unittest
    unittest.main()
