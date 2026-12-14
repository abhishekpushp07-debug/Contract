"""L03.02 HTTP executor: only allowlisted, planned requests are sent, never early, every reply
is bounded, a struggling host is left alone, and the default transport is strict."""
import copy
import socket
import threading
import time
import ssl
import urllib.error
import urllib.request
from unittest.mock import MagicMock

import _l03_support as s
from live import gepnic as g
from live import gepnic_run as run

HOST = "etenders.demo.example"
SERVICE = g.Service(s.ORIGIN, s.SERVICE)


def answering(*answers):
    calls = []

    def transport(*args):
        calls.append(args)
        answer = answers[min(len(calls), len(answers)) - 1]
        if isinstance(answer, Exception):
            raise answer
        return answer
    return transport, calls


class Executor(s.Offline):
    def make(self, *answers):
        self.clock = s.Clock()
        transport, self.calls = answering(*(answers or ((200, b'{"ok":1}'),)))
        self.ex = run.Executor(transport, self.clock, self.clock.sleep, self.clock)
        return self.ex

    def feed(self):
        return g.plan(self.ex.pace, SERVICE, "feed", now=self.clock.t)

    def test_a_planned_request_waits_for_its_time_then_is_recorded(self):
        self.make()
        first = g.plan(self.ex.pace, SERVICE, "feed", now=s.NOW + 5)
        self.assertEqual(self.ex.send(first), run.Reply(200, b'{"ok":1}', None))
        self.assertEqual((self.clock.slept, self.ex.pace.sent), ([5.0], ((first, s.NOW + 5),)))
        self.assertEqual(self.calls, [("POST", first.url, first.headers, first.body, 30.0)])
        second = g.plan(self.ex.pace, SERVICE, "portal", now=s.NOW)  # planned 8 s after the first
        self.assertEqual(second.not_before, s.NOW + 13)
        self.ex.send(second)
        self.assertEqual((self.clock.t, self.ex.pace.sent[1]), (s.NOW + 13, (second, s.NOW + 13)))
        self.assertEqual(self.ex.hosts[HOST], {"last": s.NOW + 13, "until": 0.0, "strikes": 0})

    def test_tampered_or_unplanned_requests_are_refused_without_a_send(self):
        self.make()
        self.ex.send(self.feed())
        before = (self.ex.pace, self.clock.t, len(self.calls), copy.deepcopy(self.ex.hosts))
        forged = g.plan(self.ex.pace, SERVICE, "portal", now=s.NOW + 100)
        object.__setattr__(forged, "name", "nggepnic_home_service/captcha")
        for label, bad, reason in (("forged", forged, "not-allowed"), ("not a request", {"url": "x"}, "not-allowed"),
                                   ("early", s.request("portal", at=s.NOW + 3), "unplanned"),
                                   ("far ahead", s.request("portal", at=s.NOW + 10_000), "unplanned")):
            with self.subTest(label):
                self.assertEqual(self.ex.send(bad), run.Reply(None, b"", reason))
        self.assertEqual((self.ex.pace, self.clock.t, len(self.calls), self.ex.hosts), before)

    def test_a_replayed_request_is_not_sent_twice(self):
        self.make()
        good = self.feed()
        self.ex.send(good)
        self.assertEqual(self.ex.send(good).refusal, "unplanned")
        self.assertEqual(len(self.calls), 1)

    def test_replies_are_bounded_and_failures_become_refusals(self):
        for status in (300, 301, 302, 399):
            self.assertEqual(self.make((status, b"moved")).send(self.feed()), run.Reply(status, b"", "redirect"))
        for status in (299, 400, 404):  # only 3xx is a redirect
            self.assertIsNone(self.make((status, b"x")).send(self.feed()).refusal)
        self.assertEqual(self.make((200, b"x" * (g.MAX_BODY + 1))).send(self.feed()), run.Reply(200, b"", "oversize"))
        self.assertIsNone(self.make((200, b"x" * g.MAX_BODY)).send(self.feed()).refusal)  # the cap itself is fine
        self.assertEqual(self.make(TimeoutError("slow")).send(self.feed()),
                         run.Reply(None, b"", "transport-error:TimeoutError"))
        for odd in ((200, "text"), (None, b"")):
            self.assertEqual(self.make(odd).send(self.feed()).refusal, "transport-malformed")

    def test_trouble_backs_the_host_off_and_nothing_more_is_sent_to_it(self):
        for label, answer in (("429", (429, b"")), ("503", (503, b"")), ("500", (500, b"")), ("403", (403, b"")),
                              ("error", ssl.SSLError("bad cert"))):
            with self.subTest(label):
                self.make(answer)
                self.ex.send(self.feed())
                self.assertEqual(self.ex.hosts[HOST], {"last": s.NOW, "until": s.NOW + 1800, "strikes": 1})
                before = (self.ex.pace, self.clock.t, copy.deepcopy(self.ex.hosts))
                with self.assertRaises(run.HostDown):
                    self.ex.send(s.request("feed", at=s.NOW + 8))
                with self.assertRaises(run.HostDown):
                    self.ex.get_page(s.ORIGIN, "/robots.txt")
                self.assertEqual((len(self.calls), self.ex.pace, self.clock.t, self.ex.hosts), (1,) + before)
        for status in (404, 400, 200):  # these are not trouble
            self.make((status, b"{}")).send(self.feed())
            self.assertEqual(self.ex.hosts[HOST]["until"], 0.0)

    def test_back_off_honours_retry_after_doubles_and_is_capped(self):
        for text, wait in (("120", 120), ("0", 60), ("junk", 1800), ("-5", 1800), ("1000000000", 1800),
                           ("Thu, 15 Jan 2027 08:05:00 GMT", 300)):
            self.make((429, b"", {"Retry-After": text}))
            self.ex.send(self.feed())
            self.assertEqual(self.ex.hosts[HOST]["until"], s.NOW + wait, text)
        self.make((503, b""))
        self.ex.send(self.feed())
        self.clock.t, _ = s.NOW + 1800, self.ex.down.clear()  # the first back-off is over, in a later run
        self.ex.send(s.request("feed", at=self.clock.t))
        self.assertEqual((self.ex.hosts[HOST]["strikes"], self.ex.hosts[HOST]["until"]), (2, s.NOW + 1800 + 3600))
        self.ex.hosts[HOST]["strikes"] = 30
        self.ex.down.clear()
        self.clock.t = s.NOW + 10_000
        self.ex.send(s.request("feed", at=self.clock.t))
        self.assertEqual((self.ex.hosts[HOST]["until"], self.ex.hosts[HOST]["strikes"]), (s.NOW + 10_000 + 86400, 10))
        self.clock.t = s.NOW + 200_000
        self.make((200, b"{}"))
        self.ex.hosts[HOST] = {"last": 0.0, "until": 0.0, "strikes": 3}
        self.ex.send(s.request("feed", at=self.clock.t))
        self.assertEqual(self.ex.hosts[HOST]["strikes"], 0)

    def test_retry_after_is_parsed_defensively_and_never_shortens_the_stop(self):
        for text, until in (("9" * 400, 1800), ("1" * 10, 1800), ("0", 60), ("5", 60), ("-1", 1800), ("0x10", 1800),
                            ("1e9", 1800), ("٣", 1800), ("Wed, 01 Jan 2020 00:00:00 GMT", 60), ("Mon, 99 Foo 99999 99:99:99 GMT", 1800),
                            ("Thu, 15 Jan 2027 08:30:00 GMT", 1800), ("999999999", 86400)):
            self.make((429, b"", {"Retry-After": text}), (200, b"{}"))
            self.ex.send(self.feed())
            self.assertEqual(self.ex.hosts[HOST]["until"], s.NOW + until, text)
            self.clock.t = s.NOW + 200_000  # even once every back-off has lapsed, this run stays away
            with self.assertRaises(run.HostDown):
                self.ex.send(s.request("feed", at=self.clock.t))
            self.assertEqual(len(self.calls), 1)
        self.assertEqual(run._retry_after(["x"], 0), None)
        self.assertEqual(run._retry_after("Thu, 15 Jan 2027 08:30:00 GMT", s.NOW), 1800.0)

    def test_a_404_ends_a_back_off(self):
        self.make((404, b""))
        self.ex.hosts[HOST] = {"last": 0.0, "until": s.NOW - 5, "strikes": 3}
        self.ex.send(self.feed())
        self.assertEqual(self.ex.hosts[HOST], {"last": s.NOW, "until": 0.0, "strikes": 0})

    def test_the_send_time_is_saved_before_the_transport_is_called(self):
        saved = []
        self.make()
        self.ex.persist = lambda: saved.append((len(self.calls), self.ex.hosts[HOST]["last"]))
        self.ex.send(self.feed())
        self.assertEqual(saved, [(0, s.NOW), (1, s.NOW)])

    def test_spacing_survives_a_restart_and_honours_crawl_delay(self):
        self.make()
        self.ex.hosts = {HOST: {"last": s.NOW, "until": 0.0, "strikes": 0}}  # a previous run sent just now
        self.ex.send(self.feed())
        self.assertEqual((self.clock.slept, self.ex.hosts[HOST]["last"]), ([8.0], s.NOW + 8))
        self.ex.set_delay(HOST, 20.0)
        self.ex.send(g.plan(self.ex.pace, SERVICE, "portal", now=self.clock.t))
        self.assertEqual((self.clock.slept, self.ex.hosts[HOST]["delay"]), ([8.0, 20.0], 20.0))

    def test_the_guard_runs_after_the_wait_and_before_any_send(self):
        self.make()

        def guard():
            raise run.Stop("kill-switch")
        self.ex.guard = guard
        before = copy.deepcopy(self.ex.hosts)
        with self.assertRaises(run.Stop):
            self.ex.send(g.plan(self.ex.pace, SERVICE, "feed", now=s.NOW + 5))
        self.assertEqual((self.calls, self.clock.slept, self.ex.pace, self.ex.hosts, self.ex.count),
                         ([], [5.0], g.Pace(), before, 0))

    def test_only_the_known_home_pages_and_robots_can_be_fetched_plainly(self):
        self.make()
        for path in ("/robots.txt", "/", "/nicgep/app", "/eprocure/app"):
            self.assertEqual(self.ex.get_page(s.ORIGIN, path).status, 200)
        self.assertEqual(len(self.calls), 4)
        for origin, path in ((s.ORIGIN, "/captcha"), (s.ORIGIN, "/x/rightmenu/"), (s.ORIGIN, "/nicgep/app/x"),
                             (s.ORIGIN, "/nicgep"), ("http://x.example", "/")):
            with self.subTest(path), self.assertRaises(ValueError):
                self.ex.get_page(origin, path)
        self.assertEqual(len(self.calls), 4)

    def test_the_default_transport_is_strict(self):
        opener = run.make_opener()
        kinds = [type(h) for h in opener.handlers]
        self.assertNotIn(urllib.request.HTTPCookieProcessor, kinds)
        self.assertNotIn(urllib.request.ProxyHandler, kinds)  # proxy variables are ignored by default
        self.assertIn(urllib.request.ProxyHandler, [type(h) for h in run.make_opener(True).handlers])
        https = next(h for h in opener.handlers if isinstance(h, urllib.request.HTTPSHandler))
        self.assertTrue(https._context.verify_mode == ssl.CERT_REQUIRED and https._context.check_hostname)
        self.assertIsNone(next(h for h in opener.handlers if isinstance(h, run._NoRedirect)).redirect_request(
            None, None, 301, "", {}, "https://elsewhere.example/"))
        fake = MagicMock()
        response = fake.open.return_value.__enter__.return_value
        response.status, response.headers = 200, {"Retry-After": "7"}
        response.read1.side_effect = [b"ok", b""]
        self.assertEqual(run.default_transport("GET", s.ORIGIN + "/", (("Accept", "*/*"),), None, 12.0, opener=fake),
                         (200, b"ok", {"Retry-After": "7"}))
        (sent,), kwargs = fake.open.call_args
        self.assertEqual((kwargs, sent.full_url, sent.get_method()), ({"timeout": 12.0}, s.ORIGIN + "/", "GET"))
        self.assertTrue(sent.get_header("User-agent").startswith("contract-l03/"))
        self.assertNotIn("@", sent.get_header("User-agent"))
        err = urllib.error.HTTPError(s.ORIGIN, 302, "Found", {}, None)
        err.read1 = MagicMock(side_effect=[b"moved", b""])
        fake.open.side_effect = err
        self.assertEqual(run.default_transport("GET", s.ORIGIN + "/", (), None, opener=fake), (302, b"moved", {}))

    def test_reading_is_capped_and_a_trickling_body_is_cut_off(self):
        fake, endless, calls = MagicMock(), MagicMock(), []

        def read1(n):
            calls.append(n)
            if len(calls) > g.MAX_BODY // 65536 + 3:
                raise AssertionError("read past the cap")  # a bounded failure, not an endless loop
            return b"x" * n
        endless.read1.side_effect = read1
        fake.open.return_value.__enter__.return_value = endless
        started = time.perf_counter()
        status, body, _ = run.default_transport("GET", s.ORIGIN + "/", (), None, opener=fake)
        self.assertEqual((len(body), len(calls) <= g.MAX_BODY // 65536 + 2), (g.MAX_BODY + 1, True))
        self.assertLess(time.perf_counter() - started, 10)
        now = iter(range(0, 1000, 10))  # every look at the clock costs 10 s
        trickle = MagicMock()
        trickle.read.side_effect = AssertionError("read() would block on a trickle")
        trickle.read1.return_value = b"x"
        fake.open.return_value.__enter__.return_value = trickle
        with self.assertRaises(TimeoutError):
            run.default_transport("GET", s.ORIGIN + "/", (), None, 30.0, opener=fake, mono=lambda: next(now))
        self.assertLess(trickle.read1.call_count, 10)

    def test_a_server_that_trickles_its_headers_is_cut_off_within_the_deadline(self):
        release, fake = threading.Event(), MagicMock()
        fake.open.side_effect = lambda *args, **kwargs: release.wait(20)  # open() never returns: headers trickle
        started = time.perf_counter()
        try:
            with self.assertRaises(TimeoutError):
                run.default_transport("GET", s.ORIGIN + "/", (), None, 0.3, opener=fake)
            self.assertLess(time.perf_counter() - started, 3)
        finally:
            release.set()
        # and through the executor it is a transport error that backs the host off
        ex = run.Executor(lambda *a: run.default_transport(*a[:4], 0.2, opener=fake), self.make().clock, self.clock.sleep, self.clock)
        release.clear()
        try:
            reply = ex.send(self.feed())
        finally:
            release.set()
        self.assertEqual(reply.refusal, "transport-error:TimeoutError")
        self.assertEqual(ex.hosts[HOST]["strikes"], 1)

    def test_the_deadline_closes_the_open_response_exactly_once(self):
        release, closed = threading.Event(), []

        class Stalled:  # headers arrived, then the body stalls
            status, headers = 200, {}

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def read1(self, n):
                release.wait(20)
                return b""

            def close(self):
                closed.append(1)
        fake = MagicMock()
        fake.open.return_value = Stalled()
        try:
            with self.assertRaises(TimeoutError):
                run.default_transport("GET", s.ORIGIN + "/", (), None, 0.2, opener=fake)
            self.assertEqual(closed, [1])
            ex = run.Executor(lambda *a: run.default_transport(*a[:4], 0.2, opener=fake), self.make().clock,
                              self.clock.sleep, self.clock)
            self.assertEqual(ex.send(self.feed()).refusal, "transport-error:TimeoutError")
            self.assertEqual((closed, ex.hosts[HOST]["strikes"]), ([1, 1], 1))
            with self.assertRaises(run.HostDown):
                ex.send(s.request("feed", at=self.clock.t + 8))
        finally:
            release.set()

    def test_a_contact_goes_into_the_user_agent_only_when_given(self):
        fake = MagicMock()
        fake.open.return_value.__enter__.return_value.read1.return_value = b""
        run.default_transport("GET", s.ORIGIN + "/", (), None, opener=fake, agent="contract-l03/1 (+ops)")
        self.assertEqual(fake.open.call_args[0][0].get_header("User-agent"), "contract-l03/1 (+ops)")

    def test_network_tripwire_is_active(self):
        with self.assertRaises(AssertionError):
            socket.getaddrinfo("demo-tenders.example", 443)
        with self.assertRaises(AssertionError):  # even the real transport cannot get out
            run.Executor().get_page(s.ORIGIN, "/")
