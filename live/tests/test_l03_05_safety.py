"""L03.05 Safety and entry point: kill switch, robots.txt, per-host spacing, wall cap, and a
main() that prints counts and reasons only and exits 0 even when portals are skipped."""
import contextlib
import io
import json
import socket
import ssl

import _l03_support as s
from live import gepnic_run as run

PORTALS = {s.ORIGIN: s.portal()}
DISALLOW_DETAIL = b"User-agent: *\nDisallow: /nggepnic_home_service/home/tender-details\n"


class Safety(s.Offline):
    def main(self, portals, fabric=None, clock=None, *flags, home="/"):
        clock = clock or s.Clock()
        fabric = fabric or s.Fabric(portals, clock)
        (self.dir / "portals.json").write_text(json.dumps(
            {name: origin + home for name, origin in self.names.items()}) if hasattr(self, "names") else "{}")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = run.main(["--state-dir", str(self.dir / "state"), "--portals", str(self.dir / "portals.json"),
                             *flags], transport=fabric, clock=clock, sleep=clock.sleep)
        return code, json.loads(out.getvalue()), fabric, out.getvalue()

    def setUp(self):
        super().setUp()
        self.names = {"demo": s.ORIGIN}
        (self.dir / "state").mkdir()

    def test_the_summary_has_counts_and_reasons_only(self):
        code, doc, fabric, text = self.main(PORTALS)
        self.maxDiff = None
        self.assertEqual(code, 0)
        self.assertEqual(doc, {"status": "done", "stopped": None, "requests": 10, "portals": {"demo": {
            "status": "ok", "code": "demo", "reasons": [], "details": 3, "pages": 3, "orgs_known": 1,
            "orgs_complete": 1, "tenders": 25, "not_listed": 0,
            "coverage": "1 organisation known so far for demo; the portal's own organisation list is "
                        "captcha-gated and not used"}}})
        for title in ("Resurfacing", "Desilting", "Lakeview"):
            self.assertNotIn(title, text)

    def test_the_kill_switch_stops_before_any_request(self):
        (self.dir / "state" / "STOP").write_text("")
        before = self.snapshot()
        code, doc, fabric, _ = self.main(PORTALS)
        self.assertEqual((code, fabric.log, doc["stopped"], doc["requests"]), (0, [], "kill-switch", 0))
        self.assertEqual(self.snapshot() | {"portals.json": b""}, before | {"portals.json": b""})
        (self.dir / "state" / "STOP").unlink()
        clock = s.Clock()
        fabric = s.Fabric(PORTALS, clock, hook=lambda n: (self.dir / "state" / "STOP").write_text("") if n == 3 else None)
        code, doc, fabric, _ = self.main(PORTALS, fabric, clock)  # thrown mid-run: stops at the next request
        self.assertEqual((code, len(fabric.log), doc["stopped"]), (0, 3, "kill-switch"))

    def test_robots_200_is_obeyed_404_is_open_anything_else_closes_the_portal(self):
        code, doc, fabric, _ = self.main({s.ORIGIN: s.portal(robots=(200, DISALLOW_DETAIL))})
        self.assertNotIn("tender-details", " ".join(fabric.urls()))
        self.assertEqual((doc["portals"]["demo"]["details"], doc["portals"]["demo"]["orgs_known"]), (0, 0))
        for label, robots in (("500", (500, b"")), ("timeout", TimeoutError("slow")), ("tls", ssl.SSLError("bad cert")),
                              ("redirect", (301, b"")), ("disallow all", (200, b"User-agent: *\nDisallow: /\n"))):
            with self.subTest(label):
                code, doc, fabric, _ = self.main({s.ORIGIN: s.portal(robots=robots)})
                self.assertEqual(code, 0)
                if label == "disallow all":
                    self.assertEqual((len(fabric.log), doc["portals"]["demo"]["reasons"]), (1, ["home-robots-disallow"]))
                else:
                    self.assertEqual((len(fabric.log), doc["portals"]["demo"]["reasons"]), (1, ["robots-closed"]))
                self.assertEqual(doc["portals"]["demo"]["status"], "skipped")

    def test_robots_rules_follow_the_longest_match(self):
        rules = run.robots_rules("User-agent: other\nDisallow: /\n\nUser-agent: *\nDisallow: /a\nAllow: /a/b\n"
                                 "Disallow: /*.pdf$\nDisallow:\n# c\n")
        self.assertEqual([run.robots_allows(rules, p) for p in ("/", "/a", "/a/x", "/a/b/c", "/x.pdf", "/x.pdfs")],
                         [True, False, False, True, False, True])
        mine = run.robots_rules("User-agent: contract-l03\nDisallow: /private\n\nUser-agent: *\nDisallow: /\n")
        self.assertEqual((run.robots_allows(mine, "/private/x"), run.robots_allows(mine, "/open")), (False, True))
        self.assertEqual(run.robots_rules(""), [])

    def test_two_portals_on_one_host_stay_eight_seconds_apart(self):
        self.names = {"alpha": s.ORIGIN, "beta": s.ORIGIN}
        clock = s.Clock()
        fabric = s.Fabric(PORTALS, clock)
        code, doc, fabric, _ = self.main(PORTALS, fabric, clock)
        self.assertEqual((code, doc["portals"]["alpha"]["status"], doc["portals"]["beta"]["status"]), (0, "ok", "ok"))
        gaps = [b - a for a, b in zip(fabric.times, fabric.times[1:])]
        self.assertGreaterEqual(min(gaps), 8.0)
        self.assertEqual(sum(1 for u in fabric.urls() if u.endswith("robots.txt")), 1)  # robots read once per origin

    def test_the_wall_cap_ends_the_run_with_exit_zero(self):
        code, doc, fabric, _ = self.main(PORTALS, None, None, "--wall", "20")
        self.assertEqual((code, doc["stopped"], doc["requests"]), (0, "wall", 3))
        code, doc, fabric, _ = self.main(PORTALS, None, None, "--budget", "2")
        self.assertEqual((doc["stopped"], doc["requests"]), ("budget", 2))

    def test_damaged_state_or_input_is_refused_before_any_request(self):
        self.main(PORTALS)
        (self.dir / "state" / "store.json").write_bytes(b"{}")
        before = self.snapshot()
        code, doc, fabric, _ = self.main(PORTALS)
        self.assertEqual((code, doc, fabric.log), (3, {"reasons": ["state-corrupt"], "status": "refused"}, []))
        self.assertEqual(self.snapshot() | {"portals.json": b""}, before | {"portals.json": b""})
        (self.dir / "portals.json").write_text("[1]")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(run.main(["--state-dir", str(self.dir / "state"), "--portals", str(self.dir / "portals.json")]), 2)

    def test_a_second_run_with_the_same_clock_writes_nothing(self):
        self.main(PORTALS)
        before = self.snapshot()
        code, doc, fabric, _ = self.main(PORTALS)
        self.assertEqual((code, doc["portals"]["demo"]["orgs_complete"], doc["portals"]["demo"]["details"]), (0, 1, 0))
        self.assertEqual(self.snapshot(), before)

    def test_network_tripwire_is_active(self):
        with self.assertRaises(AssertionError):
            socket.getaddrinfo("demo-tenders.example", 443)
        (self.dir / "p.json").write_text(json.dumps({"demo": s.ORIGIN + "/"}))
        with self.assertRaises(AssertionError):  # the real transport cannot get out either
            run.main(["--state-dir", str(self.dir / "state"), "--portals", str(self.dir / "p.json")])
