from hashlib import sha256
import json
import unittest

from validators import ValidatorStore


A = "2026-04-01T00:00:00Z"
B = "2026-04-01T01:00:00Z"
C = "2026-04-01T02:00:00Z"
MODIFIED = "Tue, 31 Mar 2026 17:00:00 GMT"
URL = "https://bids.example/notice"
TARGET = dict(source_key="tenant-1", url=URL)
RULE = dict(TARGET, recheck=True, retain=True, mime="text/plain")
HEAD = {"Content-Type": "text/plain", "Content-Length": "3", "ETag": '"v1"'}
SENT = {"If-None-Match": '"v1"'}


def put(store, at=A, data=b"NIT", target=TARGET, head=HEAD, **extra):
    return store.observe(**target, checked_at=at, body=data, status=200, headers=head, **extra)


def repeat(store, at=B, sent=SENT, head=None, **extra):
    return store.observe(**TARGET, checked_at=at, status=304, conditional=sent,
                         headers=head or {}, **extra)


class StateTests(unittest.TestCase):
    def test_bytes_and_clocks(self):
        v = ValidatorStore([RULE])
        earlier = put(v, published_at="2026-03-31T23:00:00Z")
        key = earlier["key"]
        earlier["accepted"]["etag"] = "tampered"
        self.assertEqual(v.plan(**TARGET, at=B)["conditional"], SENT)
        self.assertEqual(repeat(v)["result"], "reused")
        after = put(v, C, b"BOQ", conditional=SENT, head=dict(HEAD, ETag='"v2"'))
        self.assertEqual(after["result"], "changed")
        self.assertEqual(v.read(key), b"BOQ")
        self.assertEqual(v.read(key, earlier["current_sha256"]), b"NIT")
        out = v.report(C)
        history = out["checks"]
        self.assertEqual([x["status"] for x in history], [200, 304, 200])
        self.assertEqual(history[0]["accepted"]["etag"], '"v1"')
        self.assertEqual(history[1]["accepted"]["published_at"], "2026-03-31T23:00:00Z")
        self.assertIsNone(history[2]["accepted"]["published_at"])
        self.assertEqual(len(out["representations"][0]["versions"]), 2)
        history.clear()
        self.assertEqual(len(v.report(C)["checks"]), 3)

    def test_source_resource_negotiation_and_missing_dimension(self):
        other = dict(TARGET, source_key="tenant-2")
        path = dict(TARGET, url=URL + "-2")
        v = ValidatorStore([RULE, dict(RULE, **other), dict(RULE, **path)])
        req = {"Accept-Language": "en"}
        head = dict(HEAD, Vary="Accept-Language, Accept-Encoding")
        key = put(v, request=req, head=head)["key"]
        req.clear()
        for target, variant in ((other, "en"), (path, "en"), (TARGET, "hi"), (TARGET, None)):
            request = {"Accept-Language": variant} if variant else {}
            plan = v.plan(**target, at=A, request=request)
            self.assertNotEqual(plan["key"], key)
            self.assertEqual(plan["conditional"], {})
        plan = v.plan(**TARGET, at=A, request={"accept-language": "en"})
        self.assertEqual(plan["key"], key)
        self.assertEqual(plan["conditional"], SENT)
        self.assertEqual(repeat(v, request={"Accept-Language": "hi"})["result"], "orphan")

    def test_private_and_selection_policy_changes_retire_siblings(self):
        for value in ({"Vary": "Accept"}, {"Vary": "*"}, {"Cache-Control": "private"}):
            with self.subTest(value=value):
                v = ValidatorStore([RULE])
                req = {"Accept-Language": "en"}
                put(v, request=req, head=dict(HEAD, Vary="accept-language"))
                put(v, request={"Accept-Language": "hi"}, head=dict(HEAD, **value))
                self.assertEqual(v.plan(**TARGET, at=B, request=req)["mode"], "full")

    def test_304_length_carries_through_omission(self):
        v = ValidatorStore([RULE])
        put(v)
        self.assertEqual(repeat(v)["accepted"]["size"], 3)
        self.assertEqual(repeat(v, C, head={"Content-Length": "3"})["accepted"]["size"], 3)

    def test_requires_exact_conditional_and_metadata(self):
        for kwargs in (dict(sent={}), dict(sent={"If-None-Match": '"other"'}),
                       dict(sent={"If-Modified-Since": MODIFIED}), dict(body=b"NIT"),
                       dict(head={"ETag": '"other"'}), dict(head={"Vary": "Accept"}),
                       dict(head={"Content-Length": "0"}), dict(head={"Last-Modified": MODIFIED}),
                       dict(head={"Content-Type": "text/html"})):
            with self.subTest(kwargs=kwargs):
                v = ValidatorStore([RULE])
                put(v)
                event = repeat(v, **kwargs)
                self.assertEqual(event["recheck"], "full")
                self.assertNotIn("accepted", event)
                self.assertEqual(v.report(B)["representations"][0]["current"]["checked_at"], A)
                self.assertEqual(v.plan(**TARGET, at=B)["conditional"], {})

    def test_opaque_tag_and_date_preserved_together(self):
        v = ValidatorStore([RULE])
        tag = 'W/"MiXeD,\\7\xff"'
        put(v, head=dict(HEAD, ETag=tag, **{"Last-Modified": MODIFIED}))
        self.assertEqual(v.plan(**TARGET, at=B)["conditional"],
                         {"If-None-Match": tag, "If-Modified-Since": MODIFIED})
        self.assertEqual(repeat(v, sent={"if-modified-since": MODIFIED, "if-none-match": tag})
                         ["result"], "reused")

    def test_untrusted_metadata(self):
        for bad in ({"Content-Length": "-1"}, {"Content-Length": "03,3"},
                    {"Content-Range": "bytes 0-2/5"}, {"Content-Encoding": "gzip"},
                    {"Transfer-Encoding": "chunked"}, {"ETag": 'w/"tag"'},
                    {"ETag": '"a", "b"'}, {"ETag": "bad"}, {"Age": "-2"},
                    {"Date": "Tue, 31 Mar 2026 23:59:60 GMT"},
                    {"Last-Modified": "Thu, 01 Apr 2027 00:00:00 GMT"},
                    {"Cache-Control": "max-age=invalid"}):
            with self.subTest(bad=bad):
                v = ValidatorStore([RULE])
                original = put(v)
                bad_result = put(v, B, b"BAD", head=dict(HEAD, **bad))
                self.assertEqual(bad_result["result"], "invalid_metadata")
                self.assertEqual(v.read(original["key"]), b"NIT")
                self.assertEqual(v.plan(**TARGET, at=C)["mode"], "full")

    def test_requires_complete_class_and_identity_bytes(self):
        for data in (b"", b"%PDF-1.7\npartial", b"<html>Login</html>", b"\xff", b"\x00", b" "):
            v = ValidatorStore([RULE])
            event = put(v)
            result = put(v, B, data, head=dict(HEAD, **{"Content-Length": str(len(data))}))
            self.assertNotIn("accepted", result)
            self.assertEqual(v.read(event["key"]), b"NIT")
        v = ValidatorStore([RULE])
        put(v)
        self.assertEqual(put(v, B, b"NITx")["result"], "incomplete")

    def test_excluded_observation_never_stores_metadata_or_bytes(self):
        for extra in ({"Vary": "Cookie"}, {"Vary": "Authorization"}, {"Vary": "*"},
                      {"Cache-Control": 'private="Some-Field"'}, {"Set-Cookie": "secret"},
                      {"Cache-Control": "max-age=999, No-sToRe"}):
            with self.subTest(extra=extra):
                v = ValidatorStore([RULE])
                original = put(v)
                restricted = put(v, B, b"XYZ", head=dict(HEAD, ETag='"secret"', **extra))
                self.assertEqual(restricted["result"], "excluded")
                report = json.dumps(v.report(B))
                digest = sha256(b"XYZ").hexdigest()
                for secret in ("secret", digest, "XYZ"):
                    self.assertNotIn(secret, report)
                with self.assertRaises(ValueError):
                    v.read(original["key"], digest)
                self.assertEqual(v.read(original["key"]), b"NIT")
                self.assertEqual(v.plan(**TARGET, at=C)["mode"], "full")

    def test_ambiguous_storage_policy_leaves_no_linkable_identifier(self):
        for retain, policy in ((False, "max-age="), (True, "no-store, no-store"),
                               (True, 'private="X-One,X-Two"'), (True, "max-age=4,max-age=7")):
            v = ValidatorStore([dict(RULE, retain=retain)])
            event = put(v, request={"Accept-Language": "en-x-sensitive"},
                        head=dict(HEAD, **{"Cache-Control": policy}))
            self.assertEqual(event, dict(checked_at=A, status=200, result="excluded"))
            self.assertEqual(v.report(A)["representations"], [])

    def test_no_store_304_and_recovery(self):
        v = ValidatorStore([RULE])
        put(v)
        self.assertEqual(repeat(v, head={"Cache-Control": "no-store"})["result"], "excluded")
        self.assertEqual(repeat(v, C)["result"], "invalid_conditional")
        self.assertEqual(put(v, C, b"NEW")["result"], "changed")
        self.assertEqual(v.plan(**TARGET, at=C)["conditional"], SENT)

    def test_unpermitted_operation_never_suggests_recheck(self):
        v = ValidatorStore([dict(RULE, recheck=False)])
        self.assertEqual(v.plan(**TARGET, at=A)["mode"], "blocked")
        self.assertEqual(repeat(v)["recheck"], "blocked")
        self.assertEqual(put(v, C)["result"], "blocked")
        v = ValidatorStore([dict(RULE, retain=False)])
        self.assertEqual(put(v)["result"], "excluded")
        self.assertEqual(v.report(B)["representations"], [])

    def test_clock_boundaries_and_shared_lifetime(self):
        for headers, cutoff in (({"Cache-Control": "max-age=3600,s-maxage=0"}, A),
                                ({"Cache-Control": "max-age=60", "Age": "59"}, "2026-04-01T00:00:01Z"),
                                ({"Cache-Control": "no-cache"}, A),
                                ({"Expires": "Tue, 31 Mar 2026 23:00:00 GMT"}, A),
                                ({"Date": "Thu, 01 Apr 2027 00:00:00 GMT"}, B)):
            v = ValidatorStore([RULE])
            self.assertEqual(put(v, head=dict(HEAD, **headers))["accepted"]["fresh_until"], cutoff)
            self.assertTrue(v.plan(**TARGET, at=cutoff)["due"])

    def test_periodic_deadline_survives_304(self):
        v = ValidatorStore([RULE], full_seconds=7200, freshness_seconds=8000)
        put(v)
        self.assertEqual(repeat(v)["accepted"]["fresh_until"], C)
        self.assertEqual(v.plan(**TARGET, at=C)["reason"], "periodic")
        self.assertEqual(repeat(v, C)["recheck"], "full")
        self.assertEqual(put(v, C, b"NIT", conditional=SENT)["result"], "invalid_conditional")
        self.assertEqual(put(v, C, b"NEW")["result"], "changed")

    def test_invalid_scope_clocks_and_header_injection(self):
        for resource in (dict(RULE, recheck=1), dict(RULE, retain="yes"),
                         dict(RULE, url=URL + "?signed=a"), dict(RULE, url="http://bids.example/x")):
            with self.assertRaises(ValueError):
                ValidatorStore([resource])
        v = ValidatorStore([RULE])
        for invalid in (dict(target=dict(TARGET, source_key="other")),
                        dict(request={"Cookie": "secret"}),
                        dict(head=dict(HEAD, etag='"duplicate"')),
                        dict(head=dict(HEAD, ETag='x\r\nX: y')),
                        dict(published_at=B), dict(at="today")):
            with self.assertRaises(ValueError):
                put(v, **invalid)
        with self.assertRaises(ValueError):
            v.observe(**TARGET, checked_at=A, status=200.0, headers=HEAD)
        put(v, B)
        with self.assertRaises(ValueError):
            v.report(A)

    def test_corrupt_retained_bytes_are_never_reused(self):
        v = ValidatorStore([RULE])
        event = put(v)
        v._variants[event["key"]].bodies[event["current_sha256"]] = b"tampered"
        with self.assertRaises(ValueError):
            v.read(event["key"])
        self.assertEqual(repeat(v)["recheck"], "full")
        self.assertEqual(v.report(B, diagnostics=True)["estimated_avoided_body_bytes"], 0)


class DiagnosticTests(unittest.TestCase):
    def test_changes_are_per_variant_and_only_for_nonempty_matching_tags(self):
        v = ValidatorStore([RULE])
        put(v)
        put(v, data=b"ALT", request={"Accept": "text/plain"})
        put(v, B, b"NIT", head=dict(HEAD, ETag='"v2"'))
        put(v, B, b"BOQ", head=dict(HEAD, ETag='"v2"'))
        put(v, C, b"NIT", head=dict(HEAD, ETag='"v3"'))
        no_tag = {k: val for k, val in HEAD.items() if k != "ETag"}
        put(v, C, b"NIT", head=no_tag)
        put(v, C, b"BOQ", head=no_tag)
        report = v.report(C, diagnostics=True)
        checks = report["checks"]
        self.assertEqual([i for i, c in enumerate(checks) if c.get("etag_changed_same_bytes")], [2])
        self.assertEqual([i for i, c in enumerate(checks) if c.get("validator_conflict")], [3])
        self.assertEqual([r["byte_revision_count"] for r in report["representations"]], [2, 1])
        self.assertEqual(report["estimated_avoided_body_bytes"], 0)
        self.assertNotIn("validator_conflict", v.report(C)["checks"][3])
        with self.assertRaises(ValueError):
            v.report(C, diagnostics=1)

    def test_verified_savings_only_and_weak_tag_across_a_reuse(self):
        v = ValidatorStore([RULE])
        tag = 'W/"same"'
        sent = {"If-None-Match": tag}
        put(v, head=dict(HEAD, ETag=tag))
        repeat(v, B, sent=sent)
        put(v, C, b"four", head=dict(HEAD, ETag=tag, **{"Content-Length": "4"}))
        repeat(v, C, sent=sent)
        repeat(v, C, sent=sent, head={"Content-Length": "123"})
        repeat(v, C, sent=sent, head={"Cache-Control": "private"})
        report = v.report(C, diagnostics=True)
        self.assertEqual(report["estimated_avoided_body_bytes"], 7)
        self.assertEqual([e.get("estimated_avoided_body_bytes") for e in report["checks"]],
                         [None, 3, None, 4, None, None])
        self.assertEqual(report["checks"][2]["validator_conflict"],
                         dict(etag=tag, strength="weak", previous_full_at=A))
        self.assertEqual(report["checks"][-1], dict(result="excluded", status=304, checked_at=C))

    def test_due_boundary_recovery_and_orphan_are_scoped(self):
        other = dict(TARGET, source_key="tenant-2")
        v = ValidatorStore([RULE, dict(RULE, **other)], full_seconds=7200)
        self.assertEqual(repeat(v, A, request={"Accept": "text/plain"})["result"], "orphan")
        one = put(v)
        two = put(v, target=other)
        self.assertEqual(v.report(A, diagnostics=True)["stale_by_source"], {})
        due = v.report(B, diagnostics=True)["stale_by_source"]
        self.assertEqual([r["key"] for r in due["tenant-1"]], [one["key"]])
        self.assertEqual(due["tenant-1"][0]["overdue_seconds"], 0)
        repeat(v, B)
        self.assertEqual(list(v.report(B, diagnostics=True)["stale_by_source"]), ["tenant-2"])
        v.observe(**TARGET, checked_at=B, status=503, headers={})
        stale = v.report(B, diagnostics=True)["stale_by_source"]
        self.assertEqual(stale["tenant-1"][0]["reason"], "recovery")
        self.assertEqual(stale["tenant-2"][0]["key"], two["key"])
        self.assertEqual(v.report(C, diagnostics=True)["stale_by_source"]["tenant-2"][0]["reason"],
                         "periodic")
        put(v, C)
        self.assertEqual(list(v.report(C, diagnostics=True)["stale_by_source"]), ["tenant-2"])

    def test_workbook_replacement_and_malformed_inputs(self):
        mime = "application/vnd.ms-excel"
        v = ValidatorStore([dict(RULE, mime=mime)])
        sheet = (b'<s:Workbook xmlns:s="urn:schemas-microsoft-com:office:spreadsheet">'
                 b'<s:Worksheet s:Name="A"><s:Table/></s:Worksheet></s:Workbook>')
        replacement = sheet.replace(b'"A"', b'"B"')

        def capture(data, at):
            return put(v, at, data, head={"Content-Type": mime, "Content-Length": str(len(data))})

        first = capture(sheet, A)
        self.assertEqual(capture(replacement, B)["result"], "changed")
        for bad in (sheet[:-1], b"PK\x03\x04", b"<Workbook/>", b"<html>Login</html>",
                    sheet.replace(b's:Name="A"', b""), sheet.replace(b"<s:Table/>", b""),
                    b'<?xml version="1.0" encoding="UTF-16"?>' + sheet,
                    b'<!DOCTYPE Workbook [<!ENTITY x "A">]>' + sheet.replace(b'"A"', b'"&x;"'),
                    sheet.replace(b"<s:Table/>", b"<x>" * 65 + b"</x>" * 65 + b"<s:Table/>")):
            with self.subTest(bad=bad):
                self.assertEqual(capture(bad, C)["result"], "content_class_mismatch")
        self.assertEqual(v.read(first["key"], sha256(sheet).hexdigest()), sheet)
        self.assertEqual(v.read(first["key"]), replacement)
        self.assertEqual(v.report(C, diagnostics=True)["representations"][0]["byte_revision_count"], 2)
