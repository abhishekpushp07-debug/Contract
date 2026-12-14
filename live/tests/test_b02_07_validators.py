from unittest import TestCase

from _b02_2_support import ob, cap, at

URL = "https://a.example/t/1"
LM = "Thu, 10 Dec 2026 05:00:00 GMT"


class ValidatorTests(TestCase):
    def test_complete_then_partial_new_etag_cannot_supersede(self):
        led = ob.ObservationLedger()
        full = led.ingest(cap(b"<html>full body</html>", etag='"v1"', last_modified=LM), 200, permission="none")
        self.assertEqual(full["status"], "complete")
        partial = led.ingest(cap(b"<html>full", etag='"v2"', content_length=22, **at("2026-12-11")), 200, permission="none")
        self.assertEqual((partial["status"], partial["reasons"]), ("partial", ["content_length_mismatch"]))
        self.assertEqual(led.observations[partial["key"]]["status"], "partial")   # recorded, visible
        self.assertEqual(led.last_complete[("src-a", URL)], full["key"])
        self.assertEqual(led.validators_for("src-a", URL), dict(etag='"v1"', last_modified=LM))

    def test_cut_short_body_without_any_signal_is_not_complete(self):
        led = ob.ObservationLedger()
        full = led.ingest(cap(b"<html>full body</html>", etag='"v1"'), 200, permission="none")
        cut = led.ingest(cap(b"<html>full", verified=False, etag='"v2"', **at("2026-12-11")), 200, permission="none")
        self.assertEqual((cut["status"], cut["reasons"]), ("unverified", ["no_length_or_marker"]))
        self.assertEqual(led.last_complete[("src-a", URL)], full["key"])
        self.assertEqual(led.validators_for("src-a", URL), dict(etag='"v1"'))

    def test_empty_200_never_replaces_a_full_page(self):
        led = ob.ObservationLedger()
        full = led.ingest(cap(), 200, permission="none")
        empty = led.ingest(cap(b"", content_length=0, **at("2026-12-11")), 200, permission="none")
        self.assertEqual((empty["status"], "empty_body" in empty["reasons"]), ("partial", True))
        self.assertEqual(led.last_complete[("src-a", URL)], full["key"])

    def test_truncated_flag_is_required_bool(self):
        led = ob.ObservationLedger()
        before = led.dump()
        missing = cap()
        del missing["truncated"]
        for bad in (missing, cap(truncated=None), cap(truncated=0), cap(truncated="no")):
            with self.assertRaises(ValueError):
                led.ingest(bad, 200, permission="none")
        self.assertEqual(led.dump(), before)

    def test_every_partial_signal(self):
        body = b"<html>x</html>"
        cases = {"content_length_mismatch": dict(content_length=99), "truncated": dict(truncated=True),
                 "missing_completeness_marker": dict(completeness_marker="</end>")}
        for reason, extra in cases.items():
            with self.subTest(reason=reason):
                self.assertEqual(ob.completeness(cap(body, **extra), body, 200), ("partial", [reason]))
        self.assertEqual(ob.completeness(cap(body, completeness_marker="</html>"), body, 200), ("complete", []))
        self.assertEqual(ob.completeness(cap(body, verified=False), body, 200)[0], "unverified")
        self.assertEqual(ob.completeness(cap(body), body, 206)[0], "partial")

    def test_marker_must_end_the_body_not_merely_occur(self):
        body = b"<p>a</p> then the page was cut"
        self.assertEqual(ob.completeness(cap(body, verified=False, completeness_marker="</p>"), body, 200)[0],
                         "partial")
        led = ob.ObservationLedger()
        r = led.ingest(cap(body, verified=False, completeness_marker="</p>"), 200, permission="none")
        self.assertEqual(r["status"], "partial")
        self.assertEqual(led.last_complete, {})

    def test_length_is_compared_to_the_decoded_body(self):
        body = b"<html>decoded</html>"
        c = cap(body, content_length=len(body), content_encoding="gzip", wire_length=7)
        self.assertEqual(ob.completeness(c, body, 200)[0], "complete")
        led = ob.ObservationLedger()
        r = led.ingest(c, 200, permission="none")
        self.assertEqual((r["content_encoding"], r["wire_length"]), ("gzip", 7))
        for extra in (dict(wire_length=-1), dict(content_encoding=""), dict(content_encoding=3)):
            with self.assertRaises(ValueError):
                led.ingest(cap(body, **extra), 200, permission="none")

    def test_304_refers_to_pointer_and_stores_no_body(self):
        led = ob.ObservationLedger()
        none = led.ingest(cap(b"", verified=False, **at("2026-12-09")), 304, permission="none")
        self.assertEqual(none["status"], "unverified")
        full = led.ingest(cap(), 200, permission="none")
        r = led.ingest(cap(b"", verified=False, **at("2026-12-11")), 304, permission="retain")
        self.assertEqual((r["status"], r["refers_to"], r["evidence"]), ("not_modified", full["key"], None))
        self.assertEqual(led.last_complete[("src-a", URL)], full["key"])

    def test_304_with_body_or_truncated_is_partial(self):
        led = ob.ObservationLedger()
        full = led.ingest(cap(), 200, permission="none")
        body = led.ingest(cap(b"surprise", verified=False, **at("2026-12-11")), 304, permission="none")
        cut = led.ingest(cap(b"", verified=False, truncated=True, **at("2026-12-12")), 304, permission="none")
        self.assertEqual((body["status"], body["reasons"]), ("partial", ["unexpected_304_body"]))
        self.assertEqual((cut["status"], cut["reasons"]), ("partial", ["truncated"]))
        self.assertEqual(led.last_complete[("src-a", URL)], full["key"])

    def test_non_pointer_statuses_leave_identity_and_clocks_alone(self):
        led = ob.ObservationLedger()
        for body, status, kw in ((b"a", 404, dict(verified=False)), (b"b", 200, dict(truncated=True)),
                                 (b"c", 200, dict(verified=False))):
            led.ingest(cap(body, **kw), status, permission="none", publication_chain=[ob.publication_id("o", "https://o.example/")])
        self.assertEqual((led.documents, led.parents, led.last_complete), ({}, {}, {}))
        self.assertEqual(len(led.observations), 3)

    def test_too_large_is_recorded_not_raised(self):
        led = ob.ObservationLedger()
        full = led.ingest(cap(), 200, permission="none")
        big = b"x" * (ob.MAX_BODY + 1)
        r = led.ingest(cap(big, **at("2026-12-11")), 200, permission="retain")
        self.assertEqual((r["status"], r["reasons"], r["evidence"]), ("too_large", ["too_large"], None))
        self.assertEqual(r["digest"], ob.response_digest(cap(big)))
        self.assertEqual(led.last_complete[("src-a", URL)], full["key"])

    def test_malformed_or_unlisted_validators_rejected_without_state_change(self):
        led = ob.ObservationLedger()
        led.ingest(cap(etag='"v1"'), 200, permission="none")
        before = led.dump()
        for extra in (dict(etag="v2"), dict(etag='"a\nb"'), dict(last_modified="yesterday"),
                      dict(last_modified="Thu, 10 Dec 2026 05:00:00 +0530"), dict(content_md5="x")):
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                led.ingest(cap(b"<html>n</html>", **extra), 200, permission="none")
        self.assertEqual(led.dump(), before)

    def test_replay(self):
        led = ob.ObservationLedger()
        a = led.ingest(cap(etag='"v1"'), 200, permission="none")
        state = led.dump()
        b = led.ingest(cap(etag='"v1"'), 200, permission="none")
        self.assertEqual(led.dump(), state)
        self.assertTrue(b["replayed"] and a["key"] == b["key"])
        p1 = led.ingest(cap(truncated=True), 200, permission="none")
        state = led.dump()
        p2 = led.ingest(cap(truncated=True), 200, permission="none")
        self.assertEqual(led.dump(), state)
        self.assertEqual(p1["key"], p2["key"])
