"""Group check L03: two synthetic portals end to end through main(), then a replay, a kill
switch, and the same bytes under different hash seeds."""
import contextlib
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import socket

import _l03_support as s
from live import gepnic_run as run
from live import gepnic_store as st

# Portal A lists one organisation consistently. Portal B's second page says tendersCount is one
# higher, so its list can never be complete: nothing is inferred from it.
PORTALS = {
    s.ORIGIN: s.portal(code="alpha"),
    s.ORIGIN_B: s.portal(code="beta", orgs={s.ROADS: list(range(101, 116))}, feed=[101, 102, 103], lie_from=10),
}
HERE = Path(__file__).resolve().parent


def execute(root, flags=(), clock=None, fabric=None):
    clock = clock or s.Clock()
    fabric = fabric or s.Fabric(PORTALS, clock)
    root.joinpath("portals.json").write_text(json.dumps({"alpha": s.ORIGIN + "/", "beta": s.ORIGIN_B + "/"}))
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = run.main(["--state-dir", str(root / "state"), "--portals", str(root / "portals.json"), *flags],
                        transport=fabric, clock=clock, sleep=clock.sleep)
    return code, json.loads(out.getvalue()), fabric


def state_bytes(root):
    return {p.name: p.read_bytes() for p in sorted((root / "state").glob("*.json"))}


class GroupCheck(s.Offline):
    def setUp(self):
        super().setUp()
        self.enterContext(s.pages_of_ten())

    def test_two_portals_end_to_end(self):
        code, doc, fabric = execute(self.dir)
        alpha, beta = doc["portals"]["alpha"], doc["portals"]["beta"]
        self.assertEqual((code, doc["status"], doc["requests"]), (0, "done", 19))
        self.assertEqual((alpha["orgs_complete"], alpha["tenders"], alpha["reasons"]), (1, 25, []))
        self.assertEqual((beta["orgs_complete"], beta["tenders"], beta["reasons"]), (0, 15, ["listing-incomplete"]))
        self.assertEqual(alpha["coverage"], "1 organisation known so far for alpha; the portal's own "
                                            "organisation list is captcha-gated and not used")
        registry = st.load(self.dir / "state" / "registry.json", "registry")
        self.assertEqual({c: list(o) for c, o in registry.items()}, {"alpha": [s.ORG], "beta": [s.ROADS]})
        store = st.load(self.dir / "state" / "store.json", "store")
        self.assertEqual((len(store["alpha"]), len(store["beta"])), (25, 15))
        self.assertTrue(all(e["not_listed_since"] is None for e in store["beta"].values()))
        for method, url, body in fabric.log:  # only public endpoints, nothing captcha-gated
            self.assertRegex(url, r"/(robots\.txt|nggepnic_home_service/home/(get-home-page-content-by-portal-url|"
                                  r"get-home-page-active-tenders|tender-details|front-end-latest-active-tenders-orgwise))?$")
        for host in ("etenders.demo.example", "demo-tenders.example"):
            times = [t for t, (_, url, _) in zip(fabric.times, fabric.log) if host in url]
            self.assertGreaterEqual(min(b - a for a, b in zip(times, times[1:])), 8.0)

    def test_an_identical_second_run_writes_nothing_new(self):
        execute(self.dir)
        before = s.data(self.dir / "state")
        code, doc, _ = execute(self.dir)
        self.assertEqual((code, doc["portals"]["alpha"]["orgs_complete"], doc["portals"]["alpha"]["details"]), (0, 1, 0))
        self.assertEqual(s.data(self.dir / "state"), before)  # only last_seen and send times move
        later = s.Clock(s.NOW + 86400)  # a day on, the same tenders: only last_seen moves
        execute(self.dir, clock=later)
        after = st.load(self.dir / "state" / "store.json", "store")
        first = after["alpha"]["2026_DEMO_100001_1"]
        self.assertEqual((first["first_seen"], first["last_changed"], first["previous"]), (
            "2027-01-15T08:00:32Z", "2027-01-15T08:00:32Z", []))
        self.assertGreater(first["last_seen"], first["first_seen"])
        self.assertEqual(len(after["alpha"]), 25)

    def test_a_vanished_tender_is_marked_not_deleted(self):
        execute(self.dir)
        gone = {**PORTALS, s.ORIGIN: s.portal(code="alpha", orgs={s.ORG: list(range(1, 25))})}
        clock = s.Clock(s.NOW + 86400)
        execute(self.dir, clock=clock, fabric=s.Fabric(gone, clock))
        entry = st.load(self.dir / "state" / "store.json", "store")["alpha"]["2026_DEMO_100025_1"]
        self.assertRegex(entry["not_listed_since"], r"^2027-01-16T08:\d\d:\d\dZ$")
        # an incomplete listing of the same portal after that implies nothing about absence
        broken = {**PORTALS, s.ORIGIN: s.portal(code="alpha", orgs={s.ORG: list(range(1, 24))}, lie_from=10)}
        before = st.load(self.dir / "state" / "store.json", "store")["alpha"]
        clock = s.Clock(s.NOW + 2 * 86400)
        execute(self.dir, clock=clock, fabric=s.Fabric(broken, clock))
        after = st.load(self.dir / "state" / "store.json", "store")["alpha"]
        self.assertEqual({t: e["not_listed_since"] for t, e in after.items()},
                         {t: e["not_listed_since"] for t, e in before.items()})

    def test_with_the_kill_switch_nothing_is_sent_and_nothing_written(self):
        (self.dir / "state").mkdir()
        (self.dir / "state" / "STOP").write_text("")
        code, doc, fabric = execute(self.dir)
        self.assertEqual((code, fabric.log, doc["stopped"]), (0, [], "kill-switch"))
        self.assertEqual(state_bytes(self.dir), {})

    def test_state_bytes_do_not_depend_on_the_hash_seed(self):
        digests = set()
        for seed in ("0", "1", "4242"):
            root = self.dir / f"seed{seed}"
            root.mkdir()
            code = ("import sys; sys.path[:0] = [sys.argv[1], sys.argv[2]]\n"
                    "from pathlib import Path\nimport test_check_l03 as t\n"
                    "import contextlib, io\n"
                    "with contextlib.redirect_stdout(io.StringIO()):\n    t.execute(Path(sys.argv[3]))\n"
                    "import hashlib\nprint(hashlib.sha256(b''.join(t.state_bytes(Path(sys.argv[3])).values())).hexdigest())\n")
            done = subprocess.run([sys.executable, "-B", "-c", code, str(HERE), str(HERE.parent.parent), str(root)],
                                  env={**os.environ, "PYTHONHASHSEED": seed}, capture_output=True, text=True, timeout=120,
                                  check=False)
            self.assertEqual(done.returncode, 0, done.stderr)
            digests.add(done.stdout.strip())
        self.assertEqual(len(digests), 1)

    def test_network_tripwire_is_active(self):
        with self.assertRaises(AssertionError):
            socket.getaddrinfo("demo-tenders.example", 443)
        with socket.socket() as sock, self.assertRaises(AssertionError):
            sock.connect(("192.0.2.1", 443))
