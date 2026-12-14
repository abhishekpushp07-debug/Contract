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
    def go(self, fabric, portals=PORTALS, **caps):
        clock = s.Clock()
        r = s.make_run(self.dir, fabric, clock, **caps)
        try:
            run.run_portal(r, "demo", s.ORIGIN + "/")
        finally:
            r.save()
        return r

    def test_a_portal_is_run_in_order_to_a_complete_list(self):
        fabric = s.Fabric(PORTALS)
        r = self.go(fabric)
        self.assertEqual(kinds(fabric), ["robots.txt", "home", "get-home-page-content-by-portal-url",
                                         "get-home-page-active-tenders", "tender-details"]
                         + ["front-end-latest-active-tenders-orgwise"] * 3)
        self.assertEqual(r.report["demo"], dict(status="ok", code="demo", reasons=[], details=1, pages=3,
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
            run.run_portal(first, "demo", s.ORIGIN + "/")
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
            run.run_portal(r, "demo", s.ORIGIN + "/")
        r.save()
        orgs = lambda: [json.loads(b)["org"] for _, u, b in fabric.log if u.endswith("orgwise")]  # noqa: E731
        self.assertEqual((orgs(), r.cursor["demo"]), ([s.ROADS, s.ROADS], {"idx": 1, "listing": None}))
        fabric.log.clear()
        self.go(fabric, two, details=2)
        self.assertEqual(orgs(), [s.ORG] * 3 + [s.ROADS] * 2)

    def test_the_wall_time_cap_stops_the_run(self):
        fabric = s.Fabric(PORTALS)
        r = s.make_run(self.dir, fabric, s.Clock(), wall=30.0)
        with self.assertRaises(run.Stop) as stop:
            run.run_portal(r, "demo", s.ORIGIN + "/")
        self.assertEqual((stop.exception.args, r.ex.count), (("wall",), 4))

    def test_a_confirm_naming_another_origin_stops_with_no_further_requests(self):
        fabric = s.Fabric(PORTALS)
        self.go(fabric)
        before = self.snapshot()
        other = {s.ORIGIN: s.portal(portal_url="https://elsewhere.example/")}
        fabric = s.Fabric(other)
        r = self.go(fabric)
        self.assertEqual(kinds(fabric), ["robots.txt", "home", "get-home-page-content-by-portal-url"])
        self.assertEqual((r.report["demo"]["status"], r.report["demo"]["reasons"]), ("skipped", ["portal-url-mismatch"]))
        self.assertEqual(self.snapshot(), before)

    def test_a_replay_with_the_same_clock_writes_nothing(self):
        self.go(s.Fabric(PORTALS))
        before = self.snapshot()
        fabric = s.Fabric(PORTALS)
        self.go(fabric)
        self.assertEqual(self.snapshot(), before)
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
