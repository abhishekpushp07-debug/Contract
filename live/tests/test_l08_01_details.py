"""L08.01 Details: the estimated value and office chain of a Bihar tender, from its public preview.
Synthetic previews only; no test touches a network (the tripwire proves it)."""
import contextlib
import io
import json
import time
import urllib.error
import urllib.request

import _l06_support as f
from live import eproc2 as p
from live import eproc2_export as ee
from live import eproc2_fetch as ef

OFFICER = "DEALING-OFFICER-SENTINEL-0001"
PRE = ef.PREVIEW
WATER = ["Government of Bihar", "Demo Water Department", "Demo Chief Engineer", "Demo Water Division"]
ROADS = ["Government of Bihar", "Demo Roads Department", "Demo Roads Circle", "Demo Roads Division East"]
ORDER = [900006, 900008, 900002, 900001, 900007, 900004]  # open, not cancelled, newest published first


def preview(tid, pac=50391525.0, flag="Y", offices=None, **top):
    chain = {"creatorDetail": {"DealingOfficer": OFFICER}}
    if offices is not None:
        chain["creatorDetail"]["OrgHirarchy"] = {str(i): n for i, n in enumerate(offices, 1)}
    body = {"tenderid": tid, "tenderrefno": "X/1", "pacamt": pac, "pacVisibilityFlag": flag, "nit": "t", "offerValidity": 90,
            "publishdate": 1797309000000, "tenderPreviewMap": {"tenderType": "Open Tender", "procCat": "CIVIL", **chain},
            "templates": [{"x": "y" * 50}] * 20} | top
    return f.dump(body)


def previews(given=None):
    """Routes for every candidate; `given` maps a tender id to a body (or status, body)."""
    given, out = given or {}, {}
    for tid in ORDER:
        body = given.get(tid, preview(tid, offices=WATER if tid == 900001 else ROADS))
        out[("POST", PRE + str(tid))] = body if isinstance(body, (tuple, BaseException)) else (200, body)
    return out


def asked(opener):
    return [c["url"].removeprefix(PRE) for c in opener.calls if c["url"].startswith(PRE)]


FIXED = {900001: preview(900001, 50391525.0, offices=WATER),
         900002: preview(900002, 50391525.0, "N", offices=ROADS),
         900008: preview(900008, 1200, offices=["Government of Bihar"])}


class Fixed(f.Offline):
    def test_detail_parses_to_the_exact_detail_and_drops_the_officer(self):
        found = p.detail(preview(7, 50391525.4, offices=WATER), 7)
        self.assertEqual(found, p.Detail(7, 50391525, tuple(WATER)))
        self.assertNotIn(OFFICER, repr(found))

    def test_a_round_stores_the_exact_details_in_the_sealed_state_and_never_the_officer(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code, summary, opener, clock = f.run(self.state, route=f.routes() | previews(FIXED), max_details=20)
        self.assertEqual(code, 0)
        self.assertEqual(summary, {"changed": True, "departments": 5, "refused": {}, "rows": 8, "status": "written",
                                   "details": 6, "detail_refused": {}, "detail_skipped": None})
        self.assertEqual(asked(opener), [str(t) for t in ORDER])  # newest published first
        for call in opener.calls[4:]:
            self.assertEqual((call["method"], call["body"], call["headers"]["authorization"], call["headers"]["referer"]),
                             ("POST", b"", f.TOKEN, f.PAGE))
        calls = opener.calls
        self.assertEqual([round(b["start"] - a["end"], 6) for a, b in zip(calls, calls[1:])], [8.0] * 9)
        data = ef.load_state(self.state / "bihar.json")
        self.assertEqual(data["details"], {
            "900001": {"estimate": 50391525, "offices": WATER}, "900002": {"estimate": None, "offices": ROADS},
            "900004": {"estimate": 50391525, "offices": ROADS}, "900006": {"estimate": 50391525, "offices": ROADS},
            "900007": {"estimate": 50391525, "offices": ROADS}, "900008": {"estimate": 1200, "offices": ["Government of Bihar"]}})
        self.assertNotIn(OFFICER, (self.state / "bihar.json").read_text())
        self.assertNotIn(OFFICER, out.getvalue() + json.dumps(summary))

    def test_the_edition_carries_the_estimate_and_the_division_exactly(self):
        f.run(self.state, route=f.routes() | previews(FIXED), max_details=20)
        code, out = ee.export(self.state, self.editions, f.NOW)
        self.assertEqual(code, 0)
        folder = self.editions / "bihar"
        text = (folder / json.loads((folder / "current.json").read_text())["file"]).read_text()
        self.assertNotIn(OFFICER, text)
        by = {r["id"]: r for r in json.loads(text)}
        water, roads, root = by["bihar-900001"], by["bihar-900002"], by["bihar-900008"]
        note = "Estimated value as published on Bihar eProcurement."
        self.assertEqual((water["division"], water["lots"][0]["estimate"], water["lots"][0]["notes"][1:]),
                         ("Demo Water Division", 50391525, [note]))
        self.assertEqual(len(water["lots"][0]["notes"]), 2)
        # flag N: no estimate and no note; the division of the detail replaces the tree's
        self.assertEqual((roads["division"], "estimate" in roads["lots"][0], len(roads["lots"][0]["notes"])),
                         ("Demo Roads Division East", False, 1))
        # one office only: no division; the estimate is still shown
        self.assertEqual(("division" in root, root["lots"][0]["estimate"]), (False, 1200))
        for record in by.values():
            for key in ("state", "district", "city"):
                self.assertNotIn(key, record)

    def test_a_chain_whose_second_office_is_not_the_department_gives_no_division(self):
        other = preview(900001, offices=["Government of Bihar", "Some Other Department", "Circle", "Division"])
        f.run(self.state, route=f.routes() | previews(FIXED | {900001: other}), max_details=20)
        ee.export(self.state, self.editions, f.NOW)
        folder = self.editions / "bihar"
        records = json.loads((folder / json.loads((folder / "current.json").read_text())["file"]).read_text())
        water = next(r for r in records if r["id"] == "bihar-900001")
        self.assertNotIn("division", water)
        self.assertEqual(water["lots"][0]["estimate"], 50391525)


class Parser(f.Offline):
    def pac(self, value, flag="Y"):
        return p.detail(preview(5, value, flag), 5).estimate

    def test_estimate_only_when_visible_finite_positive_and_believable(self):
        self.assertEqual(self.pac(50391525.0), 50391525)
        self.assertEqual(self.pac(12), 12)
        self.assertEqual(self.pac(1e12), 10 ** 12)
        self.assertIsNone(self.pac(50391525.0, "N"))
        self.assertIsNone(self.pac(50391525.0, "y"))
        for bad in (float("nan"), float("inf"), float("-inf"), -1, 0, 0.0, 0.4, True, False, "50391525", None, [1], 1e12 + 1e5):
            with self.subTest(bad=bad):
                self.assertIsNone(self.pac(bad))
        self.assertIsNone(p.detail(f.dump({"tenderid": 5}), 5).estimate)
        self.assertIsNone(p.detail(b'{"tenderid":5,"pacVisibilityFlag":"Y","pacamt":NaN}', 5).estimate)

    def test_the_id_must_match_exactly(self):
        for bad in (6, "5", 5.0, True, None):
            with self.subTest(bad=bad), self.assertRaises(p.Refused) as r:
                p.detail(f.dump({"tenderid": bad}), 5)
            self.assertEqual(r.exception.args, ("detail-mismatch",))
        with self.assertRaises(p.Refused) as r:
            p.detail(f.dump({}), 5)
        self.assertEqual(r.exception.args, ("detail-mismatch",))

    def test_offices_are_ordered_by_integer_key_and_malformed_ones_are_empty(self):
        def offices(chain):
            return p.detail(f.dump({"tenderid": 5, "tenderPreviewMap": {"creatorDetail": {"OrgHirarchy": chain}}}), 5).offices
        self.assertEqual(offices({"2": "B", "1": "A", "3": " C\td "}), ("A", "B", "C d"))
        eight = {str(i): f"O{i}" for i in range(1, 9)}
        self.assertEqual(len(offices(eight)), 8)
        for bad in ({**eight, "9": "O9"}, {}, {"1": "A", "3": "C"}, {"0": "A"}, {"01": "A"}, {"1": "A", "2": ""},
                    {"1": "A", "2": 7}, {"1": "A\x00"}, {"1": "A", "2": "x" * 600}, {"a": "A"}, ["A"], "A", None):
            with self.subTest(bad=bad):
                self.assertEqual(offices(bad), ())
        for top in ({}, {"tenderPreviewMap": []}, {"tenderPreviewMap": {"creatorDetail": 3}}, {"tenderPreviewMap": {"creatorDetail": {}}}):
            self.assertEqual(p.detail(f.dump({"tenderid": 5} | top), 5).offices, ())

    def test_a_response_that_is_not_an_object_is_refused(self):
        for body, reason in ((b"[]", "not-object"), (b"nope", "not-json"), (b'{"tenderid":5,"tenderid":5}', "duplicate-key"),
                             (b" " * (p.DETAIL_LIMIT + 1), "too-large")):
            with self.subTest(body=body[:10]), self.assertRaises(p.Refused) as r:
                p.detail(body, 5)
            self.assertEqual(r.exception.args, (reason,))


class Refusal(f.Offline):
    """One domain mutation: a preview that answers for another tender."""
    def test_a_preview_for_another_tender_is_refused_counted_and_stored_nowhere(self):
        route = f.routes() | previews({900002: preview(900001, offices=ROADS)})
        code, summary, opener, _ = f.run(self.state, route=route, max_details=20)
        self.assertEqual(code, 0)
        self.assertEqual(summary["detail_refused"], {"detail-mismatch": 1})
        self.assertEqual((summary["details"], summary["status"], summary["rows"]), (5, "written", 8))
        data = ef.load_state(self.state / "bihar.json")
        self.assertNotIn("900002", data["details"])
        self.assertEqual(len(data["rows"]), 8)
        self.assertEqual(len(data["departments"]), 5)
        self.assertEqual(asked(opener), [str(t) for t in ORDER])  # asked once, the rest went on
        # next round: only the refused one is asked for again, once
        code, summary, opener, _ = f.run(self.state, route=route, clock=f.Clock(f.NOW.replace(minute=15)), max_details=20)
        self.assertEqual((code, asked(opener), summary["detail_refused"]), (0, ["900002"], {"detail-mismatch": 1}))

    def test_other_refusals_and_statuses_are_counted_without_failing_the_round(self):
        route = f.routes() | previews({900006: b"<html>login</html>", 900008: (404, b""), 900002: (200, b"[]")})
        code, summary, opener, _ = f.run(self.state, route=route, max_details=20)
        self.assertEqual(code, 0)
        self.assertEqual(summary["detail_refused"], {"detail-http-404": 1, "detail-not-json": 1, "detail-not-object": 1})
        self.assertEqual(summary["details"], 3)
        self.assertEqual(len(asked(opener)), 6)

    def test_a_server_error_ends_the_phase_but_the_rows_are_saved(self):
        route = f.routes() | previews({900008: (503, b"")})
        code, summary, opener, _ = f.run(self.state, route=route, max_details=20)
        self.assertEqual((code, summary["status"], summary["details"], summary["detail_refused"]), (0, "written", 1, {"detail-http-503": 1}))
        self.assertEqual(asked(opener), ["900006", "900008"])
        self.assertEqual(len(ef.load_state(self.state / "bihar.json")["rows"]), 8)

    def test_a_network_error_in_the_phase_does_not_fail_the_round(self):
        route = f.routes() | previews({900006: urllib.error.URLError("boom")})
        code, summary, opener, _ = f.run(self.state, route=route, max_details=20)
        self.assertEqual((code, summary["detail_refused"], summary["details"]), (0, {"detail-network-error": 1}, 0))
        self.assertEqual(len(asked(opener)), 1)


class Replay(f.Offline):
    def test_a_round_inside_the_too_soon_window_makes_no_request_and_a_complete_one_no_detail_request(self):
        route = f.routes() | previews()
        f.run(self.state, route=route, max_details=20)
        before = f.quiet(self.dir)
        code, summary, opener, _ = f.run(self.state, route=route, clock=f.Clock(f.NOW.replace(minute=5)), max_details=20)
        self.assertEqual((code, summary["status"], opener.calls), (0, "too-soon", []))
        self.assertEqual(f.quiet(self.dir), before)
        code, summary, opener, _ = f.run(self.state, route=route, clock=f.Clock(f.NOW.replace(hour=7)), max_details=20)
        self.assertEqual((code, summary["status"]), (0, "written"))
        self.assertEqual(asked(opener), [])
        self.assertEqual(len(opener.calls), 4)
        self.assertEqual((summary["details"], summary["detail_refused"]), (6, {}))


def many(count):
    rows = f.rows()
    out = []
    for i in range(count):
        row = dict(rows[0], currenttenderid=910000 + i, currenttenderrefno=f"DEMO/{i}",
                   currentTenderPublishDate=rows[0]["currentTenderPublishDate"] + i * 1000)
        out.append(row)
    return out


def many_routes(count):
    return f.routes() | {("POST", f.LIST): (200, f.dump(many(count)))} | {
        ("POST", PRE + str(910000 + i)): (200, preview(910000 + i, offices=WATER)) for i in range(count)}


class Limits(f.Offline):
    def test_at_most_max_details_per_round_newest_first(self):
        _, summary, opener, _ = f.run(self.state, route=many_routes(30), max_details=5)
        self.assertEqual(asked(opener), [str(910029 - i) for i in range(5)])
        self.assertEqual(summary["details"], 5)
        _, summary, opener, _ = f.run(self.state, route=many_routes(30), clock=f.Clock(f.NOW.replace(hour=7)), max_details=5)
        self.assertEqual(asked(opener), [str(910024 - i) for i in range(5)])  # the next five
        self.assertEqual(summary["details"], 10)

    def test_the_default_is_twenty(self):
        self.assertEqual(ef.MAX_DETAILS, 20)
        import inspect
        self.assertEqual(inspect.signature(ef.fetch).parameters["max_details"].default, 20)
        self.assertEqual(inspect.signature(ef.fetch).parameters["detail_wall"].default, 120.0)
        _, _, opener, _ = f.run(self.state, route=many_routes(30), took=0.0, max_details=ef.MAX_DETAILS, detail_wall=1e6)
        self.assertEqual(len(asked(opener)), 20)

    def test_the_wall_stops_new_requests_after_120_seconds_of_the_phase(self):
        _, summary, opener, clock = f.run(self.state, route=many_routes(30), max_details=30)
        tree_end = opener.calls[3]["end"]
        starts = [c["start"] - tree_end for c in opener.calls[4:]]
        self.assertEqual(len(starts), 13)  # 8 + 9k < 120 for k <= 12
        self.assertEqual(starts[-1], 8 + 9 * 12)
        self.assertTrue(all(s < ef.DETAIL_WALL for s in starts))
        self.assertEqual(summary["details"], 13)
        self.assertEqual(summary["status"], "written")

    def test_a_smaller_wall_is_respected_and_the_gap_wait_counts_toward_it(self):
        _, summary, opener, _ = f.run(self.state, route=many_routes(30), max_details=30, detail_wall=20.0)
        self.assertEqual(len(asked(opener)), 2)  # would start at 8, 17 and 26 s: the third is past 20 s
        self.assertEqual(summary["details"], 2)

    def test_a_crawl_delay_above_the_gap_skips_the_phase(self):
        route = f.routes() | previews() | {("GET", f.ROBOTS): (200, b"User-agent: *\nCrawl-delay: 9\n")}
        code, summary, opener, _ = f.run(self.state, route=route, max_details=20)
        self.assertEqual((code, summary["detail_skipped"], summary["details"], asked(opener)), (0, "crawl-delay", 0, []))
        self.assertEqual(len(opener.calls), 4)
        route = f.routes() | previews() | {("GET", f.ROBOTS): (200, b"User-agent: *\nCrawl-delay: 8\n")}
        _, summary, opener, _ = f.run(self.state, route=route, clock=f.Clock(f.NOW.replace(hour=7)), max_details=20)
        self.assertEqual((summary["detail_skipped"], summary["details"]), (None, 6))

    def test_a_robots_rule_closing_only_the_preview_skips_the_phase(self):
        route = f.routes() | previews() | {("GET", f.ROBOTS): (200, b"User-agent: *\nDisallow: /EPSV2Web/rest/tender/\n")}
        code, summary, opener, _ = f.run(self.state, route=route, max_details=20)
        self.assertEqual((code, summary["detail_skipped"], asked(opener), summary["status"]), (0, "robots-disallow", [], "written"))

    def test_details_of_tenders_that_left_the_list_are_dropped(self):
        f.run(self.state, route=f.routes() | previews(), max_details=20)
        rows = [r for r in f.rows() if r["currenttenderid"] not in (900001, 900008)]
        route = f.routes() | previews() | {("POST", f.LIST): (200, f.dump(rows))}
        _, summary, opener, _ = f.run(self.state, route=route, clock=f.Clock(f.NOW.replace(hour=7)), max_details=20)
        self.assertEqual(sorted(ef.load_state(self.state / "bihar.json")["details"]), ["900002", "900004", "900006", "900007"])
        self.assertEqual((summary["details"], asked(opener)), (4, []))

    def test_a_skipped_phase_keeps_the_stored_details_of_listed_tenders(self):
        f.run(self.state, route=f.routes() | previews(), max_details=20)
        route = f.routes() | {("GET", f.ROBOTS): (200, b"Crawl-delay: 9\n")}
        f.run(self.state, route=route, clock=f.Clock(f.NOW.replace(hour=7)), max_details=20)
        self.assertEqual(len(ef.load_state(self.state / "bihar.json")["details"]), 6)

    def test_an_old_state_without_details_loads_and_gains_them(self):
        f.run(self.state)  # the L06 shape: no details key
        self.assertNotIn("details", ef.load_state(self.state / "bihar.json"))
        code, out = ee.export(self.state, self.editions, f.NOW)
        self.assertEqual(code, 0)
        _, summary, _, _ = f.run(self.state, route=f.routes() | previews(), clock=f.Clock(f.NOW.replace(hour=7)), max_details=20)
        self.assertEqual(summary["details"], 6)

    def test_a_malformed_stored_detail_makes_the_state_corrupt(self):
        from live import gepnic_store as st
        f.run(self.state, route=f.routes() | previews(), max_details=20)
        path = self.state / "bihar.json"
        data = ef.load_state(path)
        for bad in ({"estimate": -1, "offices": []}, {"estimate": True, "offices": []}, {"estimate": None, "offices": [1]},
                    {"estimate": None, "offices": [], "name": OFFICER}, {"estimate": None}):
            with self.subTest(bad=bad):
                path.write_bytes(st._seal("bihar", data | {"details": {"900001": bad}}))
                with self.assertRaises(st.Corrupt):
                    ef.load_state(path)


class Drip(f.Offline):
    def test_the_watchdog_still_bounds_a_dripping_preview(self):
        server = f.Slow(b"HTTP/1.1 200 OK\r\nContent-Length: 1000000\r\n\r\n")
        self.addCleanup(server.close)
        f.allow_loopback(self, server.port)
        clock = f.Clock()
        fake = f.Opener(clock, f.routes(), took=0.0)
        real = urllib.request.build_opener(urllib.request.ProxyHandler({}))

        class Mixed:
            def open(self, request, timeout=None):
                if request.full_url.startswith(PRE):
                    return real.open(urllib.request.Request(server.url), timeout=timeout)
                return fake.open(request, timeout)
        started = time.monotonic()
        code, summary = ef.fetch(self.state, opener=Mixed(), sleep=clock.sleep, mono=clock.mono, clock=clock.clock,
                                 limit=0.6, max_details=20)
        self.assertLess(time.monotonic() - started, 3)
        self.assertEqual((code, summary["status"], summary["rows"]), (0, "written", 8))
        self.assertEqual((summary["detail_refused"], summary["details"]), ({"detail-timeout": 1}, 0))


class Printed(f.Offline):
    def test_main_prints_counts_only_and_no_officer(self):
        out, err = io.StringIO(), io.StringIO()
        clock = f.Clock()
        opener = f.Opener(clock, f.routes() | previews(FIXED))
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = ef.main(["--state-dir", str(self.state)], opener=opener, sleep=clock.sleep, mono=clock.mono, clock=clock.clock)
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out.getvalue())["details"], 6)
        self.assertEqual(len(asked(opener)), 6)  # the command line default is MAX_DETAILS
        for text in (OFFICER, "Demo", "Division", "50391525"):
            self.assertNotIn(text, out.getvalue() + err.getvalue())


class Validator(f.Offline):
    def test_the_edition_validator_accepts_only_whole_rupee_estimates(self):
        from live import gepnic_export as ex
        f.run(self.state, route=f.routes() | previews(FIXED), max_details=20)
        ee.export(self.state, self.editions, f.NOW)
        folder = self.editions / "bihar"
        record = json.loads((folder / json.loads((folder / "current.json").read_text())["file"]).read_text())[0]
        self.assertTrue(ex.valid(record))
        for bad in (-1, 1.5, float("nan"), float("inf"), True, "5", None, 10 ** 12 + 1):
            with self.subTest(bad=bad):
                self.assertFalse(ex.valid(record | {"lots": [record["lots"][0] | {"estimate": bad}]}))
        self.assertTrue(ex.valid(record | {"lots": [record["lots"][0] | {"estimate": 0}]}))
