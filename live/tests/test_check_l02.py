"""Group check L02: an organisation's list is complete only when its rows reconcile to
tendersCount, every request stayed within the allowlist, and every row carries source_key,
tenant, route and body_sha256."""
from dataclasses import replace
from hashlib import sha256
import socket

import _l02_support as s
from live import gepnic as g

TENDERS = [s.org_row(n) for n in range(1, 26)]
KEYS = dict(source_key=s.SOURCE_KEY, tenant=s.TENANT)


def journey():
    """Home page to a complete organisation list, all through planned, recorded requests."""
    found = g.discover(s.HOME, origin=s.ORIGIN, **KEYS)
    pace, now = g.Pace(), 1000.0
    request = g.plan(pace, found.service, "portal", now=now)
    pace = pace.record(request, request.not_before)
    found = g.confirm(found, request, 200, s.portal_content())
    request = g.plan(pace, found.service, "feed", now=now)
    pace = pace.record(request, request.not_before)
    feed = g.read_feed(request, 200, s.feed([s.feed_row(n) for n in range(1, 11)]), **KEYS)
    request = g.plan(pace, found.service, "detail", now=now, workItemId=feed.rows[0].work_item_id)
    pace = pace.record(request, request.not_before)
    detail = g.read_detail(request, 200, s.detail(1), **KEYS)
    org = detail.rows[0].org_chain[0]
    listing = g.Listing(s.SOURCE_KEY, s.TENANT, found.service, org, 10)
    listing, pace = s.drive(listing, lambda r: s.answer(r, TENDERS), pace=pace, now=request.not_before)
    return found, feed, detail, listing, pace


class GroupCheck(s.Offline):
    def test_a_full_journey_reconciles_and_stays_on_the_allowlist(self):
        found, feed, detail, listing, pace = journey()
        self.assertEqual((found.code, feed.scope, detail.coverage), ("demo", "slice", "rows"))
        self.assertEqual(g.verdict(listing, pace), {"complete": True, "reasons": (), "count": 25, "rows": 25})
        self.assertEqual([r.endpoint for r, _ in pace.sent],
                         ["portal", "feed", "detail", "orgwise", "orgwise", "orgwise"])
        self.assertEqual([at for _, at in pace.sent], [1000.0 + 8 * n for n in range(6)])
        bodies = {sha256(s.answer(r, TENDERS)[1]).hexdigest() for r, _ in pace.sent if r.endpoint == "orgwise"}
        for row in listing.rows:
            self.assertEqual((row.source_key, row.tenant, row.route), (s.SOURCE_KEY, s.TENANT, listing.route))
            self.assertIn(row.body_sha256, bodies)

    def test_a_feed_slice_never_completes_an_organisation(self):
        _, feed, _, listing, pace = journey()
        fresh = g.Listing(s.SOURCE_KEY, s.TENANT, listing.service, s.ORG, 10)
        self.assertEqual(fresh.add(feed), fresh)
        self.assertEqual(g.verdict(fresh, pace)["reasons"], ("pages remain",))

    def test_rows_that_do_not_reconcile_are_not_complete(self):
        _, _, _, listing, pace = journey()
        short = replace(listing, rows=listing.rows[:-1])
        self.assertEqual(g.verdict(short, pace)["reasons"], ("24 distinct tenderIds for tendersCount 25",))
        stopped, pace = s.drive(g.Listing(s.SOURCE_KEY, s.TENANT, listing.service, s.ORG, 10),
                                lambda r: s.answer(r, TENDERS[:24] + [TENDERS[0]]))
        self.assertEqual(g.verdict(stopped, pace)["reasons"], ("24 distinct tenderIds for tendersCount 25",))

    def test_a_request_outside_the_allowlist_or_spacing_spoils_the_list(self):
        _, _, _, listing, pace = journey()
        forged = replace(pace.sent[1][0])
        object.__setattr__(forged, "name", "nggepnic_home_service/captcha")
        tampered = g.Pace(pace.sent + ((forged, 9999.0),))
        self.assertIn("a sent request is outside the public allowlist", g.verdict(listing, tampered)["reasons"])
        (first, at), (second, _) = pace.sent[0], pace.sent[1]
        crowded = g.Pace(((first, at), (second, at + 7.5)) + pace.sent[2:])
        self.assertIn("requests to etenders.demo.example broke the 8 s spacing",
                      g.verdict(listing, crowded)["reasons"])
        self.assertIn("page at offset 0 answers no sent request", g.verdict(listing, g.Pace())["reasons"])

    def test_every_row_must_carry_its_provenance(self):
        _, _, _, listing, pace = journey()
        for change in ({"body_sha256": "0" * 64}, {"route": s.ORIGIN + "/"}, {"tenant": "other"},
                       {"source_key": "gepnic:other"}, {"body_sha256": ""}):
            with self.subTest(change=change):
                bad = replace(listing, rows=(replace(listing.rows[0], **change),) + listing.rows[1:])
                result = g.verdict(bad, pace)
                self.assertEqual((result["complete"], result["reasons"]),
                                 (False, ("row 2026_DEMO_100001_1 lacks its provenance",)))

    def test_an_unknown_outcome_is_never_written_even_with_rows(self):
        _, feed, detail, _, _ = journey()
        state = g.commit(g.EMPTY, detail)
        for outcome in (feed, detail):
            with self.subTest(scope=outcome.scope):
                forged = replace(outcome, coverage="unknown", reasons=("forged",))
                self.assertEqual(g.commit(state, forged), state)

    def test_network_tripwire_is_active(self):
        with self.assertRaises(AssertionError):
            socket.getaddrinfo("etenders.demo.example", 443)
        with socket.socket() as sock, self.assertRaises(AssertionError):
            sock.connect(("192.0.2.1", 443))
