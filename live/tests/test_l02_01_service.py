"""L02.01 Find the portal's public service path."""
from hashlib import sha256
import socket

import _l02_support as s
from live import gepnic as g


def discover(body, origin=s.ORIGIN):
    return g.discover(body, origin=origin, source_key=s.SOURCE_KEY, tenant=s.TENANT)


SOCKET = socket.socket
BASE = "https://etenders.demo.example/nggepnic_home_service/"
STATE = ('{"service demo https://etenders.demo.example/nggepnic_home_service/":'
         '{"name":"nggepnic_home_service","origin":"https://etenders.demo.example",'
         '"source_key":"gepnic:demo"}}').encode()


class ServicePath(s.Offline):
    def test_fixed_home_page_gives_exact_service_and_state(self):
        found = discover(s.HOME)
        self.assertEqual(found, g.Discovery(g.Service(s.ORIGIN, s.SERVICE), (), s.SOURCE_KEY,
                                            s.TENANT, s.ORIGIN, sha256(s.HOME).hexdigest()))
        self.assertEqual(found.service.base, BASE)
        self.assertEqual(g.commit(g.EMPTY, found), STATE)
        request = g.plan(g.Pace(), found.service, "portal", now=0.0)
        self.assertEqual(request.url, BASE + "home/get-home-page-content-by-portal-url")
        self.assertEqual(dict(request.headers)["Referer"], s.ORIGIN + "/")

    def test_malformed_name_yields_no_service_no_requests_and_no_write(self):
        state = g.commit(g.EMPTY, discover(s.HOME))
        found = discover(s.home_page("../nicgep/"))
        self.assertEqual((found.service, found.reasons), (None, ("malformed-service-name",)))
        for endpoint in g.ENDPOINTS:
            self.assertIsNone(g.plan(g.Pace(), found.service, endpoint, now=0.0))
        self.assertEqual(g.commit(state, found), state)
        self.assertEqual(g.commit(g.EMPTY, found), g.EMPTY)

    def test_replay_of_the_same_home_page_writes_nothing_new(self):
        first = g.commit(g.EMPTY, discover(s.HOME))
        again = g.commit(first, discover(s.HOME))
        self.assertEqual(again, first)
        self.assertEqual(len(g.json.loads(again)), 1)

    def test_every_malformed_or_foreign_name_is_refused(self):
        for name in ("../nicgep/", "..", "a..b/", "https://evil.example/svc/", "//evil.example/",
                     "svc/inner/", "svc//", "/svc/", "", "/", "x" * 61, "svc name/", "svc%2F../",
                     "svc/?x", "ѕvc/", "svc\\/", "svc\t/", "svc:8080/", "svc.", "javascript:x"):
            with self.subTest(name=name):
                found = discover(s.home_page(name))
                self.assertIsNone(found.service)
                self.assertEqual(found.reasons, ("malformed-service-name",))

    def test_absent_ambiguous_or_reassigned_names_are_refused(self):
        cases = {
            s.EXPIRED: "no-service-name",
            s.home_page("svc/").replace(b'"svc/"', b"'svc/'"): "no-service-name",
            s.home_page("svc/", "other/"): "ambiguous-service-name",
            s.home_page("svc/", extra='<script>warName = "other/";</script>'): "ambiguous-service-name",
            s.home_page("svc/", extra='<script>warName += "x/";</script>'): "ambiguous-service-name",
            s.home_page("svc/", extra="<script>window.warName = evil;</script>"): "ambiguous-service-name",
            s.home_page("svc/", extra="<script>let warName = 'x/';</script>"): "ambiguous-service-name",
            s.home_page("svc/") + b"\xff": "not-utf8",
            s.home_page("svc/") + b" " * g.MAX_BODY: "body-too-large",
        }
        for body, reason in cases.items():
            with self.subTest(reason=reason, tail=body[-40:]):
                found = discover(body)
                self.assertEqual((found.service, found.reasons), (None, (reason,)))

    def test_base_is_always_origin_slash_name_slash(self):
        for origin in ("https://etenders.demo.example", "https://a-b.c1.example", "https://x.example"):
            for literal, name in (("svc/", "svc"), ("svc", "svc"), ("A_b-9/", "A_b-9")):
                with self.subTest(origin=origin, literal=literal):
                    service = discover(s.home_page(literal), origin).service
                    self.assertEqual(service, g.Service(origin, name))
                    self.assertEqual(service.base, origin + "/" + name + "/")
                    for endpoint, (_, path, _) in g.ENDPOINTS.items():
                        url = g.plan(g.Pace(), service, endpoint, now=0.0, **(
                            {"workItemId": "Zx9_demoWorkItem01"} if endpoint == "detail" else
                            {"org": "Demo Water Board"} if endpoint == "orgwise" else {})).url
                        self.assertEqual(url, service.base + path)

    def test_only_canonical_https_origins_are_accepted(self):
        for origin in ("http://etenders.demo.example", "https://etenders.demo.example/",
                       "https://etenders.demo.example:8443", "https://user@etenders.demo.example",
                       "https://10.0.0.1", "https://ETENDERS.demo.example", "https://localhost",
                       "https://etenders.demo.example/nicgep", "https://-x.example", " https://x.example"):
            with self.subTest(origin=origin), self.assertRaises(ValueError):
                discover(s.HOME, origin)
        for key in ("", "Demo", "a" * 81, "de mo", None):
            with self.subTest(key=key), self.assertRaises(ValueError):
                g.discover(s.HOME, origin=s.ORIGIN, source_key=key, tenant=s.TENANT)

    def test_portal_content_must_name_this_origin(self):
        found = discover(s.HOME)
        request = g.plan(g.Pace(), found.service, "portal", now=0.0)
        self.assertEqual(g.confirm(found, request, 200, s.portal_content()).code, "demo")
        for status, body, reason in (
                (200, s.portal_content("https://other.demo.example/"), "portal-url-mismatch"),
                (200, s.portal_content(s.ORIGIN), "portal-url-mismatch"),
                (200, s.portal_content(code="DEMO"), "portal-code-invalid"),
                (500, s.portal_content(), "http-status-500"),
                (200, b"", "empty-body"),
                (200, b'{"portalUrl":"x","portalUrl":"https://etenders.demo.example/"}',
                 "json-duplicate-key")):
            with self.subTest(reason=reason):
                refused = g.confirm(found, request, status, body)
                self.assertEqual((refused.service, refused.reasons), (None, (reason,)))
                self.assertIsNone(g.plan(g.Pace(), refused.service, "feed", now=0.0))
        other = g.Request("portal", "https://other.demo.example", s.SERVICE)
        with self.assertRaises(ValueError):
            g.confirm(found, other, 200, s.portal_content())

    def test_network_tripwire_is_active_and_constructor_untouched(self):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            for step in (lambda: sock.connect(("192.0.2.1", 443)), lambda: sock.connect_ex(("192.0.2.1", 443)),
                         lambda: sock.sendto(b"x", ("192.0.2.1", 9))):
                with self.assertRaises(AssertionError):
                    step()
        for step in (lambda: socket.create_connection(("etenders.demo.example", 443)),
                     lambda: socket.getaddrinfo("etenders.demo.example", 443)):
            with self.assertRaises(AssertionError):
                step()
        self.assertIs(socket.socket, SOCKET)
