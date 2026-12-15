"""L02.05 Plan only allowlisted public requests."""
from dataclasses import replace
import itertools

import _l02_support as s
from live import gepnic as g

SERVICE = g.Service(s.ORIGIN, s.SERVICE)
BASE = "https://etenders.demo.example/nggepnic_home_service/"
GET = [["Accept", "application/json, text/plain, */*"], ["Referer", "https://etenders.demo.example/"]]
POST = GET + [["Content-Type", "application/json"]]
PARAMS = {"portal": {}, "feed": {}, "detail": {"workItemId": s.work_id(1)}, "orgwise": {"org": s.ORG}}
TENDERS = [s.org_row(n) for n in range(1, 26)]


def listing():
    return g.Listing(s.SOURCE_KEY, s.TENANT, SERVICE, s.ORG, 10)  # 10-row pages: 25 rows make three


class Planner(s.Offline):
    def test_fixed_plan_gives_exact_spaced_requests(self):
        pace, described = g.Pace(), []
        for endpoint in ("portal", "feed", "detail", "orgwise"):
            request = g.plan(pace, SERVICE, endpoint, now=1000.0, **PARAMS[endpoint])
            pace = pace.record(request, request.not_before)
            described.append(request.describe())
        self.assertEqual(described, [
            {"method": "GET", "url": BASE + "home/get-home-page-content-by-portal-url",
             "headers": GET, "body": None, "not_before": 1000.0},
            {"method": "POST", "url": BASE + "home/get-home-page-active-tenders",
             "headers": POST, "body": "{}", "not_before": 1008.0},
            {"method": "POST", "url": BASE + "home/tender-details", "headers": POST,
             "body": '{"workItemId":"DemoWorkItem0000000001"}', "not_before": 1016.0},
            {"method": "POST", "url": BASE + "home/front-end-latest-active-tenders-orgwise",
             "headers": POST, "body": '{"limit":50,"offset":0,"isCountRequest":true,"org":"Demo Water Board"}',
             "not_before": 1024.0}])

    def test_a_forged_request_is_refused_and_the_pace_is_unchanged(self):
        request = g.plan(g.Pace(), SERVICE, "feed", now=1000.0)
        pace = g.Pace().record(request, 1000.0)
        before = pace.to_bytes()
        forged = g.plan(pace, SERVICE, "detail", now=1000.0, workItemId=s.work_id(1))
        object.__setattr__(forged, "name", "nggepnic_home_service/activesearch")
        self.assertFalse(g.allowed(forged))
        with self.assertRaises(ValueError):
            pace.record(forged, 1010.0)
        self.assertEqual(pace.to_bytes(), before)

    def test_replay_of_a_recorded_request_writes_nothing_new(self):
        request = g.plan(g.Pace(), SERVICE, "feed", now=1000.0)
        pace = g.Pace().record(request, 1000.0)
        self.assertEqual(pace.record(request, 1000.0).to_bytes(), pace.to_bytes())
        self.assertEqual(len(pace.record(request, 1000.0).sent), 1)

    def test_no_other_path_method_or_origin_can_be_described(self):
        self.assertEqual({path for _, path, _ in g.ENDPOINTS.values()}, {
            "home/get-home-page-content-by-portal-url", "home/get-home-page-active-tenders",
            "home/tender-details", "home/front-end-latest-active-tenders-orgwise"})
        with self.assertRaises(TypeError):
            g.ENDPOINTS["search"] = ("POST", "activesearch/get-org-list", ())
        for endpoint in ("activesearch", "activesearch/get-org-list", "rightmenu/tenders-organisation-list",
                         "captcha/generate", "download/document", "login", "home/tender-details",
                         "Feed", "feed ", "tenderSearchByOrganisation", None, ("feed",)):
            with self.subTest(endpoint=endpoint):
                with self.assertRaises((ValueError, TypeError)):
                    g.plan(g.Pace(), SERVICE, endpoint, now=0.0)
                with self.assertRaises((ValueError, TypeError)):
                    g.Request(endpoint, s.ORIGIN, s.SERVICE)
        request = g.plan(g.Pace(), SERVICE, "detail", now=0.0, workItemId=s.work_id(1))
        for change in ({"origin": "http://etenders.demo.example"},
                       {"origin": "https://etenders.demo.example:444"},
                       {"origin": "https://etenders.demo.example/x"}, {"name": "../nicgep"},
                       {"name": "svc/activesearch"}, {"params": (("workItemId", "a/../b"),)},
                       {"params": (("workItemId", s.work_id(1)), ("captcha", "x"))},
                       {"params": ()}, {"not_before": float("nan")}, {"not_before": -1.0}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                replace(request, **change)
        for change in ({"method": "DELETE"}, {"url": "https://evil.example/"}, {"headers": ()}):
            with self.subTest(change=change), self.assertRaises(TypeError):
                replace(request, **change)
        for params in ({"org": ""}, {"org": " Demo"}, {"org": "A||B"}, {"org": "x" * 301},
                       {"org": s.ORG, "limit": 0}, {"org": s.ORG, "limit": 1001}, {"org": s.ORG, "offset": 5},
                       {"org": s.ORG, "limit": True}, {"org": s.ORG, "isCountRequest": False},
                       {"org": s.ORG, "captcha": "1"}):
            with self.subTest(params=params), self.assertRaises(ValueError):
                g.plan(g.Pace(), SERVICE, "orgwise", now=0.0, **params)

    def test_every_planned_request_is_public_same_origin_and_carries_its_headers(self):
        pace = g.Pace()
        for endpoint, offset, now in itertools.product(g.ENDPOINTS, (0, 50, 950), (0.0, 5.5, 1e9)):
            params = dict(PARAMS[endpoint], **({"offset": offset} if endpoint == "orgwise" else {}))
            request = g.plan(pace, SERVICE, endpoint, now=now, **params)
            headers = dict(request.headers)
            self.assertTrue(g.allowed(request))
            self.assertEqual(request.url, BASE + g.ENDPOINTS[endpoint][1])
            self.assertFalse(request.url.split(BASE)[1].startswith(
                ("activesearch/", "rightmenu/", "captcha/", "download/", "login")))
            self.assertEqual(headers["Referer"], s.ORIGIN + "/")
            self.assertEqual(headers.get("Content-Type"), None if request.method == "GET" else "application/json")
            self.assertEqual(request.body is None, request.method == "GET")

    def test_requests_to_one_host_are_at_least_eight_seconds_apart(self):
        pace, times = g.Pace(), []
        for now in (1000.0, 1000.0, 1003.0, 1030.0, 1031.0):
            request = g.plan(pace, SERVICE, "feed", now=now)
            pace = pace.record(request, request.not_before)
            times.append(request.not_before)
        self.assertEqual(times, [1000.0, 1008.0, 1016.0, 1030.0, 1038.0])
        early = g.plan(pace, SERVICE, "feed", now=1039.0)
        for at in (early.not_before - 0.001, 1045.9):
            with self.subTest(at=at), self.assertRaises(ValueError):
                pace.record(early, at)
        other = g.Service("https://etenders.other.example", s.SERVICE)
        future = g.plan(g.Pace(), other, "feed", now=2000.0)
        with self.assertRaises(ValueError):
            g.Pace().record(future, 1999.5)  # no earlier request to that host: only its plan time binds
        self.assertEqual(g.Pace().record(future, 2000.0).last(other.host), 2000.0)
        stale = g.plan(g.Pace(), SERVICE, "feed", now=1039.0)  # planned without the pace
        with self.assertRaises(ValueError):
            pace.record(stale, 1040.0)
        self.assertEqual(pace.record(stale, 1046.0).last(SERVICE.host), 1046.0)
        self.assertEqual(g.plan(pace, other, "feed", now=1039.0).not_before, 1039.0)

    def test_paging_stops_once_complete(self):
        done, pace = s.drive(listing(), lambda request: s.answer(request, TENDERS))
        self.assertTrue(done.complete)
        self.assertEqual([dict(r.params)["offset"] for r, _ in pace.sent], [0, 10, 20])
        self.assertEqual([at for _, at in pace.sent], [1000.0, 1008.0, 1016.0])
        self.assertIsNone(g.next_page(pace, done, now=2000.0, budget=20))

    def test_paging_stops_after_the_budget_or_once_it_cannot_complete(self):
        stuck, pace = s.drive(listing(), lambda request: (200, b""), budget=4)
        self.assertEqual((len(pace.sent), stuck.pages, stuck.complete), (4, (), False))
        self.assertEqual({dict(r.params)["offset"] for r, _ in pace.sent}, {0})
        changed = lambda r: s.answer(r, TENDERS, count=25 + dict(r.params)["offset"])
        broken, pace = s.drive(listing(), changed)
        self.assertEqual((len(pace.sent), broken.settled, broken.complete), (2, True, False))
        for budget in (0, 1001, True, 2.0):
            with self.subTest(budget=budget), self.assertRaises(ValueError):
                g.next_page(g.Pace(), listing(), now=0.0, budget=budget)
