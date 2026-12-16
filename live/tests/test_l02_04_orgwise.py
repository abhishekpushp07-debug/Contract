"""L02.04 Page one organisation's active list to its stated count."""
from hashlib import sha256

import _l02_support as s
from live import gepnic as g

SERVICE = g.Service(s.ORIGIN, s.SERVICE)
ROUTE = "https://etenders.demo.example/nggepnic_home_service/home/front-end-latest-active-tenders-orgwise"
NEW = dict(estimate=None, emd=None, emd_exempt=None, fee=None, processing=None,  # L10.03: absent outside a detail
           pincode=None, location=None, worksite_read=None, documents=None, documents_blocked=None, detail_version=None,  # L10.12: the same
           tender_category=None, product_category=None, contract_form=None,  # L10.31: the same
           tender_type=None, covers=None, payment_mode=None, work_days=None, bid_validity_days=None, contractor_class=None,
           prebid_meeting=None, corrigenda=None)  # L10.35: the same
TENDERS = [s.org_row(n) for n in range(1, 26)]


def request(offset, org=s.ORG, limit=10):
    return g.plan(g.Pace(), SERVICE, "orgwise", now=0.0, org=org, offset=offset, limit=limit)


def page(offset, body, org=s.ORG, status=200, limit=10):
    return g.read_page(request(offset, org, limit), status, body, source_key=s.SOURCE_KEY, tenant=s.TENANT)


def start(limit=10):
    return g.Listing(s.SOURCE_KEY, s.TENANT, SERVICE, s.ORG, limit)


def run(tenders, count=None, pages=None, start_listing=None):
    listing = start_listing or start()
    for offset in pages or range(0, len(tenders) if count is None else max(count, 1), 10):
        listing = listing.add(page(offset, s.answer(request(offset), tenders, count)[1]))
    return listing


class Orgwise(s.Offline):
    def test_fixed_pages_reconcile_exactly_to_the_stated_count(self):
        listing = run(TENDERS)
        bodies = [s.answer(request(o), TENDERS)[1] for o in (0, 10, 20)]
        self.assertTrue(listing.complete)
        self.assertEqual((listing.count, listing.duplicates, listing.reasons, listing.next_offset),
                         (25, 0, (), 30))
        self.assertEqual(listing.pages, tuple(zip((0, 10, 20), (sha256(b).hexdigest() for b in bodies))))
        self.assertEqual([row.tender_id for row in listing.rows], [s.tender_id(n) for n in range(1, 26)])
        self.assertEqual(listing.rows[24].to_dict(), {
            "work_item_id": "DemoWorkItem0000000025", "tender_id": "2026_DEMO_100025_1",
            "reference": "DWB/SWD/025/2026-27", "title": "Desilting of Storm Water Drain Reach 25",
            "org_chain": ["Demo Water Board", "North Circle", "Works Division"],
            "published": "2026-12-14T13:25:00Z", "closing": "2026-12-22T03:30:00Z",
            "opening": "2026-12-23T03:30:00Z", "status": None, "stage": None, **NEW, "unknown": {},
            "source_key": "gepnic:demo", "tenant": "demo", "route": ROUTE,
            "body_sha256": sha256(bodies[2]).hexdigest()})

    def test_a_page_for_another_organisation_is_refused_with_no_state_change(self):
        listing = start().add(page(0, s.answer(request(0), TENDERS)[1]))
        before = listing.to_bytes()
        other = page(10, s.answer(request(10), TENDERS)[1], org="Demo Roads Board")
        self.assertEqual(listing.refusal(other), "other-organisation-or-limit")
        self.assertEqual(listing.add(other).to_bytes(), before)

    def test_replay_of_a_page_writes_nothing_new(self):
        first = page(0, s.answer(request(0), TENDERS)[1])
        listing = start().add(first)
        self.assertEqual(listing.add(first).to_bytes(), listing.to_bytes())
        complete = run(TENDERS)
        self.assertEqual(complete.add(first), complete)

    def test_a_count_change_between_pages_leaves_it_incomplete(self):
        listing = start().add(page(0, s.answer(request(0), TENDERS)[1]))
        listing = listing.add(page(10, s.answer(request(10), TENDERS, count=26)[1]))
        self.assertEqual((listing.complete, listing.settled, listing.reasons),
                         (False, True, ("tendersCount changed from 25 to 26 at offset 10",)))

    def test_a_duplicate_tender_id_with_different_content_leaves_it_incomplete(self):
        tenders = TENDERS[:10] + [s.org_row(10, tenderTitle="Desilting of Reach 10 (revised)")] + TENDERS[11:]
        tenders[10]["closingDate"] = "29-Dec-2026 09:00 AM"
        listing = run(tenders)
        self.assertFalse(listing.complete)
        self.assertIn("2026_DEMO_100010_1 conflicts with an earlier row at offset 10", listing.reasons)
        reuse = TENDERS[:10] + [s.org_row(11, workItemId=s.work_id(3))] + TENDERS[11:]
        self.assertIn("2026_DEMO_100011_1 conflicts with an earlier row at offset 10", run(reuse).reasons)

    def test_a_short_non_final_page_leaves_it_incomplete(self):
        body = s.org_page(TENDERS[:9], 25)
        listing = start().add(page(0, body))
        self.assertEqual(listing.reasons, ("short non-final page: 9 of 10 rows at offset 0",))
        self.assertEqual((listing.settled, listing.complete), (True, False))

    def test_an_overshoot_leaves_it_incomplete(self):
        listing = run(TENDERS, pages=(0, 10))
        listing = listing.add(page(20, s.org_page(TENDERS[20:] + [s.org_row(26)], 25)))
        self.assertEqual(listing.reasons, ("overshoot: 6 rows at offset 20 where 5 were due",))
        self.assertFalse(listing.complete)

    def test_an_exact_duplicate_from_a_boundary_shift_is_counted_once(self):
        twenty = TENDERS[:20]
        listing = start().add(page(0, s.org_page(twenty[:10], 20)))
        listing = listing.add(page(10, s.org_page(twenty[9:19], 20)))  # row 10 again, row 20 lost
        self.assertEqual((listing.duplicates, len(listing.rows), listing.count), (1, 19, 20))
        self.assertEqual(listing.reasons, ("19 distinct tenderIds for tendersCount 20",))
        self.assertFalse(listing.complete)

    def test_zero_count_with_an_empty_list_is_empty_confirmed_and_complete(self):
        outcome = page(0, s.org_page([], 0))
        self.assertEqual((outcome.coverage, outcome.rows, outcome.count), ("empty_confirmed", (), 0))
        listing = start().add(outcome)
        self.assertTrue(listing.complete)
        self.assertEqual((listing.rows, listing.count), ((), 0))

    def test_rows_outside_the_organisation_leave_it_incomplete(self):
        tenders = TENDERS[:24] + [s.org_row(25, org="Demo Roads Board")]
        self.assertIn(f"{s.tender_id(25)} at offset 20 is not listed under {s.ORG}", run(tenders).reasons)
        tenders = TENDERS[:24] + [s.org_row(25, orgDept="Demo Water Board||||Works")]
        self.assertFalse(run(tenders).complete)

    def test_unknown_or_misplaced_pages_change_nothing(self):
        listing = start().add(page(0, s.answer(request(0), TENDERS)[1]))
        before = listing.to_bytes()
        feed_request = g.plan(g.Pace(), SERVICE, "feed", now=0.0)
        slice_ = g.read_feed(feed_request, 200, s.feed([s.feed_row(n) for n in range(1, 11)]),
                             source_key=s.SOURCE_KEY, tenant=s.TENANT)
        cases = {
            "not-an-organisation-page": slice_,
            "page-unknown": page(10, b""),
            "unexpected-offset": page(20, s.answer(request(20), TENDERS)[1]),
            "other-organisation-or-limit": page(0, s.answer(request(0, limit=20), TENDERS)[1], limit=20),
            "other-source": g.read_page(request(10), 200, s.answer(request(10), TENDERS)[1],
                                        source_key="gepnic:other", tenant=s.TENANT),
        }
        for reason, outcome in cases.items():
            with self.subTest(reason=reason):
                self.assertEqual(listing.refusal(outcome), reason)
                self.assertEqual(listing.add(outcome).to_bytes(), before)
        self.assertEqual(run(TENDERS).refusal(page(30, s.org_page([], 0))), "listing-settled")

    def test_malformed_pages_are_unknown(self):
        for body, reason in (
                (b"", "empty-body"),
                (b'{"tendersCount":3}', "page-shape"),
                (s.org_page(TENDERS[:3], None), "count-invalid"),
                (s.org_page(TENDERS[:3], True), "count-invalid"),
                (s.org_page(TENDERS[:3], -1), "count-invalid"),
                (s.org_page(TENDERS[:3], 3.0), "count-invalid"),
                (s.org_page(TENDERS[:3], 0), "rows-contradict-count"),
                (s.org_page([], 5), "rows-contradict-count"),
                (s.org_page([s.org_row(1, tenderId="2026 DEMO 1")], 1), "row 0: tender_id malformed"),
                (s.org_page([s.org_row(1, workItemId=None)], 1), "row 0: work_item_id malformed"),
                (s.org_page([s.org_row(1, tenderId=s.DROP)], 1), "row 0: tender_id missing"),
                (s.org_page([s.org_row(n) for n in range(1001)], 1001), "too-many-rows")):
            with self.subTest(reason=reason):
                outcome = page(0, body)
                self.assertEqual((outcome.coverage, outcome.rows, outcome.count, outcome.reasons),
                                 ("unknown", (), None, (reason,)))
