import json
from unittest import TestCase
from unittest.mock import patch

from _b02_2_support import ob, cap, at


class DigestTests(TestCase):
    BODY = b'{"id": "T-1", "value": 5}'

    def test_fixed_digest(self):
        self.assertEqual(ob.response_digest(cap(b"abc")),
                         "sha256:ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad")

    def test_same_digest_whatever_the_parser_reads(self):
        a = cap(self.BODY)
        b = cap(self.BODY, source_key="src-b", url="https://b.example/x", **at("2026-12-13"))
        digest = ob.response_digest(a)
        parsers = (lambda raw: json.loads(raw)["id"], lambda raw: raw.decode().count("value"), lambda raw: None)
        seen, read = [], []
        for capture in (a, b):
            for p in parsers:
                with patch("json.loads", side_effect=AssertionError):
                    seen.append(ob.response_digest(capture))   # no parser runs before hashing
                read.append(p(ob.decode_body(capture)))
        self.assertEqual(set(seen), {digest})
        self.assertEqual(read[:3], ["T-1", 1, None])           # parsers do disagree on fields

    def test_digest_taken_before_other_checks(self):
        led = ob.ObservationLedger()
        r = led.ingest(cap(self.BODY, truncated=True), 500, permission="none")     # partial, still has its own digest
        self.assertEqual(r["digest"], ob.response_digest(cap(self.BODY)))

    def test_different_bytes_differ(self):
        self.assertNotEqual(ob.response_digest(cap(self.BODY)), ob.response_digest(cap(self.BODY + b" ")))

    def test_mutations_rejected_with_no_state_change(self):
        led = ob.ObservationLedger()
        led.ingest(cap(b"seed"), 200, permission="none")
        before = led.dump()
        good = cap(self.BODY)["body_b64"]
        for bad in (cap(self.BODY, sha256="0" * 64), cap(self.BODY, body_b64="!!notbase64"),
                    cap(self.BODY, body_b64=good.rstrip("=") + "\n"),
                    cap(self.BODY, body_b64="QUJDRB=="),      # decodes, but not canonical base64
                    cap(self.BODY, sha256=ob.checksum(self.BODY).upper())):
            with self.subTest(), self.assertRaises(ValueError):
                led.ingest(bad, 200, permission="none")
        self.assertEqual(led.dump(), before)
        ok = cap(self.BODY, sha256=ob.checksum(self.BODY))
        self.assertEqual(ob.response_digest(ok), "sha256:" + ob.checksum(self.BODY))

    def test_replay_full_dump_equal(self):
        led = ob.ObservationLedger()
        r1 = led.ingest(cap(self.BODY), 200, permission="none")
        before = led.dump()
        r2 = led.ingest(cap(self.BODY), 200, permission="none")
        self.assertEqual(led.dump(), before)
        self.assertEqual((r1["digest"], len(led.observations)), (r2["digest"], 1))
