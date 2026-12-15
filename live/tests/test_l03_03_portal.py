"""L03.03 Portal run: discover, confirm, feed, a few details, then known organisations' lists
round-robin under a request budget and a wall-time cap, resuming where the last run stopped."""
import json
import socket

import _l03_support as s
from live import gepnic_run as run
from live import gepnic_store as st

PORTALS = {s.ORIGIN: s.portal()}


def kinds(fabric):
    return [u.rsplit("/", 1)[1] or "home" for _, u, _ in fabric.log]


class PortalRun(s.Offline):
    def setUp(self):
        super().setUp()
        self.enterContext(s.pages_of_ten())

    def go(self, fabric, portals=PORTALS, **caps):
        clock = s.Clock(caps.pop("start", s.NOW))
        r = s.make_run(self.dir, fabric, clock, **caps)
        try:
            run.run_portal(r, "demo", s.ORIGIN, "/")
        finally:
            r.save()
        return r

    def test_a_portal_is_run_in_order_to_a_complete_list(self):
        fabric = s.Fabric(PORTALS)
        r = self.go(fabric)
        self.assertEqual(kinds(fabric), ["robots.txt", "home", "get-home-page-content-by-portal-url",
                                         "get-home-page-active-tenders", "tender-details"]
                         + ["front-end-latest-active-tenders-orgwise"] * 3)
        self.assertEqual(r.report["demo"], dict(status="ok", code="demo", reasons=[], details=1, backfilled=0, pages=3,
                                                orgs_known=1, orgs_complete=1))
        self.assertEqual(r.registry, {"demo": {s.ORG: {"first_seen": "2027-01-15T08:00:32Z", "last_seen": "2027-01-15T08:00:56Z"}}})
        offsets = [json.loads(b)["offset"] for _, u, b in fabric.log if u.endswith("orgwise")]
        self.assertEqual(offsets, [0, 10, 20])
        self.assertEqual([at for _, at in r.ex.pace.sent], [s.NOW + 8 * n for n in range(2, 8)])
        self.assertEqual(st.load(self.dir / "cursor.json", "cursor")["demo"]["idx"], 0)

    def test_the_budget_stops_cleanly_and_the_next_run_continues(self):
        fabric = s.Fabric(PORTALS)
        clock = s.Clock()
        first = s.make_run(self.dir, fabric, clock, budget=7)
        with self.assertRaises(run.Stop) as stop:
            run.run_portal(first, "demo", s.ORIGIN, "/")
        first.save()
        self.assertEqual((stop.exception.args, first.ex.count, first.report["demo"]["pages"]), (("budget",), 7, 2))
        saved = st.load(self.dir / "cursor.json", "cursor")["demo"]
        self.assertEqual([p[0] for p in saved["listing"]["pages"]], [0, 10])
        fabric.log.clear()
        second = self.go(fabric)
        self.assertEqual([json.loads(b)["offset"] for _, u, b in fabric.log if u.endswith("orgwise")], [20])
        self.assertNotIn("tender-details", kinds(fabric))  # nothing new to read in detail
        self.assertEqual((second.report["demo"]["orgs_complete"], second.cursor["demo"]["listing"]), (1, None))

    def test_organisations_are_visited_round_robin_with_a_persisted_cursor(self):
        two = {s.ORIGIN: s.portal(orgs={s.ORG: list(range(1, 26)), s.ROADS: list(range(101, 113))}, feed=[1, 101])}
        fabric = s.Fabric(two)
        r = s.make_run(self.dir, fabric, s.Clock(), budget=8, details=2)
        with self.assertRaises(run.Stop):
            run.run_portal(r, "demo", s.ORIGIN, "/")
        r.save()
        orgs = lambda: [json.loads(b)["org"] for _, u, b in fabric.log if u.endswith("orgwise")]  # noqa: E731
        self.assertEqual((orgs(), r.cursor["demo"]), ([s.ROADS, s.ROADS], {"idx": 1, "listing": None}))
        fabric.log.clear()
        self.go(fabric, two, details=2)
        self.assertEqual(orgs(), [s.ORG] * 3 + [s.ROADS] * 2)

    def test_a_stale_cursor_never_marks_absence(self):
        cfg = s.portal()
        fabric = s.Fabric({s.ORIGIN: cfg})
        self.go(fabric)
        first = s.make_run(self.dir, fabric, s.Clock(s.NOW + 86400), budget=6)
        with self.assertRaises(run.Stop):  # cut off after offsets 0 and 10
            run.run_portal(first, "demo", s.ORIGIN, "/")
        first.save()
        cfg["orgs"][s.ORG] = list(range(6, 31))  # days later 1..5 closed and 26..30 opened; count still 25
        cfg["feed"] = list(range(6, 16))
        later = self.go(fabric, start=s.NOW + 5 * 86400)
        self.assertEqual(later.report["demo"]["orgs_complete"], 1)
        self.assertIn("absence-not-inferred", later.report["demo"]["reasons"])
        self.assertEqual([e["not_listed_since"] for e in later.store["demo"].values() if e["not_listed_since"]], [])
        self.go(fabric, start=s.NOW + 9 * 86400)  # a fresh, fully fetched list may mark 1..5
        marked = sorted(int(t.split("_")[2]) - 100000 for t, e in later.store["demo"].items() if e["not_listed_since"])
        self.assertEqual(marked, [])  # that run's own store is in memory; reload below
        store = s.st.load(self.dir / "store.json", "store")["demo"]
        self.assertEqual(sorted(int(t.split("_")[2]) - 100000 for t, e in store.items() if e["not_listed_since"]),
                         [1, 2, 3, 4, 5])

    def test_a_portal_code_held_by_another_origin_is_refused_without_a_change(self):
        both = {s.ORIGIN: s.portal(), s.ORIGIN_B: s.portal(orgs={s.ORG: list(range(1, 21))}, feed=[1, 2])}
        fabric = s.Fabric(both)
        r = s.make_run(self.dir, fabric, s.Clock())
        run.run_portal(r, "a", s.ORIGIN, "/")
        r.save()
        before, seen = s.data(self.dir), len(fabric.log)
        rep = run.run_portal(r, "b", s.ORIGIN_B, "/")
        self.assertEqual((rep["status"], rep["reasons"], len(fabric.log) - seen), ("skipped", ["code-held-by-another-origin"], 3))
        r.save()
        self.assertEqual(s.data(self.dir), before)

    def test_the_home_page_may_live_on_the_known_app_paths_only(self):
        for path in ("/nicgep/app", "/eprocure/app"):
            fabric = s.Fabric({s.ORIGIN: s.portal(home_path=path)})
            r = s.make_run(self.dir, fabric, s.Clock())
            rep = run.run_portal(r, "demo", s.ORIGIN, path)
            self.assertEqual(rep["status"], "ok", path)
            self.assertIn(s.ORIGIN + path, fabric.urls())
            for stale in self.dir.glob("*.json"):
                stale.unlink()
        fabric = s.Fabric({s.ORIGIN: s.portal(home_path="/nicgep/app")})  # asked at "/", which has no warName
        rep = run.run_portal(s.make_run(self.dir, fabric, s.Clock()), "demo", s.ORIGIN, "/")
        self.assertEqual((rep["status"], rep["reasons"]), ("skipped", ["no-service-name"]))

    def test_a_struggling_host_is_left_alone_until_its_back_off_ends(self):
        down = {s.ORIGIN: s.portal(status={"get-home-page-active-tenders": 503})}
        fabric = s.Fabric(down)
        r = self.go(fabric)
        self.assertEqual((r.report["demo"]["status"], r.report["demo"]["reasons"], len(fabric.log)), ("backoff", ["feed-unknown", "backoff"], 4))
        before = s.data(self.dir)
        fabric = s.Fabric(PORTALS)
        r = self.go(fabric, start=s.NOW + 600)  # still inside the 30 minutes
        self.assertEqual((fabric.log, r.report["demo"]["reasons"]), ([], ["backoff"]))
        self.assertEqual(s.data(self.dir), before)
        r = self.go(fabric, start=s.NOW + 3600)
        self.assertEqual((r.report["demo"]["status"], r.report["demo"]["orgs_complete"]), ("ok", 1))

    def test_a_cursor_listing_for_another_service_organisation_or_tenant_is_not_resumed(self):
        listing, _ = s.listing_of(list(range(1, 11)) + [11], lie_at=None)
        saved = {"idx": 0, "listing": json.loads(listing.to_bytes())}
        service = listing.service
        self.assertEqual(run._resume(saved, service, "gepnic:demo", "demo", s.ORG).pages, listing.pages)
        for label, args in (("org", (service, "gepnic:demo", "demo", s.ROADS)),
                            ("tenant", (service, "gepnic:other", "other", s.ORG)),
                            ("service", (s.g.Service(s.ORIGIN_B, s.SERVICE), "gepnic:demo", "demo", s.ORG))):
            with self.subTest(label):
                self.assertEqual(run._resume(saved, *args).pages, ())
        for junk in ({"idx": 0, "listing": {"rows": 5}}, {"idx": 0, "listing": None}, {}):
            self.assertEqual(run._resume(junk, service, "gepnic:demo", "demo", s.ORG).pages, ())

    def test_saved_host_state_is_clamped_so_a_bad_clock_cannot_lock_a_host_out(self):
        far = s.NOW + 10**9
        st.save(self.dir / "hosts.json", "hosts", {"etenders.demo.example": {
            "last": far, "until": 0.0, "strikes": 99, "delay": 1e9}})
        clamped = s.make_run(self.dir, s.Fabric(PORTALS), s.Clock()).hosts["etenders.demo.example"]
        self.assertEqual(clamped, {"last": s.NOW, "until": 0.0, "strikes": 10, "delay": 120.0})
        st.save(self.dir / "hosts.json", "hosts", {"etenders.demo.example": {"last": 0.0, "until": far, "strikes": 1}})
        held = s.make_run(self.dir, s.Fabric(PORTALS), s.Clock()).hosts["etenders.demo.example"]
        self.assertEqual(held["until"], s.NOW + 86400)  # a back-off is never longer than a day
        st.save(self.dir / "hosts.json", "hosts", {"etenders.demo.example": {
            "last": far, "until": 0.0, "strikes": 99, "delay": 1e9}})
        fabric = s.Fabric(PORTALS)
        r = self.go(fabric)
        self.assertEqual((r.report["demo"]["status"], r.report["demo"]["orgs_complete"]), ("ok", 1))
        saved = st.load(self.dir / "hosts.json", "hosts")["etenders.demo.example"]
        self.assertEqual((saved["strikes"], saved["until"], saved.get("delay")), (0, 0.0, None))
        self.assertLessEqual(saved["last"], s.NOW + 3600)
        probe = s.make_run(self.dir, s.Fabric(PORTALS), s.Clock())
        probe.ex.hosts["h.example"] = {"last": 0.0, "until": 0.0, "strikes": 0}
        with self.assertRaises(run.HostDown):  # a host not ready for over MAX_WAIT is left for the others
            probe.check(s.NOW + 1000, "h.example")

    def test_a_crawl_delay_is_kept_per_host(self):
        fabric = s.Fabric({s.ORIGIN: s.portal(robots=(200, b"User-agent: *\nCrawl-delay: 20\n"))})
        with self.assertRaises(run.Stop):
            self.go(fabric, budget=3)  # robots, home, portal ... then the budget
        self.assertEqual(st.load(self.dir / "hosts.json", "hosts")["etenders.demo.example"]["delay"], 20.0)

    def test_a_zero_crawl_delay_or_a_404_clears_a_saved_delay(self):
        for label, robots in (("404", (404, b"")), ("zero", (200, b"User-agent: *\nCrawl-delay: 0\n")),
                              ("none", (200, b"User-agent: *\nDisallow: /nothing\n"))):
            with self.subTest(label):
                st.save(self.dir / "hosts.json", "hosts", {"etenders.demo.example": {
                    "last": 0.0, "until": 0.0, "strikes": 0, "delay": 90.0}})
                with self.assertRaises(run.Stop):
                    self.go(s.Fabric({s.ORIGIN: s.portal(robots=robots)}), budget=2)
                self.assertNotIn("delay", st.load(self.dir / "hosts.json", "hosts")["etenders.demo.example"])
        st.save(self.dir / "hosts.json", "hosts", {"etenders.demo.example": {
            "last": 0.0, "until": 0.0, "strikes": 0, "delay": 90.0}})
        self.go(s.Fabric({s.ORIGIN: s.portal(robots=(500, b""))}))  # an unreadable robots.txt changes nothing
        self.assertEqual(st.load(self.dir / "hosts.json", "hosts")["etenders.demo.example"]["delay"], 90.0)

    def test_each_send_time_is_saved_at_once_not_only_at_the_end(self):
        r = s.make_run(self.dir, s.Fabric(PORTALS), s.Clock())
        r.ex.get_page(s.ORIGIN, "/robots.txt")  # no save() call: a crash now must not lose the spacing
        self.assertEqual(st.load(self.dir / "hosts.json", "hosts"),
                         {"etenders.demo.example": {"last": s.NOW, "until": 0.0, "strikes": 0}})

    def test_the_wall_time_cap_stops_the_run(self):
        fabric = s.Fabric(PORTALS)
        r = s.make_run(self.dir, fabric, s.Clock(), wall=30.0)
        with self.assertRaises(run.Stop) as stop:
            run.run_portal(r, "demo", s.ORIGIN, "/")
        self.assertEqual((stop.exception.args, r.ex.count), (("wall",), 4))

    def test_a_confirm_naming_another_origin_stops_with_no_further_requests(self):
        fabric = s.Fabric(PORTALS)
        self.go(fabric)
        before = s.data(self.dir)
        other = {s.ORIGIN: s.portal(portal_url="https://elsewhere.example/")}
        fabric = s.Fabric(other)
        r = self.go(fabric)
        self.assertEqual(kinds(fabric), ["robots.txt", "home", "get-home-page-content-by-portal-url"])
        self.assertEqual((r.report["demo"]["status"], r.report["demo"]["reasons"]), ("skipped", ["portal-url-mismatch"]))
        self.assertEqual(s.data(self.dir), before)

    def test_a_replay_on_a_later_day_changes_only_last_seen(self):
        self.go(s.Fabric(PORTALS))
        before, files = s.data(self.dir), self.snapshot()
        fabric = s.Fabric(PORTALS)
        self.go(fabric, start=s.NOW + 86400)
        self.assertEqual(s.data(self.dir), before)
        self.assertEqual(self.snapshot()["cursor.json"], files["cursor.json"])
        self.assertEqual(kinds(fabric).count("front-end-latest-active-tenders-orgwise"), 3)

    def test_only_the_public_endpoints_are_used(self):
        fabric = s.Fabric(PORTALS)
        self.go(fabric)
        for _, url, _ in fabric.log:
            self.assertRegex(url, r"^https://etenders\.demo\.example/(robots\.txt|nggepnic_home_service/home/"
                                  r"(get-home-page-content-by-portal-url|get-home-page-active-tenders|"
                                  r"tender-details|front-end-latest-active-tenders-orgwise))?$")

    def test_network_tripwire_is_active(self):
        with self.assertRaises(AssertionError):
            socket.getaddrinfo("demo-tenders.example", 443)
