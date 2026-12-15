"""L10.07 Organisation lists page at 50 rows a request. Synthetic data only; no network."""
import contextlib
import io
import json

import _l02_support as l2
import _l03_support as s
from live import gepnic as g
from live import gepnic_run as run

SERVICE = g.Service(l2.ORIGIN, l2.SERVICE)
TENDERS = [l2.org_row(n) for n in range(1, 121)]


def start(limit=None):
    args = () if limit is None else (limit,)
    return g.Listing(l2.SOURCE_KEY, l2.TENANT, SERVICE, l2.ORG, *args)


def respond(tenders, count=None):
    return lambda request: l2.answer(request, tenders, count)


class Pages(s.Offline):
    def test_the_page_size_is_fifty_and_probe_facts_are_kept(self):
        self.assertEqual((g.PAGE_LIMIT, start().limit), (50, 50))
        plan = g.plan(g.Pace(), SERVICE, "orgwise", now=0.0, org=l2.ORG)
        self.assertEqual(plan.params, (("limit", 50), ("offset", 0), ("isCountRequest", True), ("org", l2.ORG)))

    def test_120_tenders_page_as_50_50_20_and_complete(self):
        listing, pace = l2.drive(start(), respond(TENDERS))
        self.assertTrue(listing.complete)
        self.assertEqual([(r.params[0][1], r.params[1][1]) for r, _ in pace.sent], [(50, 0), (50, 50), (50, 100)])
        self.assertEqual([offset for offset, _ in listing.pages], [0, 50, 100])
        self.assertEqual((listing.count, len(listing.rows), listing.duplicates, listing.reasons, listing.next_offset),
                         (120, 120, 0, (), 150))
        self.assertTrue(g.verdict(listing, pace)["complete"])
        self.assertIsNone(g.next_page(pace, listing, now=0.0, budget=9))

    def test_a_short_page_where_fifty_were_due_leaves_it_incomplete_with_no_further_state(self):
        def answer(request):
            offset = dict(request.params)["offset"]
            size = 10 if offset == 0 else 50
            return 200, l2.org_page(TENDERS[offset:offset + size], 120)
        listing, pace = l2.drive(start(), answer)
        self.assertFalse(listing.complete)
        self.assertIn("short non-final page: 10 of 50 rows at offset 0", listing.reasons)
        self.assertFalse(g.verdict(listing, pace)["complete"])

    def test_a_400_answer_is_unread_and_changes_nothing(self):
        listing = start().add(g.read_page(g.plan(g.Pace(), SERVICE, "orgwise", now=0.0, org=l2.ORG, offset=0),
                                          200, l2.answer(g.plan(g.Pace(), SERVICE, "orgwise", now=0.0, org=l2.ORG, offset=0), TENDERS)[1],
                                          source_key=l2.SOURCE_KEY, tenant=l2.TENANT))
        before = listing.to_bytes()
        req = g.plan(g.Pace(), SERVICE, "orgwise", now=0.0, org=l2.ORG, offset=50)
        bad = g.read_page(req, 400, b"{}", source_key=l2.SOURCE_KEY, tenant=l2.TENANT)
        self.assertEqual(listing.refusal(bad), "page-unknown")
        self.assertEqual(listing.add(bad).to_bytes(), before)

    def test_a_page_of_another_limit_is_refused(self):
        listing = start()
        req = g.plan(g.Pace(), SERVICE, "orgwise", now=0.0, org=l2.ORG, offset=0, limit=10)
        page = g.read_page(req, 200, l2.answer(req, TENDERS)[1], source_key=l2.SOURCE_KEY, tenant=l2.TENANT)
        self.assertEqual(listing.refusal(page), "other-organisation-or-limit")
        self.assertEqual(listing.add(page).to_bytes(), listing.to_bytes())

    def test_replaying_a_page_writes_nothing(self):
        req = g.plan(g.Pace(), SERVICE, "orgwise", now=0.0, org=l2.ORG, offset=0)
        page = g.read_page(req, 200, l2.answer(req, TENDERS)[1], source_key=l2.SOURCE_KEY, tenant=l2.TENANT)
        once = start().add(page)
        self.assertEqual(once.add(page).to_bytes(), once.to_bytes())
        self.assertEqual(len(once.rows), 50)

    def test_the_planner_still_wants_offsets_in_steps_of_the_limit(self):
        for limit, offset in ((50, 25), (50, 10), (0, 0), (1001, 0)):
            with self.subTest((limit, offset)), self.assertRaises(ValueError):
                req = g.Request("orgwise", l2.ORIGIN, l2.SERVICE, (("limit", limit), ("offset", offset),
                                ("isCountRequest", True), ("org", l2.ORG)), 0.0)
                g._check(req)
        g._check(g.plan(g.Pace(), SERVICE, "orgwise", now=0.0, org=l2.ORG, offset=100))

    def test_an_order_shift_repeating_rows_ends_incomplete_and_marks_nothing(self):
        def answer(request):
            offset = dict(request.params)["offset"]
            rows = TENDERS[40:90] if offset == 50 else TENDERS[offset:offset + 50]  # page 2 repeats rows 41-50
            return 200, l2.org_page(rows, 120)
        listing, pace = l2.drive(start(), answer)
        self.assertFalse(listing.complete)
        self.assertEqual((len(listing.rows), listing.duplicates), (110, 10))
        self.assertLess(len(listing.rows), listing.count)
        self.assertFalse(g.verdict(listing, pace)["complete"])
        store = {}
        for n in (1, 2, 119):  # known tenders, one of them never listed in this run
            store = s.st.put(store, s.page_outcome([n], count=1), s.STAMP)
        self.assertEqual(s.st.reconcile(store, listing, "2027-02-01T00:00:00Z"), store)


class Resume(s.Offline):
    def setUp(self):
        super().setUp()
        (self.dir / "state").mkdir()
        self.portals = {s.ORIGIN: s.portal(orgs={s.ORG: list(range(1, 121))}, feed=[1, 2])}

    def main(self, clock=None, **kw):
        (self.dir / "portals.json").write_text(json.dumps({"demo": s.ORIGIN + "/"}))
        clock = clock or s.Clock()
        fabric = s.Fabric(self.portals, clock)
        with contextlib.redirect_stdout(io.StringIO()) as out:
            code = run.main(["--state-dir", str(self.dir / "state"), "--portals", str(self.dir / "portals.json")],
                            transport=fabric, clock=clock, sleep=clock.sleep)
        return code, json.loads(out.getvalue()), fabric

    def orgwise(self, fabric):
        return [json.loads(body) for _, url, body in fabric.log if url.endswith("orgwise")]

    def test_an_old_limit_10_listing_in_the_cursor_is_discarded_and_restarted_at_50(self):
        self.main()
        old = start(10)
        for offset in (0, 10):
            req = g.plan(g.Pace(), SERVICE, "orgwise", now=0.0, org=s.ORG, limit=10, offset=offset)
            old = old.add(g.read_page(req, 200, l2.answer(req, [l2.org_row(n) for n in range(1, 121)])[1],
                                      source_key=l2.SOURCE_KEY, tenant=l2.TENANT))
        self.assertEqual((old.limit, old.next_offset), (10, 20))
        path = self.dir / "state" / "cursor.json"
        cursor = s.st.load(path, "cursor")
        cursor["demo"] = {"idx": 0, "listing": json.loads(old.to_bytes())}
        s.st.save(path, "cursor", cursor)
        self.assertIsNone(run._resume({"listing": json.loads(old.to_bytes())}, SERVICE, l2.SOURCE_KEY, "demo", s.ORG)
                          .count)  # a fresh listing, not the saved one
        code, doc, fabric = self.main(s.Clock(s.NOW + 86400))
        asked = self.orgwise(fabric)
        self.assertEqual([(a["limit"], a["offset"]) for a in asked], [(50, 0), (50, 50), (50, 100)])
        self.assertEqual((code, doc["portals"]["demo"]["orgs_complete"], doc["portals"]["demo"]["reasons"]), (0, 1, []))

    def test_a_listing_saved_at_50_still_resumes(self):
        listing = start()
        req = g.plan(g.Pace(), SERVICE, "orgwise", now=0.0, org=l2.ORG, offset=0)
        listing = listing.add(g.read_page(req, 200, l2.answer(req, TENDERS)[1], source_key=l2.SOURCE_KEY, tenant=l2.TENANT))
        back = run._resume({"listing": json.loads(listing.to_bytes())}, SERVICE, l2.SOURCE_KEY, "demo", l2.ORG)
        self.assertEqual(back.to_bytes(), listing.to_bytes())

    def test_an_end_to_end_run_pages_at_50_and_replaying_changes_nothing(self):
        code, doc, fabric = self.main()
        self.assertEqual([(a["limit"], a["offset"]) for a in self.orgwise(fabric)], [(50, 0), (50, 50), (50, 100)])
        self.assertEqual((code, doc["portals"]["demo"]["pages"], doc["portals"]["demo"]["orgs_complete"]), (0, 3, 1))
        before = s.data(self.dir / "state")
        self.main(s.Clock(s.NOW + 86400))
        self.assertEqual(s.data(self.dir / "state"), before)
