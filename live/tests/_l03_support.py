"""Shared offline fixtures for the L03 tests: a network tripwire, a fake clock and a fake
transport that serves synthetic GePNIC portals. All origins, ids, titles and organisations are
invented; response shapes come from _l02_support."""
from contextlib import ExitStack
import json
from pathlib import Path
import tempfile
from unittest import TestCase
from unittest.mock import patch
from urllib.parse import urlsplit

import _l02_support as l2
from live import gepnic as g
from live import gepnic_run as run
from live import gepnic_store as st

ORIGIN, SERVICE, ORG = l2.ORIGIN, l2.SERVICE, l2.ORG
ORIGIN_B = "https://demo-tenders.example"
ROADS = "Demo Roads Department"
NOW = 1_800_000_000.0  # 2027-01-15T08:00:00Z
STAMP = "2027-01-15T08:00:00Z"

_TRIPWIRE = ("socket.socket.connect", "socket.socket.connect_ex", "socket.socket.sendto",
             "socket.create_connection", "socket.getaddrinfo")


def tripwire():
    """Make every outbound network step raise. The socket constructor is left alone."""
    stack = ExitStack()
    for target in _TRIPWIRE:
        stack.enter_context(patch(target, side_effect=AssertionError(f"network used: {target}")))
    return stack


class Offline(TestCase):
    def setUp(self):
        super().setUp()
        self.enterContext(tripwire())
        self.dir = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def snapshot(self):
        """Every file under the temp directory as bytes, to compare before and after."""
        return {p.name: p.read_bytes() for p in sorted(self.dir.rglob("*")) if p.is_file()}


def pages_of_ten():
    """Page the synthetic 25-row organisations in 10-row pages, as these older fixtures were written to do
    (their request counts, budgets and cut-offs depend on three pages). L10.07's own tests use the real 50."""
    return patch.object(g, "PAGE_LIMIT", 10)


class Clock:
    """A clock whose sleep advances it, so nothing ever really waits."""
    def __init__(self, start=NOW):
        self.t, self.slept = start, []

    def __call__(self):
        return self.t

    def sleep(self, seconds):
        self.slept.append(seconds)
        self.t += seconds


def request(endpoint, origin=ORIGIN, at=0.0, **params):
    names = g.ENDPOINTS[endpoint][2]
    return g.Request(endpoint, origin, SERVICE, tuple((n, params[n]) for n in names), at)


def keys(code="demo"):
    return dict(source_key=f"gepnic:{code}", tenant=code)


def detail_outcome(n=1, org=ORG, code="demo", origin=ORIGIN):
    chain = {"orgChain": f"{org}||North Circle||Works Division"}
    return g.read_detail(request("detail", origin, workItemId=l2.work_id(n)), 200,
                         l2.detail(n, details=chain), **keys(code))


def page_outcome(numbers, org=ORG, offset=0, count=None, code="demo", origin=ORIGIN):
    rows = [l2.org_row(n, org=org) for n in numbers]
    req = request("orgwise", origin, limit=10, offset=offset, isCountRequest=True, org=org)
    return g.read_page(req, 200, l2.org_page(rows, len(rows) if count is None else count), **keys(code))


def listing_of(numbers, org=ORG, lie_at=None, code="demo", origin=ORIGIN):
    """An organisation's listing built from its pages; `lie_at` makes tendersCount rise there."""
    listing = g.Listing(f"gepnic:{code}", code, g.Service(origin, SERVICE), org, 10)  # 10-row pages keep fixtures small
    pages = []
    for offset in range(0, max(len(numbers), 1), 10):
        count = len(numbers) + (1 if lie_at is not None and offset >= lie_at else 0)
        pages.append(page_outcome(numbers[offset:offset + 10], org, offset, count, code, origin))
        listing = listing.add(pages[-1])
    return listing, pages


def feed_outcome(numbers=(1, 2), code="demo"):
    return g.read_feed(request("feed"), 200, l2.feed([l2.feed_row(n) for n in numbers]), **keys(code))


def portal(**changes):
    return dict(orgs={ORG: list(range(1, 26))}, feed=list(range(1, 11)), code="demo") | changes


def make_run(dirpath, fabric, clock, *, budget=100, wall=3600.0, details=1):
    return run.Run(dirpath, run.Executor(fabric, clock, clock.sleep, clock), budget=budget, wall=wall, details=details)


def data(root):
    """The registry, store, cursor and origin bindings with every last_seen and the rotation start removed: what must
    not change when the same portal is read again on a later day."""
    from live import gepnic_store as st

    def bare(value):
        if isinstance(value, dict):
            return {k: bare(v) for k, v in value.items() if k not in ("last_seen", "start")}
        return value
    return {name: bare(st.load(Path(root) / f"{name}.json", name)) for name in ("registry", "store", "cursor", "portals")}


class Fabric:
    """A fake transport for several synthetic portals. `portals` maps an origin to a dict with
    orgs (name -> work item numbers), feed (numbers), code, portal_url, robots (status, body, or an exception to raise),
    home status, home_path, status (endpoint -> forced HTTP status) and lie_from (offset from which tendersCount is one too high). Every call is logged."""
    def __init__(self, portals, clock=None, hook=None):
        self.portals, self.log, self.clock, self.hook, self.times = portals, [], clock, hook, []
        self.timeouts = []

    def __call__(self, method, url, headers, body, timeout=None):
        self.log.append((method, url, body.decode() if body else None))
        self.times.append(self.clock() if self.clock else None)
        self.timeouts.append(timeout)
        if self.hook:
            self.hook(len(self.log))
        parts = urlsplit(url)
        origin, path = f"{parts.scheme}://{parts.netloc}", parts.path
        cfg = self.portals[origin]
        if path == "/robots.txt":
            robots = cfg.get("robots", (404, b""))
            if isinstance(robots, Exception):
                raise robots
            return robots
        if path in run.HOMES:  # the real portals keep warName on /nicgep/app, not on the Vue index
            if path != cfg.get("home_path", "/"):
                return 200, b"<html><body>index</body></html>"
            return cfg.get("home", 200), l2.home_page(SERVICE + "/")
        if dict(headers).get("Referer") != origin + "/":
            return 403, b"{}"
        endpoint = path.rsplit("/", 1)[1]
        if endpoint in cfg.get("status", {}):
            return cfg["status"][endpoint], b""
        doc = json.loads(body) if body else {}
        owner = {n: org for org, ns in cfg["orgs"].items() for n in ns}
        if endpoint == "get-home-page-content-by-portal-url":
            return 200, l2.portal_content(cfg.get("portal_url", origin + "/"), cfg.get("code", "demo"))
        if endpoint == "get-home-page-active-tenders":
            return 200, l2.feed([l2.feed_row(n) for n in cfg["feed"]])
        if endpoint == "tender-details":
            n = next(n for n in owner if l2.work_id(n) == doc["workItemId"])
            return 200, l2.detail(n, details={"orgChain": f"{owner[n]}||North Circle||Works Division"})
        org, offset = doc["org"], doc["offset"]
        rows = [l2.org_row(n, org=org) for n in cfg["orgs"][org]]
        count = len(rows) + (1 if offset >= cfg.get("lie_from", 10**9) else 0)
        return 200, l2.org_page(rows[offset:offset + doc["limit"]], count)

    def urls(self, what=""):
        return [url for _, url, _ in self.log if what in url]
