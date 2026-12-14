import socket
from unittest import TestCase

from _b02_2_support import ob, cap, at

URL = "https://a.example/t/1"


class GroupCheckTests(TestCase):
    def test_tripwire_fires_on_socket_connect(self):
        with self.assertRaises(AssertionError):
            socket.create_connection(("127.0.0.1", 9))
        with self.assertRaises(AssertionError):
            socket.getaddrinfo("example.com", 443)
        probe = socket.socket()
        try:
            for attempt in (lambda: probe.connect(("127.0.0.1", 9)),
                            lambda: probe.connect_ex(("127.0.0.1", 9)),
                            lambda: probe.sendto(b"x", ("127.0.0.1", 9))):
                with self.assertRaises(AssertionError):
                    attempt()
        finally:
            probe.close()

    def test_partial_response_cannot_replace_complete_earlier_observation(self):
        led = ob.ObservationLedger()
        full = led.ingest(cap(b"<p>all rows</p>", etag='"v1"'), 200,
                          publisher_time="2026-12-01T04:30:00Z", permission="link_only")
        later = dict(etag='"v2"', **at("2026-12-12"))
        for partial in (cap(b"<p>all", content_length=15, **later),
                        cap(b"<p>all", truncated=True, **later),
                        cap(b"<p>all", verified=False, completeness_marker="</p>", **later),
                        cap(b"<p>all", verified=False, **later),            # no signal at all
                        cap(b"", content_length=0, **later)):                # empty 200
            result = led.ingest(partial, 200, publisher_time="2026-12-01T04:30:00Z", permission="none")
            self.assertIn(result["status"], ("partial", "unverified"))
            self.assertEqual(led.last_complete[("src-a", URL)], full["key"])
            self.assertEqual(led.validators_for("src-a", URL), dict(etag='"v1"'))
        self.assertEqual(led.observations[full["key"]]["status"], "complete")
        before = led.dump()
        self.assertTrue(led.ingest(cap(b"<p>all rows</p>", etag='"v1"'), 200,
                                   publisher_time="2026-12-01T04:30:00Z", permission="link_only")["replayed"])
        self.assertEqual(led.dump(), before)

    def test_pointer_follows_newest_complete_including_a_b_a(self):
        led = ob.ObservationLedger()
        A = lambda **kw: cap(b"<p>A</p>", etag='"A"', **kw)
        B = lambda **kw: cap(b"<p>B</p>", etag='"B"', **kw)
        led.ingest(A(**at("2026-12-10", "06:00:00")), 200, permission="none")
        led.ingest(B(**at("2026-12-10", "07:00:00")), 200, permission="none")
        self.assertEqual(led.validators_for("src-a", URL), dict(etag='"B"'))
        led.ingest(A(**at("2026-12-10", "08:00:00")), 200, permission="none")          # same-day replay of A, newer
        self.assertEqual(led.validators_for("src-a", URL), dict(etag='"A"'))
        self.assertEqual(len(led.observations), 2)
        led.ingest(B(**at("2026-12-10", "07:30:00")), 200, permission="none")          # older than pointer: ignored
        self.assertEqual(led.validators_for("src-a", URL), dict(etag='"A"'))
        led.ingest(cap(b"<p>old</p>", etag='"O"', **at("2026-12-01")), 200, permission="none")   # older observation
        self.assertEqual(led.validators_for("src-a", URL), dict(etag='"A"'))
        led.ingest(B(**at("2026-12-11")), 200, permission="none")
        self.assertEqual(led.validators_for("src-a", URL), dict(etag='"B"'))
