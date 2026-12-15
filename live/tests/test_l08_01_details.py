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
LISTED = "Listed under Bihar: published on the Government of Bihar portal. The exact worksite is not confirmed."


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
        none = {"docs": [], "pay": {"emd": None, "fee": None, "processing": None, "exempt": None}}  # L09.01: these previews publish neither
        self.assertEqual(data["details"], {
            "900001": {"estimate": 50391525, "offices": WATER} | none, "900002": {"estimate": None, "offices": ROADS} | none,
            "900004": {"estimate": 50391525, "offices": ROADS} | none, "900006": {"estimate": 50391525, "offices": ROADS} | none,
            "900007": {"estimate": 50391525, "offices": ROADS} | none,
            "900008": {"estimate": 1200, "offices": ["Government of Bihar"]} | none})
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
                         ("Demo Water Division", 50391525, [LISTED, note]))
        self.assertEqual((len(water["lots"][0]["notes"]), water["lots"][0]["state"]), (3, "Bihar"))
        # flag N: no estimate and no note; the division of the detail replaces the tree's
        self.assertEqual((roads["division"], "estimate" in roads["lots"][0], len(roads["lots"][0]["notes"])),
                         ("Demo Roads Division East", False, 2))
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
        route = f.routes() | previews({900006: b"<html>nope</html>", 900008: (404, b""), 900002: (200, b"[]")})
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


def hour(n):
    return f.Clock(f.NOW.replace(hour=n))


def edition(case):
    folder = case.editions / "bihar"
    return (folder / json.loads((folder / "current.json").read_text())["file"]).read_text()


def tamper(case, **change):
    from live import gepnic_store as st
    path = case.state / "bihar.json"
    path.write_bytes(st._seal("bihar", json.loads(path.read_bytes())["data"] | change))
    return path


class Round1Fixes(f.Offline):
    def test_a_huge_integer_estimate_is_none_and_never_crashes(self):
        self.assertIsNone(p.detail(b'{"tenderid":5,"pacVisibilityFlag":"Y","pacamt":1' + b"0" * 400 + b"}", 5).estimate)
        self.assertIsNone(p.detail(b'{"tenderid":5,"pacVisibilityFlag":"Y","pacamt":-1' + b"0" * 400 + b"}", 5).estimate)
        self.assertIsNone(p.detail(b'{"tenderid":5,"pacVisibilityFlag":"Y","pacamt":1e999}', 5).estimate)

    def test_a_huge_integer_estimate_does_not_stop_the_round(self):
        body = b'{"tenderid":900006,"pacVisibilityFlag":"Y","pacamt":1' + b"0" * 400 + b"}"
        code, summary, _, _ = f.run(self.state, route=f.routes() | previews({900006: body}), max_details=20)
        self.assertEqual((code, summary["status"], summary["rows"], summary["details"]), (0, "written", 8, 6))
        data = ef.load_state(self.state / "bihar.json")
        self.assertIsNone(data["details"]["900006"]["estimate"])
        self.assertEqual(len(data["rows"]), 8)

    def test_the_estimate_is_rounded_not_truncated(self):
        self.assertEqual(p.detail(preview(5, 1234.6), 5).estimate, 1235)
        self.assertEqual(p.detail(preview(5, 1234.4), 5).estimate, 1234)

    def test_a_chain_of_exactly_two_offices_gives_no_division(self):
        two = preview(900001, offices=["Government of Bihar", "Demo Water Department"])
        f.run(self.state, route=f.routes() | previews(FIXED | {900001: two}), max_details=20)
        ee.export(self.state, self.editions, f.NOW)
        water = next(r for r in json.loads(edition(self)) if r["id"] == "bihar-900001")
        self.assertNotIn("division", water)

    def test_robots_is_applied_to_each_preview_url(self):
        def robots(rule):
            return f.routes() | previews() | {("GET", f.ROBOTS): (200, b"User-agent: *\nDisallow: " + rule + b"\n")}
        path = b"/EPSV2Web/rest/tender/previewTenderByTenderId?tenderId="
        _, summary, opener, _ = f.run(self.state, route=robots(path + b"900006"), max_details=20)
        self.assertEqual(asked(opener), [str(t) for t in ORDER[1:]])
        self.assertEqual((summary["detail_refused"], summary["detail_skipped"], summary["details"]), ({"detail-robots-disallow": 1}, None, 5))
        # a rule on an id nobody has blocks nothing (the old probe asked for tenderId=1 only)
        _, summary, opener, _ = f.run(self.state, route=robots(path + b"1"), clock=hour(7), max_details=20)
        self.assertEqual((asked(opener), summary["details"]), (["900006"], 6))
        # a wildcard rule closes every id: nothing is asked, the rows are still saved
        fresh = self.dir / "other"
        fresh.mkdir()
        code, summary, opener, _ = f.run(fresh, route=robots(b"/*tenderId=9"), max_details=20)
        self.assertEqual((code, asked(opener), summary["detail_refused"], summary["details"], summary["rows"]),
                         (0, [], {"detail-robots-disallow": 6}, 0, 8))

    def test_each_of_these_answers_ends_the_phase(self):
        for status in (401, 403, 429, 302, 500):
            with self.subTest(status=status):
                fresh = self.dir / f"s{status}"
                fresh.mkdir()
                _, summary, opener, _ = f.run(fresh, route=f.routes() | previews({900008: (status, b"")}), max_details=20)
                self.assertEqual(asked(opener), ["900006", "900008"])
                self.assertEqual(summary["detail_refused"], {f"detail-http-{status}": 1})
                self.assertEqual((summary["status"], summary["details"]), ("written", 1))
                self.assertEqual(ef.load_state(fresh / "bihar.json")["detail_misses"], {"900008": 1})

    def test_a_login_or_captcha_page_ends_the_phase(self):
        page = b"<html>please enter the captcha</html>"
        _, summary, opener, _ = f.run(self.state, route=f.routes() | previews({900008: page}), max_details=20)
        self.assertEqual(asked(opener), ["900006", "900008"])
        self.assertEqual(summary["detail_refused"], {"detail-login-or-captcha": 1})
        self.assertEqual(ef.load_state(self.state / "bihar.json")["detail_misses"], {"900008": 1})

    def test_the_wall_boundary_a_request_due_exactly_at_the_wall_is_not_sent(self):
        _, _, opener, _ = f.run(self.state, route=many_routes(30), took=0.0, max_details=30)
        tree_end = opener.calls[3]["end"]
        starts = [c["start"] - tree_end for c in opener.calls[4:]]
        self.assertEqual(starts, [8.0 * k for k in range(1, 15)])  # the 15th would start at 120.0

    def test_max_details_zero_keeps_what_is_stored_for_listed_tenders(self):
        f.run(self.state, route=f.routes() | previews(), max_details=20)
        stored = ef.load_state(self.state / "bihar.json")["details"]
        _, summary, opener, _ = f.run(self.state, clock=hour(7), max_details=0)
        self.assertEqual(ef.load_state(self.state / "bihar.json")["details"], stored)
        self.assertNotIn("details", summary)
        self.assertEqual(len(opener.calls), 4)

    def test_a_stored_detail_that_could_not_have_been_written_is_corrupt(self):
        from live import gepnic_store as st
        f.run(self.state, route=f.routes() | previews(), max_details=20)
        bads = [{"estimate": 0, "offices": []}, {"estimate": 10 ** 12 + 1, "offices": []},
                {"estimate": None, "offices": [f"O{i}" for i in range(9)]}, {"estimate": None, "offices": ["a\nb"]},
                {"estimate": None, "offices": ["x" * (p.NAME_LIMIT + 1)]}, {"estimate": None, "offices": [" a"]},
                {"estimate": None, "offices": ["a  b"]}, {"estimate": None, "offices": ["a\x00"]}]
        for bad in bads:
            with self.subTest(bad=bad):
                path = tamper(self, details={"900001": bad})
                with self.assertRaises(st.Corrupt):
                    ef.load_state(path)
        tamper(self, details={"900001": {"estimate": 10 ** 12, "offices": [f"O{i}" for i in range(8)]}})
        self.assertEqual(len(ef.load_state(self.state / "bihar.json")["details"]), 1)


class Misses(f.Offline):
    def test_never_refused_tenders_go_before_refused_ones_so_bad_new_ones_cannot_starve_the_rest(self):
        route = many_routes(30) | {("POST", PRE + str(910029 - i)): (404, b"") for i in range(5)}
        _, summary, opener, _ = f.run(self.state, route=route, max_details=5)
        self.assertEqual(asked(opener), [str(910029 - i) for i in range(5)])
        self.assertEqual(ef.load_state(self.state / "bihar.json")["detail_misses"], {str(910029 - i): 1 for i in range(5)} | {})
        _, summary, opener, _ = f.run(self.state, route=route, clock=hour(7), max_details=5)
        self.assertEqual(asked(opener), [str(910024 - i) for i in range(5)])  # the older, never refused ones first
        _, summary, opener, _ = f.run(self.state, route=route, clock=hour(8), max_details=10, detail_wall=1e6)
        self.assertEqual(asked(opener), [str(910019 - i) for i in range(10)])
        # nothing but refused ones left: asked again, newest first
        _, summary, opener, _ = f.run(self.state, route=route, clock=hour(9), max_details=10, detail_wall=1e6)
        self.assertEqual(asked(opener), [str(910009 - i) for i in range(10)])
        _, summary, opener, _ = f.run(self.state, route=route, clock=hour(10), max_details=10, detail_wall=1e6)
        self.assertEqual(asked(opener), [str(910029 - i) for i in range(5)])
        self.assertEqual(summary["details"], 25)

    def test_after_three_misses_a_tender_is_not_asked_again_and_the_entry_goes_when_it_leaves(self):
        route = f.routes() | previews({900006: (404, b"")})
        seen = []
        for n in range(4):
            _, summary, opener, _ = f.run(self.state, route=route, clock=hour(7 + n), max_details=20)
            seen.append(asked(opener))
        self.assertEqual(seen[0], [str(t) for t in ORDER])
        self.assertEqual(seen[1:3], [["900006"], ["900006"]])
        self.assertEqual(seen[3], [])
        self.assertEqual(ef.load_state(self.state / "bihar.json")["detail_misses"], {"900006": 3})
        rows = [r for r in f.rows() if r["currenttenderid"] != 900006]
        f.run(self.state, route=f.routes() | previews() | {("POST", f.LIST): (200, f.dump(rows))}, clock=hour(12), max_details=20)
        self.assertNotIn("detail_misses", ef.load_state(self.state / "bihar.json"))

    def test_a_success_clears_the_misses_and_a_state_without_the_map_loads(self):
        f.run(self.state, route=f.routes() | previews({900006: (404, b"")}), max_details=20)
        self.assertEqual(ef.load_state(self.state / "bihar.json")["detail_misses"], {"900006": 1})
        f.run(self.state, route=f.routes() | previews(), clock=hour(7), max_details=20)
        data = ef.load_state(self.state / "bihar.json")
        self.assertNotIn("detail_misses", data)
        self.assertIn("900006", data["details"])

    def test_a_malformed_miss_map_makes_the_state_corrupt(self):
        from live import gepnic_store as st
        f.run(self.state, route=f.routes() | previews(), max_details=20)
        for bad in ({"900001": 0}, {"900001": 4}, {"900001": "1"}, {"900001": True}, {"900001": 1.0}, {"x": 1}, {"0": 1}, []):
            with self.subTest(bad=bad):
                path = tamper(self, detail_misses=bad)
                with self.assertRaises(st.Corrupt):
                    ef.load_state(path)
        path = tamper(self, detail_misses={"900001": 3, "900002": 1})
        self.assertEqual(ef.load_state(path)["detail_misses"], {"900001": 3, "900002": 1})


class Secrets(f.Offline):
    def test_no_token_contact_or_officer_reaches_stdout_stderr_state_or_edition_with_details_on(self):
        out, err = io.StringIO(), io.StringIO()
        clock = f.Clock()
        opener = f.Opener(clock, f.routes() | previews(FIXED))
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = ef.main(["--state-dir", str(self.state)], opener=opener, sleep=clock.sleep, mono=clock.mono, clock=clock.clock)
            self.assertEqual(code, 0)
            code, summary = ee.export(self.state, self.editions, f.NOW)
        self.assertEqual(code, 0)
        jwt = f.TOKEN.removeprefix("Bearer ")
        everything = out.getvalue() + err.getvalue() + (self.state / "bihar.json").read_text() + edition(self) + json.dumps(summary)
        for secret in (f.TOKEN, jwt, *jwt.split("."), *f.CONTACT, OFFICER):
            self.assertNotIn(secret, everything)
        self.assertIn('"details"', everything)  # the details really were on

    def test_a_second_export_of_the_same_state_changes_nothing(self):
        f.run(self.state, route=f.routes() | previews(FIXED), max_details=20)
        code, first = ee.export(self.state, self.editions, f.NOW)
        before = f.files(self.editions)
        code2, second = ee.export(self.state, self.editions, f.NOW)
        self.assertEqual((code, code2, first["changed"], second["changed"], second["status"]), (0, 0, True, False, "unchanged"))
        self.assertEqual(second["edition"], first["edition"])
        self.assertEqual(f.files(self.editions), before)


def misses_of(case, state=None):
    return ef.load_state((state or case.state) / "bihar.json").get("detail_misses", {})


class PhaseEndingMisses(f.Offline):
    def test_a_tender_that_always_gives_403_cannot_block_the_older_ones_for_good(self):
        route = f.routes() | previews({900006: (403, b"")})
        seen = []
        for n in range(5):
            _, summary, opener, _ = f.run(self.state, route=route, clock=hour(7 + n), max_details=20)
            seen.append(asked(opener))
        self.assertEqual(seen[0], ["900006"])  # round 1 ends at it
        self.assertEqual(seen[1], ["900008", "900002", "900001", "900007", "900004", "900006"])  # round 2: the others first
        self.assertEqual(seen[2:], [["900006"]] * 3)  # L09.01: a 403 never takes it past 2 misses, so it stays, at the back
        self.assertEqual(misses_of(self), {"900006": 2})
        self.assertEqual(sorted(ef.load_state(self.state / "bihar.json")["details"]), ["900001", "900002", "900004", "900007", "900008"])

    def test_a_portal_wide_outage_costs_one_miss_per_round_on_a_different_tender(self):
        route = many_routes(30) | {("POST", PRE + str(910000 + i)): (403, b"") for i in range(30)}
        for n in range(3):
            _, summary, opener, _ = f.run(self.state, route=route, clock=hour(7 + n), max_details=20)
            self.assertEqual(asked(opener), [str(910029 - n)])
            self.assertEqual(misses_of(self), {str(910029 - k): 1 for k in range(n + 1)})
        _, summary, opener, _ = f.run(self.state, route=many_routes(30), clock=hour(10), max_details=5)
        self.assertEqual(asked(opener), [str(910026 - i) for i in range(5)])  # recovered: never-missed first

    def test_a_timeout_a_network_error_and_a_too_large_answer_count_one_miss_for_that_tender(self):
        big = (200, b" " * (ef.DETAIL_CAP + 1))
        for name, served, reason in (("timeout", TimeoutError(), "detail-timeout"),
                                     ("network", urllib.error.URLError("boom"), "detail-network-error"),
                                     ("big", big, "detail-too-large")):
            with self.subTest(name):
                fresh = self.dir / name
                fresh.mkdir()
                _, summary, opener, _ = f.run(fresh, route=f.routes() | previews({900008: served}), max_details=20)
                self.assertEqual(asked(opener), ["900006", "900008"])
                self.assertEqual(summary["detail_refused"], {reason: 1})
                self.assertEqual(misses_of(self, fresh), {"900008": 1})

    def test_a_parse_refusal_counts_a_miss(self):
        for name, body in (("json", b"<html>nope</html>"), ("mismatch", preview(900001)), ("dup", b'{"tenderid":900008,"tenderid":900008}'),
                           ("object", b"[]")):
            with self.subTest(name):
                fresh = self.dir / name
                fresh.mkdir()
                _, summary, opener, _ = f.run(fresh, route=f.routes() | previews({900008: body}), max_details=20)
                self.assertEqual(len(asked(opener)), 6)  # the phase went on
                self.assertEqual(misses_of(self, fresh), {"900008": 1})

    def test_a_404_counts_a_miss_and_goes_on(self):
        _, _, opener, _ = f.run(self.state, route=f.routes() | previews({900008: (404, b"")}), max_details=20)
        self.assertEqual((len(asked(opener)), misses_of(self)), (6, {"900008": 1}))


class OneParse(f.Offline):
    def test_robots_is_parsed_once_per_round_however_many_rows_are_open(self):
        from unittest.mock import patch
        lines = "".join(f"Disallow: /private/{i:06d}/{'a' * 30}\n" for i in range(9000))
        robots = ("User-agent: *\n" + lines).encode()
        self.assertTrue(500_000 < len(robots) < ef.ROBOTS_CAP)
        route = many_routes(900) | {("GET", f.ROBOTS): (200, robots)}
        with patch.object(ef, "_rules", wraps=ef._rules) as rules:
            code, summary, opener, _ = f.run(self.state, route=route, took=0.0, max_details=900, detail_wall=1e9)
        self.assertEqual((code, summary["details"], rules.call_count), (0, 900, 1))
        self.assertEqual(len(asked(opener)), 900)


class BigIds(f.Offline):
    def test_ids_of_more_than_eighteen_digits_are_refused_and_the_state_stays_valid(self):
        self.assertTrue(p._int(10 ** 18 - 1))
        self.assertFalse(p._int(10 ** 18))
        data = f.rows()
        data[1]["currenttenderid"] = 10 ** 18
        data[2]["currentdeptid"] = 10 ** 18
        route = f.routes() | previews() | {("POST", f.LIST): (200, f.dump(data))}
        code, summary, _, _ = f.run(self.state, route=route, max_details=20)
        self.assertEqual((code, summary["status"], summary["refused"], summary["rows"]), (0, "written", {"bad-dept": 1, "bad-id": 1}, 6))
        code, summary, _, _ = f.run(self.state, route=route, clock=hour(7), max_details=20)
        self.assertEqual((code, summary["status"]), (0, "written"))
        tree = f.tree()
        tree[1]["organizationId"] = 10 ** 18
        code, summary, *_ = f.run(self.state, route=f.routes() | {("POST", f.TREE): (200, f.dump(tree))}, clock=hour(8))
        self.assertEqual((code, summary["status"], summary["refused"]), (0, "written", {"dept-bad-id": 1}))
