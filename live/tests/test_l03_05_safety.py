"""L03.05 Safety and entry point: kill switch, robots.txt, per-host spacing, one run at a time,
wall cap, and a main() that prints counts and reasons only and exits 0 even when portals are skipped."""
import contextlib
import fcntl
import io
import json
import socket
import ssl

import _l03_support as s
from live import gepnic_run as run

PORTALS = {s.ORIGIN: s.portal()}
DISALLOW_DETAIL = b"User-agent: *\nDisallow: /nggepnic_home_service/home/tender-details\n"
OTHER = {s.ORIGIN: s.portal(), s.ORIGIN_B: s.portal(code="beta", orgs={s.ROADS: [101, 102]}, feed=[101])}


class Safety(s.Offline):
    def setUp(self):
        super().setUp()
        self.names = {"demo": s.ORIGIN + "/"}
        (self.dir / "state").mkdir()

    def call(self, flags=(), fabric=None, clock=None, portals=None):
        """main() with a fake transport; returns (exit code, summary doc, fabric)."""
        (self.dir / "portals.json").write_text(json.dumps(self.names if portals is None else portals))
        out, clock = io.StringIO(), clock or s.Clock()
        with contextlib.redirect_stdout(out):
            code = run.main(["--state-dir", str(self.dir / "state"), "--portals", str(self.dir / "portals.json"),
                             *flags], transport=fabric, clock=clock, sleep=clock.sleep)
        return code, json.loads(out.getvalue()), fabric

    def main(self, portals=PORTALS, *flags, clock=None):
        clock = clock or s.Clock()
        return self.call(flags, s.Fabric(portals, clock), clock)

    def fresh(self):
        for path in (self.dir / "state").glob("*"):
            path.unlink()

    def state(self):
        return {k: v for k, v in self.snapshot().items() if k not in ("portals.json", "lock")}

    def test_the_summary_has_counts_and_reasons_only(self):
        code, doc, fabric = self.main()
        self.assertEqual(code, 0)
        self.assertEqual(doc, {"status": "done", "stopped": None, "requests": 10, "portals": {"demo": {
            "status": "ok", "code": "demo", "reasons": [], "details": 3, "pages": 3, "orgs_known": 1,
            "orgs_complete": 1, "tenders": 25, "not_listed": 0,
            "coverage": "1 organisation known so far for demo; the portal's own organisation list is "
                        "captcha-gated and not used"}}})
        for title in ("Resurfacing", "Desilting", "Lakeview"):
            self.assertNotIn(title, json.dumps(doc))

    def test_the_kill_switch_stops_before_any_request(self):
        (self.dir / "state" / "STOP").write_text("")
        before = self.state()
        code, doc, fabric = self.main()
        self.assertEqual((code, fabric.log, doc["stopped"], doc["requests"]), (0, [], "kill-switch", 0))
        self.assertEqual(self.state(), before)
        (self.dir / "state" / "STOP").unlink()
        clock = s.Clock()
        fabric = s.Fabric(PORTALS, clock, hook=lambda n: (self.dir / "state" / "STOP").write_text("") if n == 3 else None)
        code, doc, fabric = self.call((), fabric, clock)  # thrown mid-run: stops at the next request
        self.assertEqual((code, len(fabric.log), doc["stopped"]), (0, 3, "kill-switch"))

    def test_the_kill_switch_is_checked_again_after_the_spacing_wait(self):
        clock = s.Clock()
        stopper = clock.sleep

        def sleep(seconds):  # the operator drops STOP while the 8 s wait runs
            (self.dir / "state" / "STOP").write_text("")
            stopper(seconds)
        clock.sleep = sleep
        code, doc, fabric = self.call((), s.Fabric(PORTALS, clock), clock)
        self.assertEqual((code, [u.rsplit("/", 1)[1] for _, u, _ in fabric.log], doc["stopped"]),
                         (0, ["robots.txt"], "kill-switch"))

    def test_robots_200_is_obeyed_404_is_open_anything_else_closes_the_portal(self):
        code, doc, fabric = self.main({s.ORIGIN: s.portal(robots=(200, DISALLOW_DETAIL))})
        self.assertNotIn("tender-details", " ".join(fabric.urls()))
        self.assertEqual((doc["portals"]["demo"]["details"], doc["portals"]["demo"]["orgs_known"]), (0, 0))
        closed = {"500": (500, b""), "timeout": TimeoutError("slow"), "tls": ssl.SSLError("bad cert"),
                  "redirect": (301, b""), "utf-16": (200, "User-agent: *\nDisallow:\n".encode("utf-16")),
                  "utf-16 without BOM": (200, "User-agent: *\n".encode("utf-16-le")),
                  "binary": (200, b"\xff\xfe\x00\x01"), "latin-1": (200, "# caf\xe9\n".encode("latin-1"))}
        for label, robots in closed.items():
            with self.subTest(label):
                self.fresh()
                code, doc, fabric = self.main({s.ORIGIN: s.portal(robots=robots)})
                rep = doc["portals"]["demo"]
                self.assertEqual((code, rep["status"], len(fabric.log), rep["reasons"][0]), (0, "skipped", 1, "robots-closed"))
        self.fresh()
        code, doc, fabric = self.main({s.ORIGIN: s.portal(robots=(200, b"User-agent: *\nDisallow: /\n"))})
        self.assertEqual((len(fabric.log), doc["portals"]["demo"]["reasons"]), (1, ["home-robots-disallow"]))

    def test_a_robots_file_with_a_byte_order_mark_is_still_obeyed(self):
        bom = b"\xef\xbb\xbf" + DISALLOW_DETAIL
        code, doc, fabric = self.main({s.ORIGIN: s.portal(robots=(200, bom))})
        self.assertEqual((doc["portals"]["demo"]["status"], doc["portals"]["demo"]["details"]), ("ok", 0))
        self.assertNotIn("tender-details", " ".join(fabric.urls()))

    def test_robots_rules_follow_the_longest_match_and_exact_tokens(self):
        rules, delay = run.robots_rules("User-agent: other\nDisallow: /\n\nUser-agent: *\nDisallow: /a\nAllow: /a/b\n"
                                        "Disallow: /*.pdf$\nDisallow:\n# c\n")
        self.assertEqual([run.robots_allows(rules, p) for p in ("/", "/a", "/a/x", "/a/b/c", "/x.pdf", "/x.pdfs")],
                         [True, False, False, True, False, True])
        self.assertEqual(delay, 0.0)
        mine, _ = run.robots_rules("User-agent: Contract-L03\nDisallow: /private\n\nUser-agent: *\nDisallow: /\n")
        self.assertEqual((run.robots_allows(mine, "/private/x"), run.robots_allows(mine, "/open")), (False, True))
        for prefix in ("contract", "contract-l03-extra", "bot"):  # only an exact token (or *) applies
            self.assertEqual(run.robots_rules(f"User-agent: {prefix}\nDisallow: /\n"), ([], 0.0))
        self.assertEqual(run.robots_rules(""), ([], 0.0))

    def test_crawl_delay_slows_a_host_down_but_never_beyond_the_cap(self):
        for text, delay in (("User-agent: *\nCrawl-delay: 20\n", 20.0), ("User-agent: *\nCrawl-delay: 3\n", 3.0),
                            ("User-agent: *\nCrawl-delay: 9999\n", 120.0), ("User-agent: *\nCrawl-delay: nan\n", 0.0),
                            ("User-agent: *\nCrawl-delay: x\n", 0.0), ("User-agent: other\nCrawl-delay: 50\n", 0.0)):
            self.assertEqual(run.robots_rules(text)[1], delay, text)
        clock = s.Clock()
        fabric = s.Fabric({s.ORIGIN: s.portal(robots=(200, b"User-agent: *\nCrawl-delay: 20\n"))}, clock)
        self.call(("--budget", "4"), fabric, clock)
        self.assertEqual([b - a for a, b in zip(fabric.times, fabric.times[1:])], [20.0, 20.0, 20.0])

    def test_portals_are_validated_before_any_request(self):
        bad = {"uppercase name": {"Demo": s.ORIGIN + "/"}, "http": {"demo": "http://etenders.demo.example/"},
               "port": {"demo": s.ORIGIN + ":8443/"}, "path": {"demo": s.ORIGIN + "/captcha"},
               "deeper app path": {"demo": s.ORIGIN + "/nicgep/app/x"}, "query": {"demo": s.ORIGIN + "/?a=1"},
               "userinfo": {"demo": "https://a@etenders.demo.example/"}, "not text": {"demo": 5},
               "duplicate origin": {"alpha": s.ORIGIN + "/", "beta": s.ORIGIN + "/nicgep/app"},
               "long name": {"d" * 81: s.ORIGIN + "/"}}
        for label, portals in bad.items():
            with self.subTest(label):
                (self.dir / "state").rmdir() if (self.dir / "state").exists() and not any((self.dir / "state").iterdir()) else None
                code, doc, fabric = self.call((), s.Fabric(PORTALS), None, portals)
                self.assertEqual((code, doc, fabric.log), (2, {"reasons": ["portals-invalid"], "status": "refused"}, []))
                self.assertFalse((self.dir / "state").exists())
        for ok in ({"demo": s.ORIGIN}, {"demo": s.ORIGIN + "/nicgep/app"}, {"demo": s.ORIGIN + "/eprocure/app"}):
            self.assertEqual(run.parse_portals(ok)["demo"][0], s.ORIGIN)

    def test_a_second_run_holds_off_while_one_is_running(self):
        with open(self.dir / "state" / "lock", "a") as held:
            fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
            before = self.state()
            code, doc, fabric = self.main()
            self.assertEqual((code, doc["status"], fabric.log), (0, "locked", []))
            self.assertEqual(self.state(), before)
        code, doc, fabric = self.main()  # the lock is released with the file
        self.assertEqual((doc["status"], doc["requests"]), ("done", 10))

    def test_spacing_survives_a_restart(self):
        self.main(PORTALS, "--budget", "3")
        persisted = s.st.load(self.dir / "state" / "hosts.json", "hosts")["etenders.demo.example"]["last"]
        clock = s.Clock()  # a new process whose clock starts before the last send
        code, doc, fabric = self.call(("--budget", "1"), s.Fabric(PORTALS, clock), clock)
        self.assertEqual((fabric.times, doc["requests"]), ([persisted + 8], 1))

    def test_portals_take_turns_to_go_first_and_a_cut_off_portal_goes_again(self):
        self.names = {"alpha": s.ORIGIN + "/", "beta": s.ORIGIN_B + "/"}
        code, doc, fabric = self.main(OTHER, "--budget", "11")  # alpha takes 10, beta's robots 1
        self.assertEqual(doc["stopped"], "budget")
        fabric = s.Fabric(OTHER)
        clock = s.Clock(s.NOW + 10_000)
        self.call(("--budget", "1"), fabric, clock)
        self.assertEqual(fabric.log[0][1], s.ORIGIN_B + "/robots.txt")  # beta was cut off, so beta goes first
        code, doc, fabric = self.call(("--budget", "60"), s.Fabric(OTHER), s.Clock(s.NOW + 20_000))
        self.assertEqual(doc["status"], "done")
        fabric = s.Fabric(OTHER)
        self.call(("--budget", "1"), fabric, s.Clock(s.NOW + 30_000))  # a clean full run: the start moves on
        self.assertEqual(fabric.log[0][1], s.ORIGIN + "/robots.txt")

    def test_caps_and_the_socket_timeout_follow_the_wall_time(self):
        code, doc, fabric = self.main(PORTALS, "--wall", "20")
        self.assertEqual((code, doc["stopped"], doc["requests"], fabric.timeouts), (0, "wall", 3, [20.0, 12.0, 4.0]))
        self.fresh()
        code, doc, fabric = self.main(PORTALS, "--wall", "16.5")
        self.assertEqual(fabric.timeouts, [16.5, 8.5, 1.0])  # never below one second
        self.fresh()
        code, doc, fabric = self.main(PORTALS, "--budget", "2")
        self.assertEqual((doc["stopped"], doc["requests"]), ("budget", 2))

    def test_unusable_limits_are_rejected(self):
        for flags in (("--budget", "0"), ("--budget", "-3"), ("--wall", "nan"), ("--wall", "inf"), ("--wall", "0"),
                      ("--details", "-1"), ("--contact", "a\nb"), ("--contact", "x" * 201)):
            with self.subTest(flags), self.assertRaises(SystemExit) as stop, contextlib.redirect_stderr(io.StringIO()):
                self.main(PORTALS, *flags)
            self.assertEqual(stop.exception.code, 2)

    def test_damaged_state_or_input_is_refused_before_any_request(self):
        self.main()
        (self.dir / "state" / "store.json").write_bytes(b"{}")
        before = self.state()
        code, doc, fabric = self.main()
        self.assertEqual((code, doc, fabric.log), (3, {"reasons": ["state-corrupt"], "status": "refused"}, []))
        self.assertEqual(self.state(), before)
        (self.dir / "portals.json").write_text("[1]")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(run.main(["--state-dir", str(self.dir / "state"), "--portals", str(self.dir / "portals.json")]), 2)

    def test_a_forged_but_sealed_state_file_is_corrupt_not_a_crash(self):
        self.main()
        forged = {"registry": {"demo": {"bad|name": {"first_seen": "x", "last_seen": "x"}}}, "cursor": {"demo": []},
                  "store": {"demo": {"2026_DEMO_100001_1": {"first_seen": "2027-01-15T08:00:00Z"}}},
                  "hosts": {"x": {"last": "now", "until": 0, "strikes": 0}}, "portals": {"origins": []}}
        for kind, data in forged.items():
            path = self.dir / "state" / f"{kind}.json"
            good = path.read_bytes()
            s.st.save(path, kind, data)  # resealed, so only the schema can catch it
            with self.subTest(kind):
                code, doc, fabric = self.main()
                self.assertEqual((code, doc["reasons"], fabric.log), (3, ["state-corrupt"], []))
            path.write_bytes(good)

    def test_a_second_run_later_on_changes_nothing_but_times(self):
        self.main()
        before, cursor = s.data(self.dir / "state"), (self.dir / "state" / "cursor.json").read_bytes()
        code, doc, fabric = self.main(PORTALS, clock=s.Clock(s.NOW + 86400))
        self.assertEqual((code, doc["portals"]["demo"]["orgs_complete"], doc["portals"]["demo"]["details"]), (0, 1, 0))
        self.assertEqual(s.data(self.dir / "state"), before)
        self.assertEqual((self.dir / "state" / "cursor.json").read_bytes(), cursor)

    def test_network_tripwire_is_active(self):
        with self.assertRaises(AssertionError):
            socket.getaddrinfo("demo-tenders.example", 443)
        (self.dir / "p.json").write_text(json.dumps({"demo": s.ORIGIN + "/"}))
        with self.assertRaises(AssertionError):  # the real transport cannot get out either
            run.main(["--state-dir", str(self.dir / "state"), "--portals", str(self.dir / "p.json")])
