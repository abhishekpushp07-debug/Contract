"""L03.01 Organisation registry: names come only from a verified tender detail, files are
sealed and written atomically, and a damaged file is refused, never reset."""
from dataclasses import replace
import socket
from unittest.mock import patch

import _l03_support as s
from live import gepnic_store as st

LATER = "2027-02-01T10:00:00Z"
PATH = lambda self: self.dir / "registry.json"  # noqa: E731


class Registry(s.Offline):
    def test_a_detail_records_its_top_level_organisation(self):
        reg = st.record_org({}, s.detail_outcome(1), s.STAMP)
        self.assertEqual(reg, {"demo": {s.ORG: {"first_seen": s.STAMP, "last_seen": s.STAMP}}})
        self.assertEqual(st.coverage(reg, "demo"),
                         "1 organisation known so far for demo; the portal's own organisation list "
                         "is captcha-gated and not used")
        self.assertIn("0 organisations known", st.coverage({}, "demo"))
        later = st.record_org(reg, s.page_outcome([1, 2]), LATER)
        self.assertEqual(later["demo"][s.ORG], {"first_seen": s.STAMP, "last_seen": LATER})

    def test_sources_that_are_not_a_verified_detail_are_refused_with_no_change(self):
        reg = st.record_org({}, s.detail_outcome(1), s.STAMP)
        path = PATH(self)
        st.save(path, "registry", reg)
        before = self.snapshot()
        forged_row = replace(s.detail_outcome(2, org=s.ROADS).rows[0], body_sha256="0" * 64)
        bad = {
            "feed": s.feed_outcome(),
            "page of an unknown organisation": s.page_outcome([101], org=s.ROADS),
            "unknown outcome": replace(s.detail_outcome(2, org=s.ROADS), coverage="unknown"),
            "forged row provenance": replace(s.detail_outcome(2, org=s.ROADS), rows=(forged_row,)),
            "not an outcome": {"org": s.ROADS},
        }
        for label, outcome in bad.items():
            with self.subTest(label), self.assertRaises(st.Refused):
                st.record_org(reg, outcome, LATER)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(st.load(path, "registry"), reg)

    def test_a_replay_changes_nothing_and_writes_nothing(self):
        path = PATH(self)
        reg = st.record_org({}, s.detail_outcome(1), s.STAMP)
        self.assertTrue(st.save(path, "registry", reg))
        before = self.snapshot()
        again = st.record_org(reg, s.detail_outcome(1), s.STAMP)
        self.assertEqual(again, reg)
        self.assertFalse(st.save(path, "registry", again))
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(list(before), ["registry.json"])  # no temp file is left behind

    def test_a_damaged_or_tampered_file_is_refused_never_reset(self):
        path = PATH(self)
        st.save(path, "registry", st.record_org({}, s.detail_outcome(1), s.STAMP))
        good = path.read_bytes()
        damage = {"flipped byte": good.replace(b"Demo Water", b"Demo Wated"), "truncated": good[:-9],
                  "empty": b"", "pretty printed": b'{"data": {}, "kind": "registry"}',
                  "other kind": good.replace(b'"registry"', b'"store"'), "not json": b"\xff\xfe"}
        for label, raw in damage.items():
            path.write_bytes(raw)
            with self.subTest(label), self.assertRaises(st.Corrupt):
                st.load(path, "registry")
            self.assertEqual(path.read_bytes(), raw)  # left exactly as found
        st.save(path, "store", {"demo": {}})  # a sealed file of another kind is not this registry
        with self.assertRaises(st.Corrupt):
            st.load(path, "registry")
        self.assertEqual(st.load(self.dir / "absent.json", "registry"), {})

    def test_the_write_is_atomic(self):
        path = PATH(self)
        st.save(path, "registry", {"demo": {}})
        before = self.snapshot()
        with patch("os.replace", side_effect=OSError("disk gone")), self.assertRaises(OSError):
            st.save(path, "registry", {"demo": {"x": {}}})
        self.assertEqual(self.snapshot(), before)  # old bytes intact, temp file removed

    def test_network_tripwire_is_active(self):
        with self.assertRaises(AssertionError):
            socket.getaddrinfo("demo-tenders.example", 443)
        with socket.socket() as sock, self.assertRaises(AssertionError):
            sock.connect(("192.0.2.1", 443))
