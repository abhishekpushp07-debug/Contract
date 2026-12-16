"""L02.02 Read the home-page latest feed as a slice."""
from hashlib import sha256
import json

import _l02_support as s
from live import gepnic as g

SERVICE = g.Service(s.ORIGIN, s.SERVICE)
ROUTE = "https://etenders.demo.example/nggepnic_home_service/home/get-home-page-active-tenders"
NEW = dict(estimate=None, emd=None, emd_exempt=None, fee=None, processing=None,  # L10.03: absent outside a detail
           pincode=None, location=None, worksite_read=None, documents=None, documents_blocked=None, detail_version=None,  # L10.12: the same
           tender_category=None, product_category=None, contract_form=None,  # L10.31: the same
           tender_type=None, covers=None, payment_mode=None, work_days=None, bid_validity_days=None, contractor_class=None,
           prebid_meeting=None, corrigenda=None)  # L10.35: the same


def read(body, status=200):
    request = g.plan(g.Pace(), SERVICE, "feed", now=0.0)
    return g.read_feed(request, status, body, source_key=s.SOURCE_KEY, tenant=s.TENANT)


FIXED = s.feed([s.feed_row(1),
                s.feed_row(2, closingDate="22/12/2026 05:30 PM", BidOpeningDate="23-Dec-2026 12:05 PM"),
                s.feed_row(3, closingDate="01-Jan-2027 12:00 AM", BidOpeningDate="NA")])


def expected_row(n, closing, opening, unknown=None):
    return {"work_item_id": s.work_id(n), "tender_id": None, "reference": f"DEMO/RD/{n:03d}/2026-27",
            "title": f"Resurfacing of Lakeview Link Road Section {n}", "published": None,
            "closing": closing, "opening": opening, "org_chain": None, "status": None,
            "stage": None, **NEW, "unknown": unknown or {}, "source_key": "gepnic:demo", "tenant": "demo",
            "route": ROUTE, "body_sha256": sha256(FIXED).hexdigest()}


class FeedSlice(s.Offline):
    def test_fixed_feed_is_an_exact_slice_that_keeps_a_row_with_a_bad_date(self):
        self.assertEqual(read(FIXED).to_dict(), {
            "coverage": "rows", "scope": "slice", "reasons": [], "params": [], "count": None,
            "source_key": "gepnic:demo", "tenant": "demo", "route": ROUTE,
            "body_sha256": sha256(FIXED).hexdigest(),
            "rows": [expected_row(1, "2026-12-22T03:30:00Z", "2026-12-23T03:30:00Z"),
                     expected_row(2, None, "2026-12-23T06:35:00Z", {"closing": "date-format"}),
                     expected_row(3, "2026-12-31T18:30:00Z", None)]})

    def test_a_row_without_its_work_item_id_refuses_the_slice_and_writes_nothing(self):
        state = g.commit(g.EMPTY, read(FIXED))
        mutated = read(s.feed([s.feed_row(1), s.feed_row(2, id=s.DROP), s.feed_row(3)]))
        self.assertEqual((mutated.coverage, mutated.scope, mutated.rows, mutated.reasons),
                         ("unknown", "slice", (), ("row 1: work_item_id missing",)))
        self.assertEqual(g.commit(state, mutated), state)

    def test_replay_of_the_same_feed_writes_nothing_new(self):
        first = g.commit(g.EMPTY, read(FIXED))
        self.assertEqual(g.commit(first, read(FIXED)), first)
        self.assertEqual(len(json.loads(first)), 3)

    def test_a_full_ten_row_feed_is_still_only_a_slice(self):
        outcome = read(s.feed([s.feed_row(n) for n in range(1, 11)]))
        self.assertEqual((outcome.coverage, outcome.scope, len(outcome.rows), outcome.count),
                         ("rows", "slice", 10, None))
        empty = read(s.feed([]))
        self.assertEqual((empty.coverage, empty.reasons), ("unknown", ("feed-empty-proves-nothing",)))

    def test_ist_wall_clock_becomes_utc_and_other_shapes_are_unknown(self):
        for raw, expected in (("22-Dec-2026 09:00 AM", ("2026-12-22T03:30:00Z", None)),
                              ("01-Jan-2027 12:00 AM", ("2026-12-31T18:30:00Z", None)),
                              ("15-Dec-2026 12:30 PM", ("2026-12-15T07:00:00Z", None)),
                              ("15-Dec-2026 11:59 PM", ("2026-12-15T18:29:00Z", None)),
                              ("NA", (None, None)), (None, (None, None)),
                              ("22/12/2026 09:00 AM", (None, "date-format")),
                              ("22-dec-2026 09:00 AM", (None, "date-format")),
                              ("22-Dez-2026 09:00 AM", (None, "date-format")),
                              ("2-Dec-2026 09:00 AM", (None, "date-format")),
                              ("22-Dec-2026 09:00", (None, "date-format")),
                              ("22-Dec-2026 21:00 PM", (None, "date-range")),
                              ("22-Dec-2026 00:30 AM", (None, "date-range")),
                              ("31-Feb-2026 09:00 AM", (None, "date-range")),
                              ("22-Dec-2026 09:60 AM", (None, "date-range")),
                              ("22-Dec-1899 09:00 AM", (None, "date-range")),
                              ("२२-Dec-2026 09:00 AM", (None, "date-format")),
                              (" 22-Dec-2026 09:00 AM", (None, "date-format")),
                              ("N/A", (None, "date-format")), ("", (None, "date-format")),
                              (20261222, (None, "date-not-text"))):
            with self.subTest(raw=raw):
                self.assertEqual(g.ist_to_utc(raw), expected)

    def test_field_problems_stay_on_the_row(self):
        outcome = read(s.feed([s.feed_row(1, tenderTitle="x" * 2049, referenceNo=None),
                               s.feed_row(2, tenderTitle=7, referenceNo="  ", closingDate=s.DROP),
                               s.feed_row(3, tenderTitle="Bad\x00title")]))
        self.assertEqual(outcome.coverage, "rows")
        self.assertEqual([dict(row.unknown) for row in outcome.rows],
                         [{"title": "too-long", "reference": "null"},
                          {"title": "not-text", "reference": "empty", "closing": "missing"},
                          {"title": "control-character"}])

    def test_malformed_or_oversized_captures_are_unknown(self):
        cases = (
            (200, b'{"latestTenders":{}}', "feed-shape"),
            (200, b'{"latestTenders":{"latestTendersList":{}}}', "feed-shape"),
            (200, b"[]", "feed-shape"),
            (500, s.feed([s.feed_row(1)]), "http-status-500"),
            (200, b"", "empty-body"),
            (200, b"<html>session expired</html>", "json-invalid"),
            (200, b"[" * 100000 + b"]" * 100000, "json-invalid"),
            (200, b'{"latestTenders":{"latestTendersList":[],"latestTendersList":[1]}}', "json-duplicate-key"),
            (200, b'{"latestTenders":NaN}', "json-non-finite-number"),
            (200, s.feed([s.feed_row(1)]) + b" " * g.MAX_BODY, "body-too-large"),
            (200, s.feed([s.feed_row(n) for n in range(1001)]), "too-many-rows"),
            (200, s.feed([s.feed_row(1), s.feed_row(1)]), "duplicate-work-item-id"),
            (200, s.feed([s.feed_row(1, id="../../x")]), "row 0: work_item_id malformed"),
            (200, s.feed([s.feed_row(1), "row"]), "row 1: not an object"),
        )
        for status, body, reason in cases:
            with self.subTest(reason=reason):
                outcome = read(body, status)
                self.assertEqual((outcome.coverage, outcome.rows, outcome.reasons), ("unknown", (), (reason,)))
                self.assertEqual(outcome.body_sha256, sha256(body).hexdigest())
                self.assertEqual(g.commit(g.EMPTY, outcome), g.EMPTY)

    def test_only_a_planned_feed_request_can_be_read_as_a_feed(self):
        detail = g.plan(g.Pace(), SERVICE, "detail", now=0.0, workItemId=s.work_id(1))
        with self.assertRaises(ValueError):
            g.read_feed(detail, 200, FIXED, source_key=s.SOURCE_KEY, tenant=s.TENANT)
