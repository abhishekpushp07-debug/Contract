from unittest import TestCase

from _b02_2_support import ob, cap, at

PUB = "2026-12-01T04:30:00Z"


class TimesTests(TestCase):
    def test_delayed_observation_keeps_both_clocks(self):
        led = ob.ObservationLedger()
        r = led.ingest(cap(), 200, publisher_time=PUB, permission="none")
        self.assertEqual(led.documents[r["document_id"]],
                         dict(publisher_time=dict(value=PUB, precision="instant", reason=None),
                              first_observed_at="2026-12-10T06:00:00Z",
                              fetched_at="2026-12-10T06:00:01Z",
                              processed_at="2026-12-10T06:01:00Z", first_searchable_at=None))

    def test_unknown_publisher_time_stays_null(self):
        t = ob.record_times(cap())
        self.assertEqual(t["publisher_time"], dict(value=None, precision=None, reason=None))
        self.assertEqual(t["first_observed_at"], "2026-12-10T06:00:00Z")

    def test_offset_and_date_only_forms(self):
        self.assertEqual(ob.resolve_publisher("2026-12-01T10:00:00+05:30", "2026-12-10T06:00:00Z"),
                         dict(value="2026-12-01T04:30:00Z", precision="instant", reason=None))
        self.assertEqual(ob.resolve_publisher("2026-12-01", "2026-12-10T06:00:00Z"),
                         dict(value="2026-12-01", precision="date", reason=None))
        for bad in ("2026-13-01", "2026-12-01 10:00:00", "yesterday", 5, "2026-12-01T10:00:00"):
            with self.assertRaises(ValueError):
                ob.resolve_publisher(bad, "2026-12-10T06:00:00Z")

    def test_publisher_after_observation_becomes_null_with_reason_never_fetch_time(self):
        led = ob.ObservationLedger()
        for bad in ("2026-12-10T06:00:01Z", "2026-12-10T06:00:02Z", "2026-12-12", "2026-12-10T12:00:00+05:30"):
            led = ob.ObservationLedger()
            r = led.ingest(cap(), 200, publisher_time=bad, permission="none")      # capture is kept, not rejected
            self.assertEqual(r["status"], "complete")
            self.assertEqual(led.documents[r["document_id"]]["publisher_time"],
                             dict(value=None, precision=None, reason="publisher_after_observation"))
        # a date on the IST observation day is not in the future
        led = ob.ObservationLedger()
        r = led.ingest(cap(), 200, publisher_time="2026-12-10", permission="none")
        self.assertEqual(led.documents[r["document_id"]]["publisher_time"]["value"], "2026-12-10")

    def test_conflicting_publisher_time_rejected_no_state_change(self):
        led = ob.ObservationLedger()
        r = led.ingest(cap(), 200, publisher_time=PUB, permission="none")
        before = led.dump()
        with self.assertRaises(ValueError):
            led.ingest(cap(b"<html>v2</html>", **at("2026-12-12")), 200, publisher_time="2026-12-05T00:00:00Z", permission="none")
        self.assertEqual(led.dump(), before)
        led.ingest(cap(b"<html>v2</html>", **at("2026-12-12")), 200, permission="none")   # unknown keeps the issuer's time
        clocks = led.documents[r["document_id"]]
        self.assertEqual((clocks["publisher_time"]["value"], clocks["first_observed_at"]),
                         (PUB, "2026-12-10T06:00:00Z"))

    def test_older_sighting_before_publisher_time_rejected(self):
        led = ob.ObservationLedger()
        led.ingest(cap(), 200, publisher_time=PUB, permission="none")
        before = led.dump()
        with self.assertRaises(ValueError):    # a real sighting earlier than the claimed publication
            led.ingest(cap(b"<html>x</html>", **at("2026-11-20")), 200, permission="none")
        self.assertEqual(led.dump(), before)

    def test_bad_clock_inputs_rejected(self):
        for c in (cap(observed_at="2026-12-10 06:00:00"), cap(fetched_at="2026-12-09T00:00:00Z"),
                  cap(processed_at="2026-02-30T00:00:00Z")):
            with self.assertRaises(ValueError):
                ob.record_times(c)

    def test_replay_identical_no_duplicates_and_publisher_time_applied(self):
        led = ob.ObservationLedger()
        first = led.ingest(cap(), 200, publisher_time=PUB, permission="none")
        state = led.dump()
        again = led.ingest(cap(), 200, publisher_time=PUB, permission="none")
        self.assertEqual(led.dump(), state)
        self.assertEqual(len(led.observations), 1)
        self.assertEqual({k: v for k, v in again.items() if k != "replayed"},
                         {k: v for k, v in first.items() if k != "replayed"})
        # a same-day replay that brings the publisher time for the first time is applied
        led = ob.ObservationLedger()
        r = led.ingest(cap(), 200, permission="none")
        led.ingest(cap(), 200, publisher_time=PUB, permission="none")
        self.assertEqual(led.documents[r["document_id"]]["publisher_time"]["value"], PUB)
        self.assertEqual(len(led.observations), 1)

    def test_attach_publisher_time(self):
        led = ob.ObservationLedger()
        r = led.ingest(cap(), 200, permission="none")
        pub = r["document_id"]
        self.assertEqual(led.attach_publisher_time(pub, "2026-12-12")["reason"], "publisher_after_observation")
        self.assertIsNone(led.documents[pub]["publisher_time"]["value"])
        got = led.attach_publisher_time(pub, PUB)
        self.assertEqual(got["value"], PUB)
        self.assertEqual(led.attach_publisher_time(pub, PUB), got)           # idempotent
        before = led.dump()
        with self.assertRaises(ValueError):
            led.attach_publisher_time(pub, "2026-12-02T00:00:00Z")
        with self.assertRaises(ValueError):
            led.attach_publisher_time("pub:" + "0" * 32, PUB)
        self.assertEqual(led.dump(), before)

    def test_first_searchable_is_third_clock(self):
        led = ob.ObservationLedger()
        r = led.ingest(cap(), 200, permission="none")
        with self.assertRaises(ValueError):
            led.mark_searchable(r["document_id"], "2026-12-10T05:00:00Z")
        self.assertEqual(led.mark_searchable(r["document_id"], "2026-12-10T08:00:00Z"), "2026-12-10T08:00:00Z")
        self.assertEqual(led.mark_searchable(r["document_id"], "2026-12-11T08:00:00Z"), "2026-12-10T08:00:00Z")

    def test_date_then_same_ist_day_instant_refines_and_other_dates_conflict(self):
        led = ob.ObservationLedger()
        r = led.ingest(cap(), 200, permission="none", publisher_time="2026-12-01")
        doc = r["document_id"]
        # 2026-11-30T20:00Z is 01:30 IST on 2026-12-01: the same issuer date
        led.ingest(cap(b"<html>2</html>", **at("2026-12-11")), 200, permission="none",
                   publisher_time="2026-11-30T20:00:00Z")
        self.assertEqual(led.documents[doc]["publisher_time"],
                         dict(value="2026-11-30T20:00:00Z", precision="instant", reason=None))
        led.ingest(cap(b"<html>3</html>", **at("2026-12-12")), 200, permission="none", publisher_time="2026-12-01")
        self.assertEqual(led.documents[doc]["publisher_time"]["precision"], "instant")   # instant kept
        before = led.dump()
        for bad in ("2026-12-02", "2026-12-02T00:00:00Z"):
            with self.assertRaises(ValueError):
                led.ingest(cap(b"<html>4</html>", **at("2026-12-13")), 200, permission="none", publisher_time=bad)
        self.assertEqual(led.dump(), before)

    def test_failed_fetch_does_not_move_clocks_for_later_complete(self):
        led = ob.ObservationLedger()
        gone = led.ingest(cap(b"not found", verified=False, **at("2026-12-01")), 404, permission="none")
        self.assertEqual((gone["status"], led.documents), ("partial", {}))
        ok = led.ingest(cap(**at("2026-12-06")), 200, permission="none", publisher_time="2026-12-05T05:00:00Z")
        self.assertEqual(ok["status"], "complete")
        clocks = led.documents[ok["document_id"]]
        self.assertEqual((clocks["first_observed_at"], clocks["publisher_time"]["value"]),
                         ("2026-12-06T06:00:00Z", "2026-12-05T05:00:00Z"))
        for status in (500, 304):
            bad = led.ingest(cap(b"x", verified=False, **at("2026-11-01")), status, permission="none")
            self.assertNotEqual(bad["status"], "complete")
        self.assertEqual(led.documents[ok["document_id"]]["first_observed_at"], "2026-12-06T06:00:00Z")
