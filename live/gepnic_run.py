"""GePNIC executor and portal run. This is the only module that can reach the network, and only
through an injectable transport: transport(method, url, headers, body) -> (status, body)."""
import argparse
from collections import namedtuple
import http.client
import json
from pathlib import Path
import re
import ssl
import sys
import time
import urllib.error
import urllib.request
from urllib.parse import urlsplit

from live import gepnic as g
from live import gepnic_store as st

TIMEOUT = 30.0  # seconds for one request
MAX_WAIT = 300.0  # a planned time further ahead than this is not a plan
AGENT = "contract-l03 (public tender research; contact via the project repository)"
TOKEN = "contract-l03"  # our robots.txt product token
KILL = "STOP"  # a file of this name in the state directory stops everything before any request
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
    """The whole run ends cleanly: kill switch, budget or wall time."""


def _match(pattern, path):
    rx = ".*".join(re.escape(part) for part in pattern.removesuffix("$").split("*"))
    return re.match(rx + ("$" if pattern.endswith("$") else ""), path) is not None


def robots_rules(text):
    """The Allow/Disallow rules that apply to our token (else to *) as [(allow, pattern)]."""
    groups, fresh = [], True
    for line in text.splitlines():
        key, sep, value = line.split("#", 1)[0].partition(":")
        key, value = key.strip().lower(), value.strip()
        if key == "user-agent" and sep:
            if fresh:
                groups.append(([], []))
            groups[-1][0].append(value.lower())
            fresh = False
        elif key in ("allow", "disallow") and sep and groups:
            groups[-1][1].append((key == "allow", value))
            fresh = True
    mine = [r for a, r in groups if any(x and x != "*" and TOKEN.startswith(x) for x in a)] \
        or [r for a, r in groups if "*" in a]
    return [rule for rules in mine for rule in rules if rule[1]]


def robots_allows(rules, path):
    """The longest matching rule wins, Allow on a tie; no match means allowed."""
    hits = [(len(pattern), allow) for allow, pattern in rules if _match(pattern, path)]
    return max(hits)[1] if hits else True


class Run:
    def __init__(self, state_dir, executor, *, budget, wall, details=3):
        self.dir, self.ex, self.budget, self.wall, self.details = Path(state_dir), executor, budget, wall, details
        self.t0 = executor.clock()
        self.registry = st.load(self.dir / "registry.json", "registry")
        self.cursor = st.load(self.dir / "cursor.json", "cursor")
        self.store = st.load(self.dir / "store.json", "store")
        self.report, self.robots = {}, {}  # robots: origin -> rules, or None when closed

    def allows(self, url):
        parts = urlsplit(url)
        rules = self.robots.get(f"{parts.scheme}://{parts.netloc}")
        return rules is not None and (parts.path == "/robots.txt" or robots_allows(rules, parts.path))

    def now(self):
        return st.utc(self.ex.clock())

    def check(self, planned=0.0):
        if (self.dir / KILL).exists():
            raise Stop("kill-switch")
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
    if path != "/robots.txt" and not run.allows(origin + path):
        return Reply(None, b"", "robots-disallow")
    return run.ex.get_page(origin, path)


def _robots_open(run, origin):
    """robots.txt: 200 parse and obey, 404 open, anything else closed (the portal is skipped)."""
    if origin not in run.robots:
        reply = _get(run, origin, "/robots.txt")
        run.robots[origin] = (robots_rules(reply.body.decode("utf-8", "replace")) if reply.status == 200
                              else [] if reply.status == 404 else None) if not reply.refusal else None
    return run.robots[origin] is not None


def _ask(run, make):
    """Plan with `make(now)`, check the caps, send. Returns (request, reply)."""
    run.check()
    request = make(run.ex.clock())
    if request is None:
        return None, Reply(None, b"", "nothing-to-ask")
    run.check(max(request.not_before, run.ex.free_at(request.host)))
    if not run.allows(request.url):
        return request, Reply(None, b"", "robots-disallow")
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
        if not _robots_open(run, origin):
            return skip("robots-closed")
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
    key, rep["status"], rep["code"] = f"gepnic:{code}", "ok", code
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


# L03.05 Entry point.

def summary(run, stopped):
    """Counts and reasons only: no titles, no tender text."""
    portals = {}
    for name, rep in sorted(run.report.items()):
        code, entries = rep.get("code"), run.store.get(rep.get("code"), {})
        portals[name] = rep | ({} if code is None else dict(
            tenders=len(entries), not_listed=sum(e["not_listed_since"] is not None for e in entries.values()),
            coverage=st.coverage(run.registry, code)))
    return dict(status="stopped" if stopped else "done", stopped=stopped, requests=run.ex.count, portals=portals)


def _emit(doc):
    print(json.dumps(doc, sort_keys=True, separators=(",", ":")))


def main(argv=None, *, transport=default_transport, clock=time.time, sleep=time.sleep):
    """Run the listed portals once. Exit 0 whatever portals were skipped; 2 and 3 are refusals
    of the input or of damaged state, before any request."""
    ap = argparse.ArgumentParser(prog="gepnic_run", description="One polite pass over public GePNIC portals.")
    ap.add_argument("--state-dir", required=True)
    ap.add_argument("--portals", required=True, help="JSON file: portal name -> home URL")
    ap.add_argument("--budget", type=int, default=30, help="requests in this run, in all")
    ap.add_argument("--wall", type=float, default=300.0, help="seconds of wall time in all")
    ap.add_argument("--details", type=int, default=3, help="new tender details to read per portal")
    args = ap.parse_args(argv)
    if args.budget < 1 or args.wall <= 0 or args.details < 0:
        ap.error("budget and wall must be positive and details not negative")
    state = Path(args.state_dir)
    if (state / KILL).exists():
        _emit(dict(status="stopped", stopped="kill-switch", requests=0, portals={}))
        return 0
    try:
        portals = json.loads(Path(args.portals).read_text("utf-8"))
        if not (isinstance(portals, dict) and all(isinstance(v, str) for v in portals.values())):
            raise ValueError("not a name -> URL object")
    except (OSError, ValueError):
        _emit(dict(status="refused", reasons=["portals-file-unreadable"]))
        return 2
    state.mkdir(parents=True, exist_ok=True)
    try:
        run = Run(state, Executor(transport, clock, sleep), budget=args.budget, wall=args.wall,
                  details=args.details)
    except st.Corrupt:
        _emit(dict(status="refused", reasons=["state-corrupt"]))
        return 3
    stopped = None
    try:
        for name in sorted(portals):
            run_portal(run, name, portals[name])
    except Stop as stop:
        stopped = stop.args[0]
    finally:
        run.save()
    _emit(summary(run, stopped))
    return 0


if __name__ == "__main__":
    sys.exit(main())
