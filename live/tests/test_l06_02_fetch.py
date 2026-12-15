"""L06.02 Fetch: one polite round against the Bihar eproc2 open area, with an injected opener and clock.
No test touches a network; the tripwire proves it."""
import contextlib
import email.message
import fcntl
import http.cookiejar
from hashlib import sha256
import io
import json
import os
import ssl
import threading
import time
from datetime import timedelta
import urllib.error
import urllib.request
from unittest.mock import patch

import _l06_support as f
from live import eproc2_fetch as ef
from live import gepnic_store as st

PAGE_SEEN = [("GET", f.ROBOTS), ("GET", f.PAGE), ("POST", f.LIST), ("POST", f.TREE)]
SUMMARY = {"changed": True, "departments": 5, "refused": {}, "rows": 8, "status": "written"}


def stopped(reason, **extra):
    return {"changed": False, "departments": 0, "refused": {}, "reasons": [reason], "rows": 0, "status": "stopped"} | extra


class Fixed(f.Offline):
    def test_a_round_writes_the_exact_state_and_makes_exactly_four_requests(self):
        code, summary, opener, clock = f.run(self.state)
        self.assertEqual((code, summary), (0, SUMMARY))
        self.assertEqual([(c["method"], c["url"]) for c in opener.calls], PAGE_SEEN)
        data = ef.load_state(self.state / "bihar.json")
        self.assertEqual(data["fetched_at"], f.STAMP)
        self.assertEqual(data["refused"], {})
        self.assertEqual(data["departments"]["4"], ["Demo Roads Division North", 3])
        self.assertEqual(sorted(data["departments"]), ["1", "2", "3", "4", "6"])
        self.assertEqual([r["id"] for r in data["rows"]], list(range(900001, 900009)))
        self.assertEqual(data["rows"][0], {"id": 900001, "ref": "DWD/DEMO/001/2026-27", "dept": 2,
                                           "title": "Supply of water pipeline fittings for Demo town",
                                           "published": 1797309000000, "end": 1798111800000, "status": 3, "cancelled": False})
        self.assertEqual(f.names(self.state), ["bihar.json"])

    def test_the_requests_carry_the_exact_headers_and_bodies(self):
        _, _, opener, _ = f.run(self.state)
        robots, page, tenders, tree = opener.calls
        agent = "ContractProbe/0.2 (public tender research)"
        self.assertEqual(ef.AGENT, agent)
        for call in opener.calls:
            self.assertEqual((call["headers"]["user-agent"], call["timeout"]), (agent, 60))
        for call in (robots, page):
            self.assertNotIn("authorization", call["headers"])
            self.assertIsNone(call["body"])
        post = {"authorization": f.TOKEN, "referer": f.PAGE, "content-type": "application/json;charset=utf-8;",
                "accept": "application/json, text/plain, */*", "user-agent": agent}
        self.assertEqual((tenders["headers"], tenders["body"]), (post, b'{"orgId":"538"}'))
        self.assertEqual((tree["headers"], tree["body"]), (post, b""))

    def test_each_request_starts_eight_seconds_after_the_previous_one_ended(self):
        for took in (0.0, 1.0, 20.0):
            with self.subTest(took=took):
                fresh = self.dir / f"state-{took}"
                fresh.mkdir()
                code, _, opener, clock = f.run(fresh, took=took)
                self.assertEqual(code, 0)
                calls = opener.calls
                self.assertEqual([round(b["start"] - a["end"], 6) for a, b in zip(calls, calls[1:])], [8.0] * 3)
                self.assertEqual(clock.slept, [8.0] * 3)

    def test_the_gap_is_measured_from_the_end_and_never_slept_twice(self):
        clock = f.Clock()
        session = ef.Session(f.Opener(clock, f.routes()), clock.sleep, clock.mono)
        session.call("GET", f.ROBOTS)
        clock.t += 3
        session.call("GET", f.PAGE)  # 3 s and a 1 s response later: 8 - 3 left to wait
        self.assertEqual(clock.slept, [5.0])
        clock.t += 20
        session.call("GET", f.PAGE)  # long past the gap
        self.assertEqual(clock.slept, [5.0])

    def test_a_clean_page_view_of_the_listing_is_not_followed_by_other_hosts_or_paths(self):
        _, _, opener, _ = f.run(self.state)
        self.assertEqual({urllib.request.urlsplit(c["url"]).netloc for c in opener.calls}, {"eproc2.bihar.gov.in"})


class Refusal(f.Offline):
    """One domain mutation: a tender id twice. The round stops and every byte stays."""
    def test_a_duplicate_tender_id_stops_the_round_and_changes_nothing(self):
        f.run(self.state)
        before = f.quiet(self.dir)
        data = f.rows()
        data[1]["currenttenderid"] = data[0]["currenttenderid"]
        code, summary, opener, _ = f.run(self.state, clock=f.Clock(f.NOW.replace(minute=11)),
                                         route=f.routes() | {("POST", f.LIST): (200, f.dump(data))})
        self.assertEqual((code, summary), (2, stopped("tenders-duplicate-id")))
        self.assertEqual(len(opener.calls), 3)  # the tree is not asked for after a refusal
        self.assertEqual(f.quiet(self.dir), before)

    def test_a_refusal_on_a_fresh_directory_writes_nothing_at_all(self):
        code, summary, *_ = f.run(self.state, route=f.routes() | {("POST", f.LIST): (200, b'{"a":1}')})
        self.assertEqual((code, summary), (2, stopped("tenders-not-array")))
        self.assertEqual(f.names(self.state), [])

    def test_one_bad_row_is_dropped_and_counted_without_stopping(self):
        data = f.rows()
        data[0]["currentdescription"] = ""
        code, summary, *_ = f.run(self.state, route=f.routes() | {("POST", f.LIST): (200, f.dump(data))})
        self.assertEqual((code, summary), (0, SUMMARY | {"rows": 7, "refused": {"bad-title": 1}}))
        self.assertEqual(ef.load_state(self.state / "bihar.json")["refused"], {"bad-title": 1})


class OneBadOrganisation(f.Offline):
    def test_a_half_configured_department_does_not_stop_the_round(self):
        tree = f.tree()
        tree[3]["organizationName"] = None
        tree.append({"organizationId": 77, "parentId": None, "organizationName": "Demo New Department"})
        code, summary, *_ = f.run(self.state, route=f.routes() | {("POST", f.TREE): (200, f.dump(tree))})
        self.assertEqual((code, summary), (0, SUMMARY | {"departments": 4, "refused": {"dept-bad-name": 1, "dept-bad-parent": 1}}))
        self.assertEqual(sorted(ef.load_state(self.state / "bihar.json")["departments"]), ["1", "2", "3", "6"])


class Replay(f.Offline):
    def test_the_same_round_again_makes_no_request_and_writes_nothing(self):
        f.run(self.state)
        before = f.quiet(self.dir)
        code, summary, opener, _ = f.run(self.state)
        self.assertEqual((code, summary, opener.calls), (0, SUMMARY | {"changed": False, "status": "too-soon"}, []))
        self.assertEqual(f.quiet(self.dir), before)  # same bytes, inode and modification time

    def test_a_round_is_too_soon_for_ten_minutes_and_not_after(self):
        f.run(self.state)
        before = f.quiet(self.dir)
        for seconds in (1, 60, 599):
            code, summary, opener, _ = f.run(self.state, clock=f.Clock(f.NOW + timedelta(seconds=seconds)))
            self.assertEqual((code, summary["status"], opener.calls), (0, "too-soon", []))
        self.assertEqual(f.quiet(self.dir), before)
        code, summary, opener, _ = f.run(self.state, clock=f.Clock(f.NOW + timedelta(seconds=600)))
        self.assertEqual((code, summary["status"], len(opener.calls)), (0, "written", 4))

    def test_a_state_from_the_future_does_not_block_the_round(self):
        f.run(self.state, clock=f.Clock(f.NOW + timedelta(hours=2)))
        code, summary, opener, _ = f.run(self.state)
        self.assertEqual((code, summary["status"], len(opener.calls)), (0, "written", 4))
        self.assertEqual(ef.load_state(self.state / "bihar.json")["fetched_at"], "2026-12-20T06:00:00Z")

    def test_the_same_rows_eleven_minutes_later_replace_only_the_fetch_instant(self):
        f.run(self.state)
        first = ef.load_state(self.state / "bihar.json")
        later = f.Clock(f.NOW.replace(minute=11))
        code, summary, *_ = f.run(self.state, clock=later)
        self.assertEqual((code, summary["status"]), (0, "written"))
        second = ef.load_state(self.state / "bihar.json")
        self.assertEqual((second | {"fetched_at": 0}), (first | {"fetched_at": 0}))
        self.assertEqual(second["fetched_at"], "2026-12-20T06:11:00Z")
        self.assertEqual(len(f.names(self.state)), 1)

    def test_a_state_with_the_same_bytes_is_not_written_again(self):
        f.run(self.state)
        path = self.state / "bihar.json"
        before = f.quiet(self.dir)
        self.assertFalse(ef.save_state(path, ef.load_state(path)))
        self.assertEqual(f.quiet(self.dir), before)
        self.assertTrue(ef.save_state(path, ef.load_state(path) | {"fetched_at": "2026-12-20T07:00:00Z"}))

    def test_the_fetch_instant_is_when_the_tender_list_arrived(self):
        clock = f.Clock()
        opener = f.Opener(clock, f.routes())
        times = []

        def stamp():
            times.append(sum(1 for c in opener.calls if c["method"] == "POST"))
            return f.NOW + timedelta(seconds=len(times))
        code, summary = ef.fetch(self.state, opener=opener, sleep=clock.sleep, mono=clock.mono, clock=stamp, max_details=0)
        self.assertEqual(code, 0)
        self.assertEqual(times, [0, 1])  # once to stamp the attempt, once right after the first POST
        self.assertIn("2026-12-20T06:00:02Z", (self.state / "bihar.json").read_text())


class Stops(f.Offline):
    def stop(self, reason, route, calls=None, **extra):
        self.rounds = getattr(self, "rounds", 0) + 1
        fresh = self.dir / f"round-{self.rounds}"  # every round in its own state directory
        fresh.mkdir()
        code, summary, opener, _ = f.run(fresh, route=route)
        self.assertEqual((code, summary), (2, stopped(reason, **extra)))
        self.assertEqual(f.names(fresh), [])  # only the attempt record is left
        if calls is not None:
            self.assertEqual(len(opener.calls), calls)
        return opener

    def test_robots_rules_that_close_the_portal_stop_before_any_page(self):
        for rules in ("User-agent: *\nDisallow: /EPSV2Web\n", "User-agent: *\nDisallow: /\n",
                      "User-agent: *\nDisallow: /EPSV2Web/rest/openarea\n", "User-agent: *\nDisallow: /EPSV2Web/rest/organization/*\n",
                      "# x\nUser-agent: bot\nDisallow:\n\nUser-agent: *\nDisallow: /EPSV2Web/openarea # no\n"):
            with self.subTest(rules=rules):
                self.stop("robots-disallow", f.routes() | {("GET", f.ROBOTS): (200, rules.encode())}, calls=1)

    def test_robots_rules_that_leave_the_paths_open_let_the_round_run(self):
        for rules in (b"", b"User-agent: *\nDisallow:\n", b"User-agent: *\nDisallow: /admin\n", b"User-agent: other\nDisallow: /\n",
                      b"User-agent: *\nDisallow: /\nAllow: /EPSV2Web\n", b"<html>soft 404</html>",
                      b"User-agent: *\nDisallow: /EPSV2Web/rest/openarea/x\n"):
            with self.subTest(rules=rules):
                code, *_ = f.run(self.state, route=f.routes() | {("GET", f.ROBOTS): (200, rules)})
                self.assertEqual(code, 0)

    def test_robots_that_cannot_be_read_stop_the_round(self):
        for status in (403, 500, 301, 302, 503):
            with self.subTest(status=status):
                self.stop("robots-unavailable", f.routes() | {("GET", f.ROBOTS): (status, b"")}, calls=1)
        self.stop("too-large", f.routes() | {("GET", f.ROBOTS): (200, b"#" * (ef.ROBOTS_CAP + 1))}, calls=1)

    def test_robots_is_asked_once_per_round(self):
        _, _, opener, _ = f.run(self.state)
        self.assertEqual([c["url"] for c in opener.calls].count(f.ROBOTS), 1)

    def test_a_listing_that_is_not_a_listing_stops(self):
        wall = b"<html><form>Please enter the captcha <input type='password'></form></html>"
        self.stop("login-wall", f.routes() | {("GET", f.PAGE): (200, wall)}, calls=2)
        self.stop("no-guest-token", f.routes() | {("GET", f.PAGE): (200, f.LISTING.replace(f.TOKEN.encode(), b""))}, calls=2)
        self.stop("no-guest-token", f.routes() | {("GET", f.PAGE): (200, b"<html>orgId = '538';</html>")}, calls=2)
        self.stop("no-org-id", f.routes() | {("GET", f.PAGE): (200, f.LISTING.replace(b"orgId = '538'", b"x"))}, calls=2)
        self.stop("unexpected-org", f.routes() | {("GET", f.PAGE): (200, f.LISTING.replace(b"'538'", b"'539'"))}, calls=2)

    def test_a_status_other_than_200_stops_with_its_code(self):
        for url, method, calls in ((f.PAGE, "GET", 2), (f.LIST, "POST", 3), (f.TREE, "POST", 4)):
            for status in (204, 401, 403, 404, 429, 500, 503):
                with self.subTest(url=url, status=status):
                    self.stop(f"http-{status}", f.routes() | {(method, url): (status, b"[]")}, calls=calls)
            with self.subTest(url=url, status=302):
                self.stop("redirect", f.routes() | {(method, url): (302, b"")}, calls=calls)

    def test_a_json_request_that_answers_with_a_login_or_captcha_page_stops(self):
        for body in (b"<html>Login required</html>", b"<form>captcha</form>", b"Enter your Password"):
            self.stop("login-or-captcha", f.routes() | {("POST", f.LIST): (200, body)}, calls=3)
            self.stop("login-or-captcha", f.routes() | {("POST", f.TREE): (200, body)}, calls=4)
        self.stop("tenders-not-json", f.routes() | {("POST", f.LIST): (200, b"maintenance")}, calls=3)
        self.stop("departments-not-json", f.routes() | {("POST", f.TREE): (200, b"")}, calls=4)

    def test_a_response_the_parser_refuses_stops_with_the_reason(self):
        self.stop("tenders-not-array", f.routes() | {("POST", f.LIST): (200, b"{}")})
        self.stop("departments-not-array", f.routes() | {("POST", f.TREE): (200, b"{}")})
        self.stop("departments-no-valid-department", f.routes() | {("POST", f.TREE): (200, b"[1]")})

    def test_the_body_cap_is_exact(self):
        pad = lambda n: b"[" + b" " * (n - 2) + b"]"  # noqa: E731
        fresh = self.dir / "fresh"
        fresh.mkdir()
        code, summary, *_ = f.run(fresh, route=f.routes() | {("POST", f.LIST): (200, pad(ef.CAP))})
        self.assertEqual((code, summary["rows"]), (0, 0))
        self.stop("too-large", f.routes() | {("POST", f.LIST): (200, pad(ef.CAP) + b" ")})
        self.stop("too-large", f.routes() | {("GET", f.PAGE): (200, b"x" * (ef.CAP + 1))})

    def test_a_response_that_arrives_too_slowly_stops(self):
        code, summary, *_ = f.run(self.state, took=61.0)
        self.assertEqual((code, summary["reasons"]), (2, ["timeout"]))
        self.assertEqual(f.names(self.state), [])

    def test_network_errors_stop_with_a_fixed_reason(self):
        for error, reason in ((urllib.error.URLError("secret " + f.TOKEN), "network-error"), (TimeoutError("t"), "timeout"),
                              (urllib.error.URLError(TimeoutError()), "timeout"), (ssl.SSLError("bad certificate"), "network-error"),
                              (ConnectionResetError("r"), "network-error")):
            with self.subTest(error=type(error).__name__):
                self.stop(reason, f.routes() | {("POST", f.LIST): error}, calls=3)

    def test_a_request_to_another_host_is_refused_before_it_is_sent(self):
        clock = f.Clock()
        opener = f.Opener(clock, {})
        session = ef.Session(opener, clock.sleep, clock.mono)
        for url in ("http://eproc2.bihar.gov.in/x", "https://other.example/x", "https://eproc2.bihar.gov.in@other.example/",
                    "https://eproc2.bihar.gov.in:8443/x", "https://eproc2.bihar.gov.in.other.example/", "ftp://eproc2.bihar.gov.in/"):
            with self.subTest(url=url), self.assertRaises(ef.Stop) as stop:
                session.call("GET", url)
            self.assertEqual(stop.exception.args, ("foreign-host",))
        self.assertEqual(opener.calls, [])


class Locks(f.Offline):
    def test_a_damaged_state_file_is_never_replaced_and_no_request_is_made(self):
        f.run(self.state)
        path = self.state / "bihar.json"
        for damage in (lambda b: b.replace(b"Demo", b"Demx", 1), lambda b: b"{}", lambda b: b""):
            path.write_bytes(damage(path.read_bytes()))
            before = f.quiet(self.dir)
            code, summary, opener, _ = f.run(self.state)
            self.assertEqual((code, summary["reasons"], opener.calls), (2, ["state-corrupt"], []))
            self.assertEqual(f.quiet(self.dir), before)

    def test_a_sealed_state_of_the_wrong_shape_is_corrupt(self):
        f.run(self.state)
        good = ef.load_state(self.state / "bihar.json")
        def bad(**change):
            return good | change
        rows = [dict(good["rows"][0], id="1")]
        zero = lambda **change: bad(rows=[dict(good["rows"][0], **change)])  # noqa: E731
        for broken in (bad(rows=rows), bad(extra=1), bad(fetched_at="2026-12-20"), bad(departments={"1": ["", 0]}),
                       bad(rows=[dict(good["rows"][0], cancelled=1)]), bad(refused={"x": 0}), bad(departments={"a": ["N", 0]}),
                       bad(rows=[dict(good["rows"][0], title="")]),
                       zero(id=0), zero(dept=0), zero(published=0), zero(end=0), zero(id=True), zero(status=True),
                       bad(departments={"0": ["N", 0]}), bad(departments={"1": ["N", -1]}), bad(refused={"x": True})):
            (self.state / "bihar.json").write_bytes(st._seal("bihar", broken))
            with self.assertRaises(st.Corrupt):
                ef.load_state(self.state / "bihar.json")
        (self.state / "bihar.json").write_bytes(st._seal("other", good))
        with self.assertRaises(st.Corrupt):
            ef.load_state(self.state / "bihar.json")

    def test_a_missing_state_directory_stops_with_no_request(self):
        code, summary, opener, _ = f.run(self.dir / "nowhere")
        self.assertEqual((code, summary["reasons"], opener.calls), (2, ["state-dir-missing"], []))
        self.assertFalse((self.dir / "nowhere").exists())

    def test_a_second_round_at_the_same_time_is_refused_without_a_request(self):
        fd = os.open(self.state, os.O_RDONLY | os.O_DIRECTORY)
        self.addCleanup(os.close, fd)
        fcntl.flock(fd, fcntl.LOCK_EX)
        code, summary, opener, _ = f.run(self.state)
        self.assertEqual((code, summary["reasons"], opener.calls), (2, ["already-running"], []))
        self.assertEqual(f.names(self.state), [])

    def test_a_write_error_is_an_io_error_and_leaves_the_old_file(self):
        f.run(self.state)
        before = f.quiet(self.dir)
        with patch("live.gepnic_export.write_atomic", side_effect=OSError("disk")):
            code, summary, *_ = f.run(self.state, clock=f.Clock(f.NOW.replace(minute=11)))
        self.assertEqual((code, summary["status"]), (3, "io-error"))
        self.assertEqual(f.quiet(self.dir), before)


class Secrets(f.Offline):
    def test_neither_the_token_nor_a_contact_field_is_ever_stored_or_printed(self):
        out, err = io.StringIO(), io.StringIO()
        clock = f.Clock()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = ef.main(["--state-dir", str(self.state), "--max-details", "0"], opener=f.Opener(clock, f.routes()), sleep=clock.sleep,
                           mono=clock.mono, clock=clock.clock)
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out.getvalue()), SUMMARY)
        self.assertEqual(out.getvalue(), json.dumps(SUMMARY, sort_keys=True, separators=(",", ":")) + "\n")
        jwt = f.TOKEN.removeprefix("Bearer ")
        everything = out.getvalue() + err.getvalue() + (self.state / "bihar.json").read_text()
        for secret in (f.TOKEN, jwt, jwt.split(".")[1], *f.CONTACT):
            self.assertNotIn(secret, everything)
        for text in ("Demo", "DWD/", "pipeline"):
            self.assertNotIn(text, out.getvalue())

    def test_a_stopped_round_prints_no_token_and_exits_2(self):
        out = io.StringIO()
        clock = f.Clock()
        route = f.routes() | {("POST", f.TREE): (500, f.TOKEN.encode())}
        with contextlib.redirect_stdout(out):
            code = ef.main(["--state-dir", str(self.state)], opener=f.Opener(clock, route), sleep=clock.sleep,
                           mono=clock.mono, clock=clock.clock)
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out.getvalue())["reasons"], ["http-500"])
        self.assertNotIn("eyJ", out.getvalue())

    def test_the_state_directory_is_required(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as stop:
            ef.main([])
        self.assertEqual(stop.exception.code, 2)


class Transport(f.Offline):
    def test_the_bundled_certificate_is_the_pinned_intermediate(self):
        der = ssl.PEM_cert_to_DER_cert(ef.INTERMEDIATE)
        self.assertEqual(sha256(der).hexdigest(), "6542d176bed50f193c0ce297ae44ecd8a0a86bec2ede682769344059b4e78530")
        self.assertEqual(ef.FINGERPRINT, sha256(der).hexdigest())

    def test_the_context_verifies_and_holds_the_intermediate(self):
        context = ef.make_context()
        self.assertEqual((context.verify_mode, context.check_hostname), (ssl.CERT_REQUIRED, True))
        self.assertIn(sha256(ssl.PEM_cert_to_DER_cert(ef.INTERMEDIATE)).hexdigest(),
                      [sha256(c).hexdigest() for c in context.get_ca_certs(binary_form=True)])
        self.assertTrue(context.verify_flags & ssl.VERIFY_X509_PARTIAL_CHAIN)

    def test_a_certificate_that_does_not_match_its_pin_is_never_loaded(self):
        other = ef.INTERMEDIATE.replace("MIIGTDCC", "MIIGTDCD", 1)
        with patch.object(ef, "INTERMEDIATE", other), self.assertRaises((RuntimeError, ssl.SSLError, ValueError)):
            ef.make_context()

    def test_the_opener_has_no_redirects_one_host_cookies_and_no_proxy_by_default(self):
        with patch.dict(os.environ, {"HTTPS_PROXY": "http://proxy.example:3128", "https_proxy": "http://proxy.example:3128"}):
            plain, proxied = ef.make_opener(), ef.make_opener(use_proxy=True)
        names = lambda o: [type(h).__name__ for h in o.handlers]  # noqa: E731
        proxy = lambda o: [h.proxies for h in o.handlers if isinstance(h, urllib.request.ProxyHandler)]  # noqa: E731
        self.assertEqual(proxy(plain), [])  # the environment proxies are not read
        self.assertEqual(proxy(proxied)[0].get("https"), "http://proxy.example:3128")
        for opener in (plain, proxied):
            self.assertIn("_NoRedirect", names(opener))
            self.assertNotIn("HTTPRedirectHandler", names(opener))
            https, = [h for h in opener.handlers if isinstance(h, urllib.request.HTTPSHandler)]
            self.assertEqual((https._context.verify_mode, https._context.check_hostname), (ssl.CERT_REQUIRED, True))
            self.assertEqual(len([h for h in opener.handlers if isinstance(h, urllib.request.HTTPCookieProcessor)]), 1)

    def test_no_redirect_is_ever_followed(self):
        handler = ef._NoRedirect()
        request = urllib.request.Request(f.PAGE)
        self.assertIsNone(handler.redirect_request(request, None, 302, "Found", {}, "https://other.example/"))
        self.assertIsNone(handler.redirect_request(request, None, 301, "Moved", {}, f.PAGE + "?x=1"))

    def test_cookies_are_taken_and_sent_for_the_portal_host_only(self):
        class Reply:
            def __init__(self, *cookies):
                self.message = email.message.Message()
                for cookie in cookies:
                    self.message["Set-Cookie"] = cookie

            def info(self):
                return self.message
        jar = ef.make_jar()
        jar.extract_cookies(Reply("a=1; Path=/"), urllib.request.Request("https://other.example/"))
        jar.extract_cookies(Reply("b=2; Domain=.other.example; Path=/"), urllib.request.Request("https://other.example/"))
        jar.extract_cookies(Reply("c=3; Domain=.gov.in; Path=/"), urllib.request.Request(f.PAGE))
        self.assertEqual(list(jar), [])
        jar.extract_cookies(Reply("JSESSIONID=demo; Path=/EPSV2Web; Secure"), urllib.request.Request(f.PAGE))
        self.assertEqual([c.name for c in jar], ["JSESSIONID"])
        sent = urllib.request.Request("https://other.example/EPSV2Web/")
        jar.add_cookie_header(sent)
        self.assertIsNone(sent.get_header("Cookie"))
        sent = urllib.request.Request(f.LIST)
        jar.add_cookie_header(sent)
        self.assertEqual(sent.get_header("Cookie"), "JSESSIONID=demo")


class Robots(f.Offline):
    def test_the_parser_reads_groups_comments_wildcards_and_ties(self):
        paths = ["/EPSV2Web/openarea/x", "/EPSV2Web/rest/y"]
        cases = (("User-agent: *\nDisallow: /EPSV2Web/rest\n", "/EPSV2Web/rest/y"),
                 ("User-agent: a\nUser-agent: *\nDisallow: /EPSV2Web/openarea\n", "/EPSV2Web/openarea/x"),
                 ("User-agent: a\nDisallow: /\nUser-agent: *\nDisallow:\n", None),
                 ("user-AGENT: *\nDISALLOW: /EPSV2Web/*/y\n", "/EPSV2Web/rest/y"),
                 ("User-agent: *\nDisallow: /EPSV2Web/rest/y$\n", "/EPSV2Web/rest/y"),
                 ("User-agent: *\nDisallow: /EPSV2Web/rest/yy$\n", None),
                 ("User-agent: *\nDisallow: /EPSV2Web\nAllow: /EPSV2Web/rest\n", "/EPSV2Web/openarea/x"),
                 ("User-agent: *\nDisallow: /EPSV2Web/rest\nAllow: /EPSV2Web/rest\n", None),
                 ("User-agent: *\r\nDisallow: /EPSV2Web/rest # comment\r\n", "/EPSV2Web/rest/y"),
                 ("garbage\nDisallow: /EPSV2Web\n", None))
        for text, want in cases:
            with self.subTest(text=text):
                self.assertEqual(ef.blocked(text, paths), want)


class Drip(f.Offline):
    """A server that drips never ends a request on its own. The transport ends it at its limit, by
    the wall clock, whatever the socket timeout says (every byte arrives inside it)."""
    LIMIT = 0.6

    def serve(self, head, drip=b"x"):
        server = f.Slow(head, drip)
        self.addCleanup(server.close)
        f.allow_loopback(self, server.port)
        return server

    def ask(self, server):
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        started = time.monotonic()
        with self.assertRaises(ef.Stop) as stop:
            ef.transport(opener, urllib.request.Request(server.url), self.LIMIT, ef.CAP)
        self.assertEqual(stop.exception.args, ("timeout",))
        self.assertLess(time.monotonic() - started, self.LIMIT + 2)
        self.assertGreaterEqual(time.monotonic() - started, self.LIMIT - 0.05)

    def test_a_body_that_drips_one_byte_at_a_time_ends_at_the_limit(self):
        self.ask(self.serve(b"HTTP/1.1 200 OK\r\nContent-Length: 1000000\r\n\r\n"))

    def test_headers_that_drip_end_at_the_limit(self):
        self.ask(self.serve(b"HTTP/1.1 200 OK\r\n", b"X"))

    def test_a_status_line_that_drips_ends_at_the_limit(self):
        self.ask(self.serve(b"HT", b"T"))

    def test_a_server_that_says_nothing_ends_at_the_limit(self):
        self.ask(self.serve(b"", b""))

    def test_a_prompt_real_answer_still_comes_through_read1(self):
        server = self.serve(b"HTTP/1.1 200 OK\r\nContent-Length: 5\r\nConnection: close\r\n\r\nhello", b"")
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        self.assertEqual(ef.transport(opener, urllib.request.Request(server.url), 5, ef.CAP), (200, b"hello"))
        server.head = b"HTTP/1.1 404 Not Found\r\nContent-Length: 3\r\nConnection: close\r\n\r\nno!"
        self.assertEqual(ef.transport(opener, urllib.request.Request(server.url), 5, ef.CAP), (404, b""))

    def test_a_dripped_round_stops_with_a_fixed_reason_and_changes_nothing(self):
        f.run(self.state)
        before = f.quiet(self.dir)
        gate = threading.Event()
        self.addCleanup(gate.set)

        class Hung:
            calls = 0

            def open(self, request, timeout=None):
                Hung.calls += 1
                gate.wait(10)  # a server that never finishes its headers
        clock = f.Clock(f.NOW.replace(minute=30))
        started = time.monotonic()
        code, summary = ef.fetch(self.state, opener=Hung(), sleep=clock.sleep, mono=clock.mono, clock=clock.clock, limit=0.3, max_details=0)
        self.assertEqual((code, summary["status"], summary["reasons"], Hung.calls), (2, "stopped", ["timeout"], 1))
        self.assertLess(time.monotonic() - started, 3)
        self.assertEqual(f.quiet(self.dir), before)  # the lock is released too
        self.assertEqual(f.run(self.state, clock=f.Clock(f.NOW.replace(minute=40)))[1]["status"], "written")


class RobotsRules(f.Offline):
    def run_with(self, rules, **kw):
        return f.run(self.state, route=f.routes() | {("GET", f.ROBOTS): (200, rules.encode())}, **kw)

    def test_a_group_naming_our_agent_beats_the_star_group_both_ways(self):
        code, *_ = self.run_with("User-agent: *\nDisallow: /\n\nUser-agent: ContractProbe\nDisallow:\n")
        self.assertEqual(code, 0)
        shutil_dir = self.dir / "other"
        shutil_dir.mkdir()
        code, summary, opener, _ = f.run(shutil_dir, route=f.routes() | {("GET", f.ROBOTS): (
            200, b"User-agent: *\nDisallow:\n\nUser-agent: ContractProbe/0.2\nUser-agent: other\nDisallow: /EPSV2Web\n")})
        self.assertEqual((code, summary["reasons"], len(opener.calls)), (2, ["robots-disallow"], 1))

    def test_the_longest_rule_wins_whatever_the_order(self):
        paths = ["/EPSV2Web/rest/y"]
        for text, want in (("User-agent: *\nDisallow: /EPSV2Web\nAllow: /EPSV2Web/rest\n", None),
                           ("User-agent: *\nAllow: /EPSV2Web/rest\nDisallow: /EPSV2Web\n", None),
                           ("User-agent: *\nAllow: /EPSV2Web\nDisallow: /EPSV2Web/rest\n", "/EPSV2Web/rest/y"),
                           ("User-agent: *\nDisallow: /EPSV2Web/rest\nAllow: /EPSV2Web\n", "/EPSV2Web/rest/y")):
            with self.subTest(text=text):
                self.assertEqual(ef.blocked(text, paths), want)

    def test_the_query_is_part_of_the_path_that_is_matched(self):
        tree = "/EPSV2Web/rest/organization/loadAllDeptWithParent?orgId=538"
        for rule, calls in ((tree, 1), (tree[:-3], 1), ("/EPSV2Web/rest/organization/loadAllDeptWithParent?orgId=539", 4),
                            ("/EPSV2Web/rest/organization/loadAllDeptWithParent$", 4)):
            with self.subTest(rule=rule):
                fresh = self.dir / f"s{abs(hash(rule))}"
                fresh.mkdir()
                code, summary, opener, _ = f.run(fresh, route=f.routes() | {("GET", f.ROBOTS): (200, f"User-agent: *\nDisallow: {rule}\n".encode())})
                self.assertEqual(len(opener.calls), calls)
                self.assertEqual(code, 0 if calls == 4 else 2)

    def test_a_crawl_delay_above_eight_seconds_is_the_gap(self):
        code, _, opener, clock = self.run_with("User-agent: *\nCrawl-delay: 20\n")
        self.assertEqual((code, clock.slept), (0, [20.0] * 3))
        self.assertEqual([round(b["start"] - a["end"], 6) for a, b in zip(opener.calls, opener.calls[1:])], [20.0] * 3)

    def test_a_small_or_unreadable_crawl_delay_keeps_eight_seconds(self):
        for text in ("Crawl-delay: 2", "Crawl-delay: soon", "Crawl-delay: -4", "Crawl-delay: inf", "Crawl-delay: nan"):
            with self.subTest(text=text):
                fresh = self.dir / f"d{abs(hash(text))}"
                fresh.mkdir()
                code, _, _, clock = f.run(fresh, route=f.routes() | {("GET", f.ROBOTS): (200, f"User-agent: *\n{text}\n".encode())})
                self.assertEqual((code, clock.slept), (0, [8.0] * 3))

    def test_a_crawl_delay_over_two_minutes_stops_the_round_before_any_page(self):
        code, summary, opener, _ = self.run_with("User-agent: *\nCrawl-delay: 120.5\n")
        self.assertEqual((code, summary["reasons"], len(opener.calls)), (2, ["crawl-delay-too-long"], 1))
        self.assertEqual(f.names(self.state), [])
        fresh = self.dir / "edge"
        fresh.mkdir()
        code, _, _, clock = f.run(fresh, route=f.routes() | {("GET", f.ROBOTS): (200, b"User-agent: *\nCrawl-delay: 120\n")})
        self.assertEqual((code, clock.slept), (0, [120.0] * 3))

    def test_our_own_group_decides_the_delay(self):
        code, _, _, clock = self.run_with("User-agent: *\nCrawl-delay: 100\n\nUser-agent: contractprobe\nCrawl-delay: 9\n")
        self.assertEqual((code, clock.slept), (0, [9.0] * 3))


class Spy:
    """Wraps a real response and records which read method is used and when its first bytes arrive."""
    def __init__(self, real, log, started):
        self.real, self.log, self.started = real, log, started
        self.status = real.status

    def __enter__(self):
        self.real.__enter__()
        return self

    def __exit__(self, *exc):
        return self.real.__exit__(*exc)

    def read1(self, n):
        data = self.real.read1(n)
        self.log.append(("read1", len(data), time.monotonic() - self.started))
        return data

    def read(self, n):
        self.log.append(("read", 0, time.monotonic() - self.started))
        return self.real.read(n)

    def close(self):
        self.real.close()


class Read1(f.Offline):
    serve = Drip.serve

    def test_the_first_chunk_is_taken_as_it_arrives_not_when_the_buffer_is_full(self):
        # No Content-Length: the body ends when the server closes, which it never does here.
        server = self.serve(b"HTTP/1.1 200 OK\r\nConnection: close\r\n\r\n" + b"y" * 100, b"")
        real = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        log, started = [], time.monotonic()

        class Opener:
            def open(self, request, timeout=None):
                return Spy(real.open(request, timeout=timeout), log, started)
        with self.assertRaises(ef.Stop):
            ef.transport(Opener(), urllib.request.Request(server.url), 1.0, ef.CAP)
        self.assertEqual(log[0][:2], ("read1", 100))
        self.assertLess(log[0][2], 0.5)  # long before the 1 s limit
        self.assertNotIn("read", [entry[0] for entry in log])


class Attempts(f.Offline):
    def later(self, **delta):
        return f.Clock(f.NOW + timedelta(**delta))

    def failed(self, clock=None):
        return f.run(self.state, clock=clock, route=f.routes() | {("POST", f.LIST): (500, b"")})

    def test_a_failed_round_followed_by_an_immediate_retry_is_too_soon_with_no_request(self):
        code, summary, opener, _ = self.failed()
        self.assertEqual((code, summary["reasons"], len(opener.calls)), (2, ["http-500"], 3))
        self.assertEqual(f.names(self.state), [])  # no state, only the attempt record
        for seconds in (0, 1, 599):
            code, summary, opener, _ = f.run(self.state, clock=self.later(seconds=seconds))
            self.assertEqual((code, summary["status"], opener.calls), (0, "too-soon", []))
        code, summary, opener, _ = f.run(self.state, clock=self.later(seconds=600))
        self.assertEqual((code, summary["status"], len(opener.calls)), (0, "written", 4))

    def test_a_round_that_is_too_soon_does_not_move_the_attempt_time(self):
        self.failed()
        record = (self.state / "bihar.attempt").read_bytes()
        self.assertEqual(record, b"2026-12-20T06:00:00Z")
        self.assertEqual(f.run(self.state, clock=self.later(minutes=9))[1]["status"], "too-soon")
        self.assertEqual((self.state / "bihar.attempt").read_bytes(), record)
        # so ten minutes after the FIRST attempt a round is allowed, though the last request was 1 minute ago
        self.assertEqual(f.run(self.state, clock=self.later(minutes=10))[1]["status"], "written")
        self.assertEqual((self.state / "bihar.attempt").read_bytes(), b"2026-12-20T06:10:00Z")

    def test_an_attempt_from_the_future_does_not_block_the_round(self):
        for name, future in (("day", b"2026-12-21T06:00:00Z"), ("year", b"2027-12-20T06:00:00Z")):
            with self.subTest(name):
                fresh = self.dir / name
                fresh.mkdir()
                (fresh / "bihar.attempt").write_bytes(future)
                code, summary, opener, _ = f.run(fresh)
                self.assertEqual((code, summary["status"], len(opener.calls)), (0, "written", 4))
                self.assertEqual((fresh / "bihar.attempt").read_bytes(), b"2026-12-20T06:00:00Z")
                self.assertEqual(f.run(fresh)[1]["status"], "too-soon")  # and it paces normally from now

    def test_a_missing_or_damaged_attempt_file_never_blocks_a_round(self):
        for junk in (b"", b"x", b"2026-12-20", b"\xff\xfe", b"2026-12-20T06:00:00+00:00", b"9999-12-31T00:00:00Z"[:10]):
            with self.subTest(junk=junk):
                fresh = self.dir / f"s{abs(hash(junk))}"
                fresh.mkdir()
                (fresh / "bihar.attempt").write_bytes(junk)
                code, summary, opener, _ = f.run(fresh)
                self.assertEqual((code, summary["status"], len(opener.calls)), (0, "written", 4))
                self.assertEqual((fresh / "bihar.attempt").read_bytes(), b"2026-12-20T06:00:00Z")
        fresh = self.dir / "none"
        fresh.mkdir()
        self.assertEqual(f.run(fresh)[1]["status"], "written")

    def test_the_attempt_is_recorded_before_the_first_request_and_holds_only_a_time(self):
        seen = []

        class Peek(f.Opener):
            def open(inner, request, timeout=None):
                seen.append((self.state / "bihar.attempt").read_bytes() if (self.state / "bihar.attempt").exists() else None)
                return super().open(request, timeout)
        clock = f.Clock()
        ef.fetch(self.state, opener=Peek(clock, f.routes()), sleep=clock.sleep, mono=clock.mono, clock=clock.clock, max_details=0)
        self.assertEqual(seen[0], b"2026-12-20T06:00:00Z")
        self.assertNotIn(b"eyJ", (self.state / "bihar.attempt").read_bytes())

    def test_a_write_error_on_the_attempt_is_an_io_error_and_no_request_is_made(self):
        with patch("live.gepnic_export.write_atomic", side_effect=OSError("disk")):
            code, summary, opener, _ = f.run(self.state)
        self.assertEqual((code, summary["status"], opener.calls), (3, "io-error", []))
        self.assertEqual(f.names(self.state), [])

    def test_a_refusal_before_the_round_does_not_leave_an_attempt(self):
        f.run(self.state)
        (self.state / "bihar.json").write_bytes(b"{}")
        (self.state / "bihar.attempt").unlink()
        self.assertEqual(f.run(self.state, clock=self.later(hours=1))[1]["reasons"], ["state-corrupt"])
        self.assertFalse((self.state / "bihar.attempt").exists())


class LoopbackGuard(f.Offline):
    """allow_loopback opens exactly one address; everything else still trips."""
    def test_only_the_one_port_on_127_0_0_1_gets_through(self):
        import asyncio
        import socket
        server = f.Slow(b"HTTP/1.1 200 OK\r\nContent-Length: 0\r\n\r\n", b"")
        self.addCleanup(server.close)
        other = socket.socket()
        other.bind(("127.0.0.1", 0))
        other.listen(1)
        self.addCleanup(other.close)
        port = other.getsockname()[1]
        f.allow_loopback(self, server.port)
        attempts = {
            "create_connection, another port": lambda: socket.create_connection(("127.0.0.1", port), 1),
            "connect, another port": lambda: socket.socket().connect(("127.0.0.1", port)),
            "connect_ex, the allowed port": lambda: socket.socket().connect_ex(("127.0.0.1", server.port)),
            "sendto, the allowed port": lambda: socket.socket(type=socket.SOCK_DGRAM).sendto(b"x", ("127.0.0.1", server.port)),
            "a name for the allowed port": lambda: socket.create_connection(("localhost", server.port), 1),
            "getaddrinfo, a public name": lambda: socket.getaddrinfo("example.com", 443),
            "getaddrinfo, localhost": lambda: socket.getaddrinfo("localhost", server.port),
            "asyncio": lambda: asyncio.run(asyncio.open_connection("127.0.0.1", port)),
        }
        for label, call in attempts.items():
            with self.subTest(label), self.assertRaises(AssertionError):
                call()
        socket.create_connection(("127.0.0.1", server.port), 1).close()  # the one that is allowed

    def test_without_it_nothing_gets_through_again(self):
        import socket
        with self.assertRaises(AssertionError):
            socket.create_connection(("127.0.0.1", 9), 1)
