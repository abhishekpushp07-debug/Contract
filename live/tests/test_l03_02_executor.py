"""L03.02 HTTP executor: only allowlisted, planned requests are sent, never early, and every
reply is bounded; the default transport is strict about redirects, cookies, TLS and size."""
import socket
import ssl
import urllib.error
import urllib.request
from unittest.mock import MagicMock

import _l03_support as s
from live import gepnic as g
from live import gepnic_run as run


def reply(status=200, body=b"{}"):
    return lambda *args: (status, body)


class Executor(s.Offline):
    def setUp(self):
        super().setUp()
        self.clock, self.calls = s.Clock(), []

        def transport(*args):
            self.calls.append(args)
            return 200, b'{"ok":1}'
        self.ex = run.Executor(transport, self.clock, self.clock.sleep)

    def test_a_planned_request_waits_for_its_time_then_is_recorded(self):
        service = g.Service(s.ORIGIN, s.SERVICE)
        first = g.plan(self.ex.pace, service, "feed", now=s.NOW + 5)
        self.assertEqual(self.ex.send(first), run.Reply(200, b'{"ok":1}', None))
        self.assertEqual((self.clock.slept, self.ex.pace.sent), ([5.0], ((first, s.NOW + 5),)))
        self.assertEqual(self.calls, [("POST", first.url, first.headers, first.body)])
        second = g.plan(self.ex.pace, service, "portal", now=s.NOW)  # planned 8 s after the first
        self.assertEqual(second.not_before, s.NOW + 13)
        self.ex.send(second)
        self.assertEqual((self.clock.t, self.ex.pace.sent[1]), (s.NOW + 13, (second, s.NOW + 13)))

    def test_tampered_or_unplanned_requests_are_refused_without_a_send(self):
        service = g.Service(s.ORIGIN, s.SERVICE)
        good = g.plan(self.ex.pace, service, "feed", now=s.NOW)
        self.ex.send(good)
        before = (self.ex.pace, self.clock.t, len(self.calls), dict(self.ex.last))
        forged = g.plan(self.ex.pace, service, "portal", now=s.NOW + 100)
        object.__setattr__(forged, "name", "nggepnic_home_service/captcha")
        early = s.request("portal", at=s.NOW + 3)  # closer than 8 s to the last send
        far = s.request("portal", at=s.NOW + 10_000)
        for label, bad, reason in (("forged", forged, "not-allowed"), ("not a request", {"url": "x"}, "not-allowed"),
                                   ("early", early, "unplanned"), ("far ahead", far, "unplanned")):
            with self.subTest(label):
                self.assertEqual(self.ex.send(bad), run.Reply(None, b"", reason))
        self.assertEqual((self.ex.pace, self.clock.t, len(self.calls), self.ex.last), before)

    def test_a_replayed_request_is_not_sent_twice(self):
        good = g.plan(self.ex.pace, g.Service(s.ORIGIN, s.SERVICE), "feed", now=s.NOW)
        self.ex.send(good)
        self.assertEqual(self.ex.send(good).refusal, "unplanned")
        self.assertEqual(len(self.calls), 1)

    def test_replies_are_bounded_and_failures_become_refusals(self):
        cases = {"redirect": (301, b"moved"), "oversize": (200, b"x" * (g.MAX_BODY + 1))}
        for refusal, answer in cases.items():
            ex = run.Executor(reply(*answer), self.clock, self.clock.sleep)
            got = ex.send(s.request("feed", at=self.clock.t))
            self.assertEqual((got.refusal, got.body), (refusal, b""))
        exact = run.Executor(reply(200, b"x" * g.MAX_BODY), self.clock, self.clock.sleep)
        self.assertEqual(exact.send(s.request("feed", at=self.clock.t)).refusal, None)  # the cap itself is fine

        def boom(*args):
            raise TimeoutError("slow")
        got = run.Executor(boom, self.clock, self.clock.sleep).send(s.request("feed", at=self.clock.t))
        self.assertEqual(got, run.Reply(None, b"", "transport-error:TimeoutError"))
        self.assertEqual(run.Executor(reply(200, "text"), self.clock, self.clock.sleep).send(
            s.request("feed", at=self.clock.t)).refusal, "transport-malformed")

    def test_only_the_home_page_and_robots_can_be_fetched_plainly(self):
        self.assertEqual(self.ex.get_page(s.ORIGIN, "/robots.txt").status, 200)
        self.assertEqual(self.clock.slept, [])
        self.ex.get_page(s.ORIGIN, "/")
        self.assertEqual(self.clock.slept, [8.0])  # spacing holds for plain fetches too
        for origin, path in ((s.ORIGIN, "/captcha"), (s.ORIGIN, "/x/rightmenu/"), ("http://x.example", "/")):
            with self.subTest(path), self.assertRaises(ValueError):
                self.ex.get_page(origin, path)
        self.assertEqual(len(self.calls), 2)

    def test_the_default_transport_is_strict(self):
        opener = run.make_opener()
        kinds = [type(h) for h in opener.handlers]
        self.assertNotIn(urllib.request.HTTPCookieProcessor, kinds)
        https = next(h for h in opener.handlers if isinstance(h, urllib.request.HTTPSHandler))
        self.assertTrue(https._context.verify_mode == ssl.CERT_REQUIRED and https._context.check_hostname)
        self.assertIsNone(next(h for h in opener.handlers if isinstance(h, run._NoRedirect)).redirect_request(
            None, None, 301, "", {}, "https://elsewhere.example/"))
        fake = MagicMock()
        fake.open.return_value.__enter__.return_value = MagicMock(status=200, read=MagicMock(return_value=b"ok"))
        self.assertEqual(run.default_transport("GET", s.ORIGIN + "/", (("Accept", "*/*"),), None, fake), (200, b"ok"))
        (sent,), kwargs = fake.open.call_args
        self.assertEqual((kwargs, sent.full_url, sent.get_method()), ({"timeout": 30.0}, s.ORIGIN + "/", "GET"))
        fake.open.return_value.__enter__.return_value.read.assert_called_once_with(g.MAX_BODY + 1)
        err = urllib.error.HTTPError(s.ORIGIN, 302, "Found", {}, None)
        err.read = lambda n: b"moved"
        fake.open.side_effect = err
        self.assertEqual(run.default_transport("GET", s.ORIGIN + "/", (), None, fake), (302, b"moved"))

    def test_network_tripwire_is_active(self):
        with self.assertRaises(AssertionError):
            socket.getaddrinfo("demo-tenders.example", 443)
        with self.assertRaises(AssertionError):  # even the real transport cannot get out
            run.Executor().get_page(s.ORIGIN, "/")
