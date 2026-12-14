import json
from unittest import TestCase

from _b02_2_support import ob, cap, at

SECRET = b"CONFIDENTIAL BOQ TEXT"
B64 = cap(SECRET)["body_b64"]


def _clean(testcase, led):
    dumped = json.dumps(led.dump())
    testcase.assertNotIn(B64, dumped)
    testcase.assertNotIn("CONFIDENTIAL", dumped)


class RetentionTests(TestCase):
    def test_link_only_keeps_citation_not_bytes_or_text(self):
        led = ob.ObservationLedger()
        r = led.ingest(cap(SECRET), 200, permission="link_only", extracted_text="CONFIDENTIAL BOQ TEXT")
        self.assertEqual(r["evidence"]["citation"],
                         dict(source_key="src-a", url="https://a.example/t/1", mime="text/html",
                              digest=r["digest"], observed_at="2026-12-10T06:00:00Z"))
        self.assertIsNone(r["evidence"]["body_b64"])
        self.assertIsNone(r["evidence"]["extracted_text"])
        _clean(self, led)

    def test_retain_keeps_and_none_keeps_nothing(self):
        led = ob.ObservationLedger()
        r = led.ingest(cap(SECRET), 200, permission="retain", extracted_text="text")
        self.assertEqual((r["evidence"]["body_b64"], r["evidence"]["extracted_text"]), (B64, "text"))
        r2 = led.ingest(cap(b"other"), 200, permission="none", extracted_text="text")
        self.assertIsNone(r2["evidence"])
        self.assertNotIn(cap(b"other")["body_b64"], json.dumps(led.dump()))

    def test_replay_under_narrower_permission_revokes_stored_evidence(self):
        for narrower, citation in (("link_only", True), ("none", False)):
            led = ob.ObservationLedger()
            led.ingest(cap(SECRET), 200, permission="retain", extracted_text="CONFIDENTIAL BOQ TEXT")
            r = led.ingest(cap(SECRET), 200, permission=narrower, extracted_text="CONFIDENTIAL BOQ TEXT")
            with self.subTest(narrower=narrower):
                _clean(self, led)
                self.assertEqual(len(led.observations), 1)
                self.assertEqual(r["evidence"] is not None, citation)
                self.assertEqual(json.dumps(r).count("CONFIDENTIAL"), 0)
        # replay never widens: link_only stays link_only
        led = ob.ObservationLedger()
        led.ingest(cap(SECRET), 200, permission="link_only")
        r = led.ingest(cap(SECRET), 200, permission="retain", extracted_text="CONFIDENTIAL BOQ TEXT")
        self.assertIsNone(r["evidence"]["body_b64"])
        _clean(self, led)

    def test_unknown_permission_text_or_unsafe_url_rejected_no_state_change(self):
        led = ob.ObservationLedger()
        led.ingest(cap(b"seed"), 200, permission="none")
        before = led.dump()
        huge = "x" * (ob.MAX_TEXT + 1)
        for kw in (dict(permission="LINK_ONLY"), dict(permission="public"), dict(permission=True),
                   dict(permission="retain", extracted_text=5), dict(permission="none", extracted_text=huge),
                   dict(permission="link_only", extracted_text="\ud800")):
            with self.subTest(kw=kw), self.assertRaises(ValueError):
                led.ingest(cap(SECRET), 200, **dict(dict(permission="none"), **kw))
        for url in ("https://user:pw@a.example/x", "https://user@a.example/x", "ftp://a.example/x",
                    "https://a.example/x?token=abc", "https://a.example/x?X-Amz-Signature=1",
                    "https://a.example/x?X-Goog-Credential=1", "https://a.example/x?Api_Key=1",
                    "https://a.example/x;secret=1"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                led.ingest(cap(SECRET, url=url), 200, permission="link_only")
        for mime in ("", None, "t" * 300, "text/\x00html"):
            for perm in ("none", "link_only"):
                with self.subTest(mime=mime), self.assertRaises(ValueError):
                    led.ingest(cap(SECRET, mime=mime), 200, permission=perm)
        self.assertEqual(led.dump(), before)
        led.ingest(cap(SECRET), 200, permission="retain", extracted_text="é" * 1000)

    def test_revocation_sweeps_every_record_of_the_document(self):
        led = ob.ObservationLedger()
        for day in ("2026-12-10", "2026-12-11"):
            led.ingest(cap(SECRET, **at(day)), 200, permission="retain", extracted_text="CONFIDENTIAL BOQ TEXT")
        led.ingest(cap(b"<p>truncated", verified=False, truncated=True, **at("2026-12-11", "07:00:00")), 200,
                   permission="retain", extracted_text="CONFIDENTIAL BOQ TEXT")
        self.assertIn("CONFIDENTIAL", json.dumps(led.dump()))
        led.ingest(cap(b"<html>new</html>", **at("2026-12-12")), 200, permission="link_only")
        _clean(self, led)
        self.assertEqual(len(led.observations), 4)
        other = ob.ObservationLedger()          # another document is not swept
        other.ingest(cap(SECRET, source_key="s2", url="https://b.example/x"), 200, permission="retain")
        other.ingest(cap(b"z", source_key="s3", url="https://c.example/x"), 200, permission="none")
        self.assertIn(B64, json.dumps(other.dump()))

    def test_permission_is_required(self):
        led = ob.ObservationLedger()
        led.ingest(cap(SECRET), 200, permission="retain")
        before = led.dump()
        with self.assertRaises(ValueError):
            led.ingest(cap(SECRET), 200)
        self.assertEqual(led.dump(), before)
