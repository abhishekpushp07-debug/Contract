"""L04.09 Data age: generated_at is the newest fetch (the newest last_seen of the store, never in the
future), not the export time, so a stopped fetcher cannot keep old tenders looking current. A portal
not read for more than 24 h is left out as "portal-not-recent". Every origin, id and title is invented."""
import contextlib
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import io
import json

import _l04_support as f
from live import gepnic_export as ex
from live import gepnic_store as st

NOW = datetime(2026, 12, 20, 6, 0, tzinfo=timezone.utc)
HOUR = timedelta(hours=1)
ORIGINS = {"alpha": "https://alpha.demo.example", "beta": "https://beta.demo.example"}


def stamp(moment):
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def rows(code, n, seen, extra=()):
    """Two open tenders of a portal, read at `seen`, plus the `extra` entries."""
    own = {f"2026_{code.upper()}_{i}_1": f.entry(f.fields(i, code=code.upper(), title=f"Invented works package {i}"),
                                                seen=seen) for i in range(n, n + 2)}
    return own | dict(extra)


def two_portals(a_seen=NOW - HOUR, b_seen=NOW - 25 * HOUR):
    """Portal alpha, read 1 h ago (one entry a little older), and portal beta, read 25 h ago, whose
    rows are open and one of them also no longer listed."""
    older = {"2026_ALPHA_9_1": f.entry(f.fields(9, code="ALPHA"), seen=stamp(NOW - 5 * HOUR))}
    gone = {"2026_BETA_9_1": f.entry(f.fields(9, code="BETA"), seen=stamp(b_seen), absent=stamp(b_seen))}
    return {"alpha": rows("alpha", 1, stamp(a_seen), older), "beta": rows("beta", 1, stamp(b_seen), gone)}


class Age(f.Offline):
    def go(self, data=None, now=NOW):
        f.write_state(self.state, two_portals() if data is None else data, ORIGINS)
        return ex.export(self.state, self.editions, now)

    def current(self):
        return (self.editions / "current.json").read_bytes()

    def test_a_portal_read_1_h_ago_is_exported_and_one_read_25_h_ago_is_not(self):
        code, summary = self.go()
        self.assertEqual(code, 0)
        self.assertEqual(summary["status"], "written")
        self.assertEqual(summary["generated_at"], "2026-12-20T05:00:00Z")
        self.assertEqual(summary["exported"], 3)  # alpha's two tenders and the one seen 5 h ago: no per-tender age limit
        self.assertEqual(summary["excluded"], {"portal-not-recent": 3})  # beta's 2 open rows and its absent row
        edition = [p for p in self.editions.iterdir() if p.name != "current.json"]
        self.assertEqual(len(edition), 1)
        records = json.loads(edition[0].read_bytes())
        self.assertEqual([r["id"] for r in records], ["gepnic-alpha-2026_ALPHA_1_1", "gepnic-alpha-2026_ALPHA_2_1", "gepnic-alpha-2026_ALPHA_9_1"])
        self.assertEqual([r["checked"] for r in records], ["2026-12-20T05:00:00+00:00", "2026-12-20T05:00:00+00:00",
                                                           "2026-12-20T01:00:00+00:00"])  # each entry's own last_seen
        digest = sha256(edition[0].read_bytes()).hexdigest()
        self.assertEqual(self.current(), st.canon(
            {"count": 3, "edition": digest, "file": f"gepnic-{digest[:16]}.json",
             "generated_at": "2026-12-20T05:00:00Z", "stale_after": "2026-12-20T11:00:00Z"}))
        self.assertEqual(self.current().decode(), (
            '{"count":3,"edition":"%s","file":"gepnic-%s.json","generated_at":"2026-12-20T05:00:00Z",'
            '"stale_after":"2026-12-20T11:00:00Z"}' % (digest, digest[:16])))
        self.assertEqual(digest, "8b0657408698b2dad21dc7e5f5520f847b86b0d26e8f07984a0ece4b36797f9e")  # pinned bytes

    def test_a_stopped_fetcher_leaves_a_stale_edition_whose_generated_at_does_not_move(self):
        self.go()
        before = self.current()
        later = NOW + 7 * HOUR  # no fetch since 05:00: stale_after was 11:00
        code, summary = ex.export(self.state, self.editions, later)
        self.assertEqual((code, summary["status"], summary["generated_at"], summary["changed"]),
                         (0, "stale", "2026-12-20T05:00:00Z", False))
        self.assertEqual(self.current(), before)  # same manifest: generated_at and stale_after did not move
        self.assertLessEqual(datetime.fromisoformat(json.loads(self.current())["stale_after"]), later)
        again = f.files(self.dir)
        self.assertEqual(ex.export(self.state, self.editions, later + HOUR)[1]["status"], "stale")
        self.assertEqual(f.files(self.dir), again)  # a stale replay writes nothing either

    def test_a_stale_export_with_no_manifest_yet_writes_the_old_dates(self):
        code, summary = self.go(now=NOW + 7 * HOUR)
        self.assertEqual((code, summary["status"], summary["changed"]), (0, "stale", True))
        manifest = json.loads(self.current())
        self.assertEqual((manifest["generated_at"], manifest["stale_after"]),
                         ("2026-12-20T05:00:00Z", "2026-12-20T11:00:00Z"))

    def test_a_newer_fetch_moves_generated_at_and_rewrites_only_the_manifest(self):
        self.go()
        edition = {k: v for k, v in f.files(self.editions).items() if k != "current.json"}
        data = two_portals()  # the same open rows, plus a closed one that a fetch one minute ago has seen
        data["alpha"]["2026_ALPHA_8_1"] = f.entry(f.fields(8, code="ALPHA", closing="2026-12-19T00:00:00Z"),
                                                  seen=stamp(NOW - timedelta(minutes=1)))
        f.write_state(self.state, data, ORIGINS)
        code, summary = ex.export(self.state, self.editions, NOW)
        self.assertEqual((code, summary["status"], summary["generated_at"]), (0, "written", "2026-12-20T05:59:00Z"))
        self.assertEqual({k: v for k, v in f.files(self.editions).items() if k != "current.json"}, edition)

    def test_a_last_seen_after_now_counts_as_now(self):
        code, summary = self.go(two_portals(a_seen=NOW + 2 * HOUR))
        self.assertEqual((code, summary["generated_at"], summary["exported"]), (0, "2026-12-20T06:00:00Z", 3))
        self.assertEqual(json.loads(self.current())["stale_after"], "2026-12-20T12:00:00Z")
        self.assertEqual(ex.freshness(two_portals(a_seen=NOW + 2 * HOUR), NOW)["alpha"], NOW)

    def test_an_empty_store_gives_an_empty_edition_dated_now(self):
        for data in ({}, {"alpha": {}}):
            with self.subTest(data=data):
                code, summary = self.go(data)
                self.assertEqual((code, summary["generated_at"], summary["exported"]), (0, "2026-12-20T06:00:00Z", 0))
                self.assertEqual(json.loads(self.current()), {
                    "count": 0, "edition": sha256(b"[]").hexdigest(), "file": f"gepnic-{sha256(b'[]').hexdigest()[:16]}.json",
                    "generated_at": "2026-12-20T06:00:00Z", "stale_after": "2026-12-20T12:00:00Z"})

    def test_a_portal_exactly_24_h_old_is_kept_and_one_second_older_is_not(self):
        for age, exported, excluded in ((24 * HOUR, 2, {}), (24 * HOUR + timedelta(seconds=1), 0, {"portal-not-recent": 2})):
            with self.subTest(age=age):
                code, summary = self.go({"alpha": rows("alpha", 1, stamp(NOW - age))})
                self.assertEqual((code, summary["exported"], summary["excluded"]), (0, exported, excluded))
                self.assertEqual(summary["generated_at"], stamp(NOW - age))  # old either way: the edition is stale
                self.assertEqual(summary["status"], "stale")

    def test_the_whole_portal_is_one_reason_counted_before_the_row_reasons(self):
        data = {"beta": rows("beta", 1, stamp(NOW - 48 * HOUR), {"2026_BETA_7_1": f.entry(
            f.fields(7, code="BETA", title=None), seen=stamp(NOW - 48 * HOUR))})}
        self.assertEqual(self.go(data)[1]["excluded"], {"portal-not-recent": 3})

    def test_a_last_seen_that_is_no_stamp_is_refused_and_nothing_changes(self):
        """The sealed loader already calls such a store corrupt; freshness() refuses it on its own too."""
        self.go()
        for bad in ("2026-12-20 05:00:00", "2026-12-20T05:00:00+00:00", None, "yesterday"):
            with self.subTest(bad=bad):
                data = two_portals()
                data["alpha"]["2026_ALPHA_1_1"]["last_seen"] = bad
                f.write_state(self.state, data, ORIGINS)
                before = f.files(self.editions)
                code, summary = ex.export(self.state, self.editions, NOW)
                self.assertEqual((code, summary["status"], summary["reasons"], summary["edition"]),
                                 (2, "refused", ["state-corrupt"], None))
                self.assertNotIn("generated_at", summary)
                self.assertEqual(f.files(self.editions), before)  # byte-identical, with inodes and mtimes
                with self.assertRaises(ex.Refused):
                    ex.freshness(data, NOW)

    def test_a_corrupt_seal_is_refused_and_nothing_changes(self):
        self.go()
        path = self.state / "store.json"
        path.write_bytes(path.read_bytes().replace(b"alpha", b"alphb", 1))
        before = f.files(self.dir)
        code, summary = ex.export(self.state, self.editions, NOW)
        self.assertEqual((code, summary["reasons"]), (2, ["state-corrupt"]))
        self.assertEqual(f.files(self.dir), before)

    def test_the_same_input_replayed_writes_nothing(self):
        self.assertEqual(self.go()[1]["changed"], True)
        before = f.files(self.dir)
        for later in (timedelta(0), timedelta(minutes=10), timedelta(minutes=40)):
            code, summary = ex.export(self.state, self.editions, NOW + later)
            self.assertEqual((code, summary["status"], summary["changed"]), (0, "unchanged", False))
            self.assertEqual(f.files(self.dir), before)  # same files, inodes and modification times

    def test_the_one_line_on_stdout_names_generated_at_and_holds_no_tender_text(self):
        self.go()
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = ex.main(["--state-dir", str(self.state), "--editions-dir", str(self.editions),
                            "--now", "2026-12-20T06:10:00Z"])
        line = out.getvalue()
        self.assertEqual((code, line.count("\n")), (0, 1))
        self.assertEqual(json.loads(line)["generated_at"], "2026-12-20T05:00:00Z")
        for text in ("Invented", "ALPHA", "alpha.demo", "works package"):
            self.assertNotIn(text, line)
