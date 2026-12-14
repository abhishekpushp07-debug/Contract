"""GePNIC executor and portal run. This is the only module that can reach the network, and only
through an injectable transport: transport(method, url, headers, body) -> (status, body)."""
from collections import namedtuple
import http.client
import json
from pathlib import Path
import re
import ssl
import time
import urllib.error
import urllib.request
from urllib.parse import urlsplit

from live import gepnic as g
from live import gepnic_store as st

TIMEOUT = 30.0  # seconds for one request
MAX_WAIT = 300.0  # a planned time further ahead than this is not a plan
AGENT = "contract-l03 (public tender research; contact via the project repository)"
Reply = namedtuple("Reply", "status body refusal")  # refusal is None or a short reason


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None  # a 3xx then surfaces as an HTTPError, never followed


def make_opener():
    """TLS verification on, no redirects, no cookie processor."""
    return urllib.request.build_opener(
        _NoRedirect, urllib.request.HTTPSHandler(context=ssl.create_default_context()))


def default_transport(method, url, headers, body, opener=None):
    """One request, at most MAX_BODY + 1 bytes read, 30 s timeout. Redirects are not followed."""
    sent = urllib.request.Request(url, data=body, method=method,
                                  headers=dict(headers) | {"User-Agent": AGENT})
    try:
        with (opener or make_opener()).open(sent, timeout=TIMEOUT) as response:
            return response.status, response.read(g.MAX_BODY + 1)
    except urllib.error.HTTPError as error:
        try:
            return error.code, error.read(g.MAX_BODY + 1)
        finally:
            error.close()


class Executor:
    """Sends only allowlisted L02 Requests (plus the two plain GETs a portal run needs), never
    before the planned time, and records the actual send time in its Pace."""
    PLAIN = ("/", "/robots.txt")

    def __init__(self, transport=default_transport, clock=time.time, sleep=time.sleep):
        self.transport, self.clock, self.sleep = transport, clock, sleep
        self.pace, self.last, self.count = g.Pace(), {}, 0

    def free_at(self, host):
        """Earliest time any request to `host` may leave: SPACING after the last, plain or not."""
        return self.last[host] + g.SPACING if host in self.last else 0.0

    def _wait(self, host, planned):
        target = max(planned, self.free_at(host))
        while (now := self.clock()) < target:
            self.sleep(target - now)
        self.last[host], self.count = now, self.count + 1
        return now

    def _call(self, args):
        try:
            status, body = self.transport(*args)
        except (OSError, ValueError, http.client.HTTPException) as error:  # timeout, TLS, DNS, reset
            return Reply(None, b"", f"transport-error:{type(error).__name__}")
        if type(status) is not int or not isinstance(body, bytes):
            return Reply(None, b"", "transport-malformed")
        if 300 <= status < 400:
            return Reply(status, b"", "redirect")
        if len(body) > g.MAX_BODY:
            return Reply(status, b"", "oversize")
        return Reply(status, body, None)

    def send(self, request):
        """Refused (no send) unless the request is intact, planned after the host's last send."""
        if not g.allowed(request):
            return Reply(None, b"", "not-allowed")
        last = self.pace.last(request.host)
        if (last is not None and request.not_before < last + g.SPACING) \
                or request.not_before > self.clock() + MAX_WAIT:
            return Reply(None, b"", "unplanned")
        at = self._wait(request.host, request.not_before)
        self.pace = self.pace.record(request, at)
        return self._call((request.method, request.url, request.headers, request.body))

    def get_page(self, origin, path):
        """GET the home page or robots.txt of a portal origin: the two things L02 cannot describe."""
        g.Service(origin, "probe")
        if path not in self.PLAIN:
            raise ValueError("only / and /robots.txt can be fetched")
        self._wait(origin[len("https://"):], 0.0)
        return self._call(("GET", origin + path, (("Accept", "*/*"),), None))


# L03.03 Portal run.

class Stop(Exception):
    """The whole run ends cleanly: budget, wall time (and, from L03.05, the kill switch)."""


class Run:
    def __init__(self, state_dir, executor, *, budget, wall, details=3):
        self.dir, self.ex, self.budget, self.wall, self.details = Path(state_dir), executor, budget, wall, details
        self.t0 = executor.clock()
        self.registry = st.load(self.dir / "registry.json", "registry")
        self.cursor = st.load(self.dir / "cursor.json", "cursor")
        self.store = st.load(self.dir / "store.json", "store")
        self.report = {}

    def now(self):
        return st.utc(self.ex.clock())

    def check(self, planned=0.0):
        if self.ex.count >= self.budget:
            raise Stop("budget")
        if self.ex.clock() >= self.t0 + self.wall or planned >= self.t0 + self.wall:
            raise Stop("wall")

    def save(self):
        st.save(self.dir / "registry.json", "registry", self.registry)
        st.save(self.dir / "cursor.json", "cursor", self.cursor)
        st.save(self.dir / "store.json", "store", self.store)


def _get(run, origin, path):
    run.check(run.ex.free_at(origin[len("https://"):]))
    return run.ex.get_page(origin, path)


def _ask(run, make):
    """Plan with `make(now)`, check the caps, send. Returns (request, reply)."""
    run.check()
    request = make(run.ex.clock())
    if request is None:
        return None, Reply(None, b"", "nothing-to-ask")
    run.check(max(request.not_before, run.ex.free_at(request.host)))
    return request, run.ex.send(request)


class _Skip(Exception):
    """This portal is skipped for the reasons it carries; the run goes on."""


def _page(run, origin):
    reply = _get(run, origin, "/")
    if reply.refusal or reply.status != 200:
        raise _Skip(f"home-{reply.refusal or reply.status}")
    return reply


def _origin(home):
    parts = urlsplit(home)
    if not (parts.scheme == "https" and parts.hostname and parts.path in ("", "/") and not (
            parts.port or parts.username or parts.query or parts.fragment)):
        raise ValueError("a portal home URL is https://host/ only")
    g.Service("https://" + parts.hostname, "probe")
    return "https://" + parts.hostname


def _revive(saved):
    """A paused Listing from its cursor entry."""
    rows = tuple(g.Row(**(r | dict(org_chain=tuple(r["org_chain"]) if r["org_chain"] else None,
                                   unknown=tuple(map(tuple, r["unknown"])))))
                 for r in saved["rows"])
    return g.Listing(**(saved | dict(service=g.Service(**saved["service"]), rows=rows,
                                     pages=tuple(map(tuple, saved["pages"])),
                                     reasons=tuple(saved["reasons"]))))


def _resume(cursor, service, key, code, org):
    try:
        listing = _revive(cursor["listing"])
        if (listing.service, listing.org, listing.tenant) == (service, org, code):
            return listing
    except (TypeError, KeyError, ValueError):
        pass
    return g.Listing(key, code, service, org)


def run_portal(run, name, home):
    """One portal: discover, confirm, feed, a few details, then known organisations' lists."""
    rep = run.report[name] = dict(status="skipped", reasons=[], details=0, pages=0, orgs_known=0,
                                  orgs_complete=0)

    def skip(*reasons):
        rep["reasons"] += reasons
        return rep

    try:
        origin = _origin(home)
        found = g.discover(_page(run, origin).body, origin=origin, source_key=f"gepnic:{name}", tenant=name)
    except ValueError as error:
        return skip(f"bad-portal:{error}")
    except _Skip as why:
        return skip(*why.args)
    if found.service is None:
        return skip(*found.reasons)
    request, reply = _ask(run, lambda now: g.plan(run.ex.pace, found.service, "portal", now=now))
    if reply.refusal:
        return skip("portal-" + reply.refusal)
    found = g.confirm(found, request, reply.status, reply.body)
    if found.service is None:
        return skip(*found.reasons)
    service, code = found.service, found.code
    key, rep["status"] = f"gepnic:{code}", "ok"
    cur = run.cursor.setdefault(code, {"idx": 0, "listing": None})

    request, reply = _ask(run, lambda now: g.plan(run.ex.pace, service, "feed", now=now))
    feed = None if reply.refusal else g.read_feed(request, reply.status, reply.body, source_key=key, tenant=code)
    if feed is None or feed.coverage == "unknown":
        rep["reasons"] += [("feed-" + reply.refusal) if feed is None else "feed-unknown"]
    else:
        known = st.work_items(run.store, code)
        for row in [r for r in feed.rows if r.work_item_id not in known][:run.details]:
            request, reply = _ask(run, lambda now: g.plan(run.ex.pace, service, "detail", now=now,
                                                          workItemId=row.work_item_id))
            out = None if reply.refusal else g.read_detail(request, reply.status, reply.body, source_key=key, tenant=code)
            if out is None or out.coverage == "unknown":
                rep["reasons"].append("detail-unread")
                continue
            run.store = st.put(run.store, out, run.now())
            rep["details"] += 1
            try:
                run.registry = st.record_org(run.registry, out, run.now())
            except st.Refused:
                rep["reasons"].append("detail-without-organisation")
    _orgs(run, rep, service, key, code, cur)
    return rep


def _orgs(run, rep, service, key, code, cur):
    """Round-robin over known organisations; a list that the budget cuts off resumes next run."""
    orgs = sorted(run.registry.get(code, {}))
    rep["orgs_known"] = len(orgs)
    for _ in orgs:
        i = cur["idx"] % len(orgs)
        listing = _resume(cur, service, key, code, orgs[i])
        while not listing.settled:
            request, reply = _ask(run, lambda now: g.next_page(run.ex.pace, listing, now=now, budget=g.MAX_ROWS))
            page = None if reply.refusal else g.read_page(request, reply.status, reply.body, source_key=key, tenant=code)
            if page is None or listing.refusal(page):
                rep["reasons"].append("page-unread")
                break
            listing = listing.add(page)
            run.registry = st.record_org(run.registry, page, run.now())
            cur["listing"] = json.loads(listing.to_bytes())
            run.store = st.put(run.store, page, run.now())
            rep["pages"] += 1
        else:
            rep["orgs_complete"] += listing.complete
            run.store = st.reconcile(run.store, listing, run.now())
            rep["reasons"] += ["listing-incomplete"] * (not listing.complete)
        cur["listing"], cur["idx"] = None, (i + 1) % len(orgs)
