"""GePNIC executor and portal run. This is the only module that can reach the network, and only
through an injectable transport: transport(method, url, headers, body, timeout) -> (status, body)
or (status, body, {"Retry-After": text}). A single request can take up to twice its timeout: the
deadline thread closes the response, but close() may wait for one socket read that is already
blocked (at most one socket timeout).

L10.03 --backfill N: after the feed's new details and before the seeds and organisation lists, a portal reads
the details of up to N of its stored rows that are open, still listed and have no stored detail, newest
published first (ties by tender id, rows without published last), through the same budget, spacing, wall
and back-off as every other request. The portal summary counts them as `backfilled`; the default 0 asks for nothing more.
L10.08 --backfill-more N: after the organisations' lists, up to N more stored open tenders without a detail, while budget and wall last.
L10.09 --feed-again: after the organisation lists, read the feed once more and detail its new rows, so new organisations are found twice as often.
L10.21 --no-lists (Run lists=False): a second pass right after the main live job reads only details. After the same discovery and
origin check it skips the seeds, organisation lists and feed-again, and reads --backfill rows (first sight) and then
--backfill-more rows (second reads) within the usual budget, wall and spacing. L10.26 With --details N above 0 it first reads the
home-page feed once and details up to N of its rows not stored yet (before the backfill), so new organisations are found twice as often;
with --details 0 no feed is read. The cursor is left alone; the registry still learns
each detail's organisation, as in a normal run, so the next list run reads that organisation's list. The portal report carries
lists=False (a normal run adds no such key); it is refused with --details 0, --backfill 0 and --backfill-more 0."""
import argparse
from collections import namedtuple
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import fcntl
import http.client
import json
import math
import os
from pathlib import Path
import re
import ssl
import stat
import sys
import threading
import time
import urllib.error
import urllib.request
from urllib.parse import urlsplit

from live import gepnic as g
from live import gepnic_seeds as sd
from live import gepnic_store as st

TIMEOUT = 30.0  # seconds for one request, and for reading all of its body
MAX_WAIT = 300.0  # a planned time further ahead than this is not a plan
TOKEN = "contract-l03"  # our robots.txt product token and User-Agent product
KILL = "STOP"  # a file of this name in the state directory stops everything before any request
HOMES = ("/", "/nicgep/app", "/eprocure/app")  # where a portal's home page (with warName) lives
BACKOFF, BACKOFF_MIN, BACKOFF_CAP, DELAY_CAP, STRIKES = 1800.0, 60.0, 86400.0, 120.0, 10
MISS_HOLD = 86400  # L10.05 seconds a backfilled row whose detail was not stored is left alone (24 h)
Reply = namedtuple("Reply", "status body refusal")  # refusal is None or a short reason


class HostDown(Exception):
    """The host is backing off (a 429, 5xx, 403 or transport error); nothing more is sent to it."""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None  # a 3xx then surfaces as an HTTPError, never followed


def make_opener(use_proxy=False):
    """TLS verification on, no redirects, no cookie processor, proxy variables ignored unless asked."""
    handlers = [_NoRedirect, urllib.request.HTTPSHandler(context=ssl.create_default_context())]
    return urllib.request.build_opener(*([] if use_proxy else [urllib.request.ProxyHandler({})]), *handlers)


def _read(response, deadline, mono):
    """At most MAX_BODY + 1 bytes, and never past the deadline however slowly they trickle in."""
    data = bytearray()
    while len(data) <= g.MAX_BODY:
        if mono() > deadline:
            raise TimeoutError("response too slow")
        chunk = response.read1(min(65536, g.MAX_BODY + 1 - len(data)))  # returns what has arrived
        if not chunk:
            break
        data += chunk
    return bytes(data)


def _hint(headers):
    value = headers.get("Retry-After") if headers is not None else None
    return {"Retry-After": value} if isinstance(value, str) else {}


def _fetch(box, method, url, headers, body, timeout, opener, agent, mono):
    sent = urllib.request.Request(url, data=body, method=method, headers=dict(headers) | {"User-Agent": agent})
    deadline = mono() + timeout
    try:
        with (opener or make_opener()).open(sent, timeout=timeout) as response:
            box["open"] = response
            box["done"] = response.status, _read(response, deadline, mono), _hint(response.headers)
    except urllib.error.HTTPError as error:
        try:
            box["done"] = error.code, _read(error, deadline, mono), _hint(error.headers)
        finally:
            error.close()


def default_transport(method, url, headers, body, timeout=TIMEOUT, *, opener=None, agent=TOKEN + "/1",
                      mono=time.monotonic):
    """One request, the whole of it (connect, headers, body) bounded by `timeout` seconds."""
    box = {}

    def work():
        try:
            _fetch(box, method, url, headers, body, timeout, opener, agent, mono)
        except BaseException as error:  # handed to the caller below
            box["error"] = error
    worker = threading.Thread(target=work, daemon=True)
    worker.start()
    worker.join(timeout)
    if worker.is_alive():  # a server that trickles headers: give up, close what is open, move on
        try:
            box["open"].close()
        except (KeyError, OSError, AttributeError):
            pass
        raise TimeoutError("request too slow")
    if "error" in box:
        raise box["error"]
    return box["done"]


def _retry_after(value, now):
    """Seconds from a Retry-After of 1-9 digits or a valid HTTP date; anything else is None."""
    if not isinstance(value, str) or len(value) > 100:
        return None
    if re.fullmatch(r"[0-9]{1,9}", value):
        return min(BACKOFF_CAP, float(value))
    try:
        return max(0.0, min(BACKOFF_CAP, parsedate_to_datetime(value).timestamp() - now))
    except (TypeError, ValueError, IndexError, OverflowError):
        return None


class Executor:
    """Sends only allowlisted L02 Requests (plus the plain GETs a portal run needs), never before
    the planned time, and records the actual send time in its Pace. `hosts` holds each host's
    last send, back-off end and strikes, and is persisted by whoever owns it."""
    PLAIN = HOMES + ("/robots.txt",)

    def __init__(self, transport=default_transport, clock=time.time, sleep=time.sleep, mono=None):
        self.transport, self.clock, self.sleep = transport, clock, sleep
        self.mono = mono or (time.monotonic if clock is time.time else clock)
        self.pace, self.hosts, self.down, self.count = g.Pace(), {}, set(), 0  # down: hosts failing in this run
        self.guard = self.persist = lambda: None  # called after the wait / after each send
        self.timeout = lambda: TIMEOUT

    def free_at(self, host):
        """Earliest time any request to `host` may leave: our spacing (or its Crawl-delay) after the last."""
        entry = self.hosts.get(host, {})
        return entry["last"] + max(g.SPACING, entry.get("delay", 0.0)) if entry.get("last") else 0.0

    def entry(self, host):
        return self.hosts.setdefault(host, {"last": 0.0, "until": 0.0, "strikes": 0})

    def set_delay(self, host, delay):
        """Remember the delay robots.txt asks for; none (0) clears one saved earlier."""
        if delay:
            self.entry(host)["delay"] = delay
        else:
            self.hosts.get(host, {}).pop("delay", None)

    def _wait(self, host, planned):
        if host in self.down or self.hosts.get(host, {}).get("until", 0.0) > self.clock():
            raise HostDown(host)
        target = max(planned, self.free_at(host))
        if (remaining := target - self.clock()) > 0:
            stop = self.mono() + remaining
            while (left := stop - self.mono()) > 0:
                self.sleep(left)
        self.guard()  # the kill switch may have appeared while waiting
        return max(self.clock(), target)

    def _call(self, host, at, args):
        entry = self.entry(host)
        entry["last"] = at
        self.count += 1
        self.persist()  # the send time is kept even if this process dies mid-request
        hint, trouble = {}, False
        try:
            got = self.transport(*args, self.timeout())
            status, body, hint = (*got, {})[:3] if len(got) == 2 else got
        except (OSError, ValueError, http.client.HTTPException) as error:  # timeout, TLS, DNS, reset
            reply, trouble = Reply(None, b"", f"transport-error:{type(error).__name__}"), True
        else:
            if type(status) is not int or not isinstance(body, bytes):
                reply = Reply(None, b"", "transport-malformed")
            elif 300 <= status < 400:
                reply = Reply(status, b"", "redirect")
            elif len(body) > g.MAX_BODY:
                reply = Reply(status, b"", "oversize")
            else:
                reply = Reply(status, body, None)
            trouble = type(status) is int and (status in (403, 429) or status >= 500)
            if type(status) is int and (status < 300 or status == 404):
                entry["strikes"], entry["until"] = 0, 0.0
        if trouble:
            self.down.add(host)  # whatever Retry-After says, nothing more goes there in this run
            entry["strikes"] = min(entry["strikes"] + 1, STRIKES)
            wait = _retry_after(hint.get("Retry-After"), at) if isinstance(hint, dict) else None
            wait = BACKOFF * 2 ** (entry["strikes"] - 1) if wait is None else wait
            entry["until"] = at + min(BACKOFF_CAP, max(BACKOFF_MIN, wait))
        self.persist()
        return reply

    def send(self, request):
        """Refused (no send) unless the request is intact and planned after the host's last send."""
        if not g.allowed(request):
            return Reply(None, b"", "not-allowed")
        last = self.pace.last(request.host)
        if (last is not None and request.not_before < last + g.SPACING) \
                or request.not_before > self.clock() + MAX_WAIT:
            return Reply(None, b"", "unplanned")
        at = self._wait(request.host, request.not_before)
        self.pace = self.pace.record(request, at)
        return self._call(request.host, at, (request.method, request.url, request.headers, request.body))

    def get_page(self, origin, path):
        """GET a portal's home page or robots.txt: the things L02 cannot describe."""
        g.Service(origin, "probe")
        if path not in self.PLAIN:
            raise ValueError("only a home page and /robots.txt can be fetched")
        host = origin[len("https://"):]
        at = self._wait(host, 0.0)
        return self._call(host, at, ("GET", origin + path, (("Accept", "*/*"),), None))


# Portal configuration.

def parse_home(home):
    """(origin, home path) of https://host/ or https://host/nicgep/app or /eprocure/app; nothing else."""
    parts = urlsplit(home)
    path = parts.path or "/"
    if not (parts.scheme == "https" and parts.hostname and parts.netloc.lower() == parts.hostname
            and path in HOMES and not (parts.query or parts.fragment)):
        raise ValueError("a portal home URL is https://host/, /nicgep/app or /eprocure/app only")
    g.Service("https://" + parts.hostname, "probe")
    return "https://" + parts.hostname, path


def parse_portals(portals):
    """{name: (origin, path)} or ValueError: lowercase key names, valid URLs, one name per origin."""
    if not (isinstance(portals, dict) and all(isinstance(v, str) for v in portals.values())):
        raise ValueError("portals must be a name -> URL object")
    parsed = {name: parse_home(home) for name, home in portals.items() if g._is(name, g._KEY)}
    if len(parsed) != len(portals) or len({origin for origin, _ in parsed.values()}) != len(parsed):
        raise ValueError("portal names must be lowercase keys and each origin may appear once")
    return parsed


# robots.txt.

def _match(pattern, path):
    rx = ".*".join(re.escape(part) for part in pattern.removesuffix("$").split("*"))
    return re.match(rx + ("$" if pattern.endswith("$") else ""), path) is not None


def robots_rules(text):
    """([(allow, pattern)], crawl-delay seconds) of the group for our exact token, else for *."""
    groups, fresh = [], True
    for line in text.splitlines():
        key, sep, value = line.split("#", 1)[0].partition(":")
        key, value = key.strip().lower(), value.strip()
        if key == "user-agent" and sep:
            if fresh:
                groups.append(([], [], []))
            groups[-1][0].append(value.lower().split("/")[0].strip())
            fresh = False
        elif key in ("allow", "disallow", "crawl-delay") and sep and groups:
            if key == "crawl-delay":
                try:  # unreadable or negative means none; huge or non-finite means the cap
                    delay = float(value)
                    groups[-1][2].append(DELAY_CAP if not math.isfinite(delay) else max(0.0, delay))
                except ValueError:
                    pass
            else:
                groups[-1][1].append((key == "allow", value))
            fresh = True
    mine = [grp for grp in groups if TOKEN in grp[0]] or [grp for grp in groups if "*" in grp[0]]
    delays = [d for grp in mine for d in grp[2]]
    return ([rule for grp in mine for rule in grp[1] if rule[1]], min(max(delays, default=0.0), DELAY_CAP))


def robots_allows(rules, path):
    """The longest matching rule wins, Allow on a tie; no match means allowed."""
    hits = [(len(pattern), allow) for allow, pattern in rules if _match(pattern, path)]
    return max(hits)[1] if hits else True


# L03.03 Portal run.

class SaveFailed(Exception):
    """A state file could not be written (disk full, permissions): the run refuses, sending nothing more."""


class OldFormat(st.Corrupt):
    """State from an earlier format: there is no hosts.json beside other state."""


class Stop(Exception):
    """The whole run ends cleanly: kill switch, budget or wall time."""


class Run:
    def __init__(self, state_dir, executor, *, budget, wall, details=3, backfill=0, backfill_more=0, feed_again=False, seeds=None, lists=True):
        self.dir, self.ex, self.budget, self.wall, self.details = Path(state_dir), executor, budget, wall, details
        self.backfill = backfill  # L10.03
        self.backfill_more = backfill_more  # L10.08
        self.feed_again = feed_again  # L10.09
        self.lists = lists  # L10.21
        self.t0 = executor.mono()
        self.pinned = sd.check(sd.SEEDS if seeds is None else seeds)
        for name in ("registry", "cursor", "store", "portals", "hosts", "seeds", "misses"):  # L07.01 last tries; L10.05 misses
            setattr(self, {"portals": "meta", "seeds": "tries"}.get(name, name),
                    st.load(self.dir / f"{name}.json", name))
        if not (self.dir / "hosts.json").exists() and any(
                (self.dir / f"{n}.json").exists() for n in ("registry", "cursor", "store", "portals", "seeds", "misses")):
            raise OldFormat("hosts.json is missing while other state exists; refusing to start fresh")
        now = executor.clock()
        self.tries = sd.clamp(self.tries, st.utc(math.ceil(now)))
        for entry in self.hosts.values():  # a saved clock or back-off must never lock a host out for long
            entry["last"], entry["until"] = min(entry["last"], now), min(entry["until"], now + BACKOFF_CAP)
            entry["strikes"] = max(0, min(entry["strikes"], STRIKES))
            if "delay" in entry:
                entry["delay"] = max(0.0, min(entry["delay"], DELAY_CAP))
        executor.hosts = self.hosts
        executor.guard, executor.timeout = self.check, lambda: max(1.0, min(TIMEOUT, self.left()))
        executor.persist = lambda: self._write("hosts", self.hosts)
        self.report, self.robots = {}, {}  # robots: origin -> (rules, delay), or None when closed

    def allows(self, url):
        parts = urlsplit(url)
        known = self.robots.get(f"{parts.scheme}://{parts.netloc}")
        return known is not None and (parts.path == "/robots.txt" or robots_allows(known[0], parts.path))

    def now(self):
        return st.utc(self.ex.clock())

    def left(self):
        return self.wall - (self.ex.mono() - self.t0)

    def check(self, planned=None, host=None):
        """Stop for the kill switch, the request budget or the wall cap; `planned` is a send time."""
        if (self.dir / KILL).exists():
            raise Stop("kill-switch")
        if self.ex.count >= self.budget:
            raise Stop("budget")
        if host and planned is not None and planned - self.ex.clock() > MAX_WAIT:
            raise HostDown(host)  # this host is not ready for a long while: let the others go
        if self.left() <= 0 or (planned is not None and planned - self.ex.clock() >= self.left()):
            raise Stop("wall")

    def _write(self, name, data):
        try:
            st.save(self.dir / f"{name}.json", name, data)
        except OSError:
            raise SaveFailed(name) from None

    def save(self):
        self.store, dropped = st.prune(self.store, self.now())  # L10.30 expired tenders go, and their misses with them
        for code, ids in dropped.items():
            held = {t: s for t, s in self.misses.get(code, {}).items() if t not in ids}
            if held:
                self.misses[code] = held
            else:
                self.misses.pop(code, None)
        for name, data in (("registry", self.registry), ("cursor", self.cursor), ("store", self.store),
                           ("portals", self.meta), ("hosts", self.hosts)):
            self._write(name, data)
        if self.tries:  # a dir that never tried a seed stays as L03 left it; tries are never dropped
            self._write("seeds", self.tries)
        if self.misses or (self.dir / "misses.json").exists():  # L10.05 a dir that never missed stays as before
            self._write("misses", self.misses)


def _get(run, origin, path):
    run.check(run.ex.free_at(origin[len("https://"):]), origin[len("https://"):])
    if path != "/robots.txt" and not run.allows(origin + path):
        return Reply(None, b"", "robots-disallow")
    return run.ex.get_page(origin, path)


def _robots_open(run, origin):
    """robots.txt: 200 parse and obey, 404 open, anything else (or unreadable text) closed."""
    if origin not in run.robots:
        reply, known = _get(run, origin, "/robots.txt"), None
        if not reply.refusal and reply.status == 404:
            known = ([], 0.0)
        elif not reply.refusal and reply.status == 200:
            try:
                text = reply.body.decode("utf-8-sig")  # a BOM is fine; UTF-16 or binary is not
                known = robots_rules(text) if "\x00" not in text else None
            except UnicodeDecodeError:
                pass
        run.robots[origin] = known
        if known is not None:
            run.ex.set_delay(origin[len("https://"):], known[1])
    return run.robots[origin] is not None


def _ask(run, make):
    """Plan with `make(now)`, check the caps, send. Returns (request, reply)."""
    run.check()
    request = make(run.ex.clock())
    if request is None:
        return None, Reply(None, b"", "nothing-to-ask")
    run.check(max(request.not_before, run.ex.free_at(request.host)), request.host)
    if not run.allows(request.url):
        return request, Reply(None, b"", "robots-disallow")
    return request, run.ex.send(request)


class _Skip(Exception):
    """This portal is skipped for the reasons it carries; the run goes on."""


def _page(run, origin, path):
    reply = _get(run, origin, path)
    if reply.refusal or reply.status != 200:
        raise _Skip(f"home-{reply.refusal or reply.status}")
    return reply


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
        # A listing saved at another page size (the old limit of 10) is discarded and restarted at
        # PAGE_LIMIT: the portal's row order depends on the page size, so finishing it would mix
        # orders, and restarting costs only the few pages an interrupted run had done.
        if (listing.service, listing.org, listing.tenant) == (service, org, code) and listing.limit == g.PAGE_LIMIT:
            return listing
    except Exception:  # a cursor that does not revive is only a lost place, never a crash
        pass
    return g.Listing(key, code, service, org, g.PAGE_LIMIT)


def run_portal(run, name, origin, path="/"):
    """One portal: discover, confirm, feed, a few details, a few backfilled details, then known organisations' lists."""
    rep = run.report[name] = dict(status="skipped", reasons=[], details=0, backfilled=0, pages=0, orgs_known=0,
                                  orgs_complete=0)
    if not run.lists:
        rep["lists"] = False  # L10.21
    try:
        _portal(run, rep, name, origin, path)
    except HostDown:
        pass
    if run.ex.hosts.get(origin[len("https://"):], {}).get("until", 0.0) > run.ex.clock():
        rep["reasons"].append("backoff")
        rep["status"] = "backoff" if rep["status"] == "ok" else rep["status"]
    return rep


def _read_detail(run, rep, service, key, code, work_item_id, counter):
    """Ask for one tender's detail, store it and learn its organisation; `counter` names the report
    count it adds to. A refused or unknown answer is a reason and the caller goes on. True when the detail was stored."""
    request, reply = _ask(run, lambda now: g.plan(run.ex.pace, service, "detail", now=now, workItemId=work_item_id))
    out = None if reply.refusal else g.read_detail(request, reply.status, reply.body, source_key=key, tenant=code)
    if out is None or out.coverage == "unknown":
        rep["reasons"].append("detail-unread")
        return False
    run.store = st.put(run.store, out, run.now())
    rep[counter] += 1
    try:
        run.registry = st.record_org(run.registry, out, run.now())
    except st.Refused:
        rep["reasons"].append("detail-without-organisation")
    return True


def _epoch(stamp):
    return datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp()


def _backfill(run, code, again=False):
    """L10.03 (tender id, work item id) of this portal's stored rows that are open now, still listed and have no
    stored detail: newest published first, ties by tender id, rows without published last.
    L10.05 A row with a miss younger than MISS_HOLD is left out; the portal's misses are pruned here to the
    candidates still within the hold (a stamp from the future counts as now).
    L10.12 With `again`, then, in the same order, the rows whose stored detail was read by an older reader
    (L10.23: no detail_version, or one below g.DETAIL_VERSION; a row with only worksite_read is version 1), so a second
    read stores what the newer reader adds (PIN code and location, the documents): every row without a detail comes first.
    Misses are pruned against both groups whatever `again` is, so a held second read stays held."""
    now, rows = run.now(), []
    for tender_id, entry in run.store.get(code, {}).items():
        fields = entry["fields"]
        f = fields.get("detail", {}) | fields.get("page", {})
        if fields.get("detail", {}).get("detail_version", 0) >= g.DETAIL_VERSION or entry["not_listed_since"] is not None or not f.get("work_item_id"):
            continue
        if not (isinstance(f.get("closing"), str) and f["closing"] > now):
            continue
        rows.append((tender_id, f.get("published"), f["work_item_id"], "detail" in fields))
    held = {t: min(s, now) for t, s in run.misses.get(code, {}).items()
            if any(r[0] == t for r in rows) and _epoch(now) - _epoch(min(s, now)) < MISS_HOLD}
    if held:
        run.misses[code] = held
    else:
        run.misses.pop(code, None)
    out = []
    for second in (False, True)[:2 if again else 1]:  # L10.12 rows without a detail first, then the second reads
        group = sorted(r for r in rows if r[0] not in held and r[3] is second)
        dated = sorted((r for r in group if r[1]), key=lambda r: r[1], reverse=True)  # a stable sort keeps the ids ascending
        out += [(r[0], r[2]) for r in dated + [r for r in group if not r[1]]]
    return out


def _portal(run, rep, name, origin, path):
    def skip(*reasons):
        rep["reasons"] += reasons
        return rep

    try:
        if not _robots_open(run, origin):
            return skip("robots-closed")
        found = g.discover(_page(run, origin, path).body, origin=origin, source_key=f"gepnic:{name}", tenant=name)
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
    if run.meta.get("origins", {}).get(code, origin) != origin:
        return skip("code-held-by-another-origin")
    run.meta = run.meta | {"origins": run.meta.get("origins", {}) | {code: origin}}
    key, rep["status"], rep["code"] = f"gepnic:{code}", "ok", code
    if not run.lists:  # L10.21 details only: no seeds, lists or feed-again, and the cursor is never touched
        if run.details:  # L10.26 the home-page feed is read once, before the backfill
            _feed(run, rep, service, key, code, "feed")
        _backfill_rows(run, rep, service, key, code, run.backfill)
        _backfill_rows(run, rep, service, key, code, run.backfill_more, again=True)
        return rep
    cur = run.cursor.setdefault(code, {"idx": 0, "listing": None})

    _feed(run, rep, service, key, code, "feed")
    _backfill_rows(run, rep, service, key, code, run.backfill)
    _seeds(run, rep, service, key, code)
    _orgs(run, rep, service, key, code, cur)
    if run.feed_again:
        _feed(run, rep, service, key, code, "feed-again")  # L10.09
    _backfill_rows(run, rep, service, key, code, run.backfill_more, again=True)  # L10.08 the time the lists left over; L10.12 second reads only here
    return rep


def _feed(run, rep, service, key, code, prefix):
    """Read the home-page feed and the details of up to run.details of its rows that are not stored yet."""
    request, reply = _ask(run, lambda now: g.plan(run.ex.pace, service, "feed", now=now))
    feed = None if reply.refusal else g.read_feed(request, reply.status, reply.body, source_key=key, tenant=code)
    if feed is None or feed.coverage == "unknown":
        rep["reasons"] += [(prefix + "-" + reply.refusal) if feed is None else prefix + "-unknown"]
    else:
        known = st.work_items(run.store, code)
        for row in [r for r in feed.rows if r.work_item_id not in known][:run.details]:
            _read_detail(run, rep, service, key, code, row.work_item_id, "details")


def _backfill_rows(run, rep, service, key, code, limit, again=False):
    """Read the details of up to `limit` rows of a fresh _backfill list; L10.05 a miss is recorded only when a request went out.
    L10.12 A read counts only when this row's own entry now holds a detail at g.DETAIL_VERSION: an answer stored
    under another tender id, or with none, leaves the row a candidate, so it is held as a miss like a refusal."""
    for tender_id, work_item_id in (_backfill(run, code, again)[:limit] if limit else ()):
        sent = run.ex.count
        if (_read_detail(run, rep, service, key, code, work_item_id, "backfilled")
                and run.store.get(code, {}).get(tender_id, {}).get("fields", {}).get("detail", {}).get("detail_version", 0) >= g.DETAIL_VERSION):
            run.misses.get(code, {}).pop(tender_id, None)
        elif run.ex.count > sent:  # L10.05 only a request that went out can miss
            run.misses.setdefault(code, {})[tender_id] = run.now()
        if not run.misses.get(code, True):
            del run.misses[code]


def _seeds(run, rep, service, key, code):
    """L07.01 Before the round-robin: at most one pinned seed of this portal per run (see
    gepnic_seeds), and only with COST + RESERVE requests left in the run's budget, so the known
    organisations keep at least one. The try is kept once a request went out for it or the attempt
    ended without one (robots); a Stop or HostDown before its first request keeps nothing. Anything
    but a confirmation counts as unconfirmed."""
    if not run.pinned.get(code):
        return
    counts = rep["seeds"] = dict(tried=0, confirmed=0, unconfirmed=0)
    now = run.ex.clock()
    due = [seed for seed in run.pinned[code]
           if seed not in run.registry.get(code, {}) and sd.due(run.tries, code, seed, now)]
    if not due or run.budget - run.ex.count < sd.COST + sd.RESERVE:
        return
    seed, sent, confirmed = due[0], run.ex.count, None
    try:
        confirmed = _seed(run, service, key, code, seed)
    finally:
        if confirmed is not None or run.ex.count > sent:
            run.tries = sd.tried(run.tries, code, seed, st.utc(math.ceil(run.ex.clock())))
            counts["tried"] += 1
            counts["confirmed" if confirmed else "unconfirmed"] += 1
            rep["reasons"] += [] if confirmed else [sd.UNCONFIRMED]


def _seed(run, service, key, code, seed):
    """The seed's orgwise page 1, then ONE detail of the first row listed under the seed. True
    only when record_org learns the seed from that detail, its orgChain[0] being the seed exactly.
    Nothing but that detail (stored as a feed detail would be) and the registry entry is kept."""
    request, reply = _ask(run, lambda now: g.plan(run.ex.pace, service, "orgwise", now=now, org=seed))
    page = None if reply.refusal else g.read_page(request, reply.status, reply.body, source_key=key, tenant=code)
    row = None if page is None else next((r for r in page.rows if r.org_chain and r.org_chain[0] == seed), None)
    if row is None:
        return False
    request, reply = _ask(run, lambda now: g.plan(run.ex.pace, service, "detail", now=now,
                                                  workItemId=row.work_item_id))
    out = None if reply.refusal else g.read_detail(request, reply.status, reply.body, source_key=key, tenant=code)
    if out is None or out.coverage != "rows" or not out.rows[0].org_chain or out.rows[0].org_chain[0] != seed:
        return False
    try:
        registry = st.record_org(run.registry, out, run.now())
    except st.Refused:
        return False
    run.registry, run.store = registry, st.put(run.store, out, run.now())
    return True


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
            run.store = st.put(run.store, page, run.now())
            cur["listing"] = json.loads(listing.to_bytes())
            rep["pages"] += 1
        else:
            rep["orgs_complete"] += listing.complete
            rep["reasons"] += ["listing-incomplete"] * (not listing.complete)
            if listing.complete and g.verdict(listing, run.ex.pace)["complete"]:
                run.store = st.reconcile(run.store, listing, run.now())  # every page fetched in this run
            elif listing.complete:
                rep["reasons"].append("absence-not-inferred")
        cur["listing"], cur["idx"] = None, (i + 1) % len(orgs)


# L03.05 Entry point.

def summary(run, stopped, status=None):
    """Counts and reasons only: no titles, no tender text."""
    portals = {}
    for name, rep in sorted(run.report.items()):
        code, entries = rep.get("code"), run.store.get(rep.get("code"), {})
        portals[name] = rep | ({} if code is None else dict(
            tenders=len(entries), not_listed=sum(e["not_listed_since"] is not None for e in entries.values()),
            coverage=st.coverage(run.registry, code)))
    return dict(status=status or ("stopped" if stopped else "done"), stopped=stopped, requests=run.ex.count,
                portals=portals)


def _emit(doc):
    print(json.dumps(doc, sort_keys=True, separators=(",", ":")))


def main(argv=None, *, transport=None, clock=time.time, sleep=time.sleep, mono=None):
    """Run the listed portals once. Exit 0 whatever portals were skipped (or locked); 2 and 3 are
    refusals of the input or of damaged state, before any request."""
    ap = argparse.ArgumentParser(prog="gepnic_run", description="One polite pass over public GePNIC portals.")
    ap.add_argument("--state-dir", required=True)
    ap.add_argument("--portals", required=True, help="JSON file: portal name -> home URL")
    ap.add_argument("--budget", type=int, default=30, help="requests in this run, in all")
    ap.add_argument("--wall", type=float, default=300.0, help="seconds of wall time in all")
    ap.add_argument("--details", type=int, default=3, help="new tender details to read per portal")
    ap.add_argument("--backfill", type=int, default=0,
                    help="stored open tenders without a detail to read per portal, after the feed details; "
                         "a row whose detail was asked for and not stored is held back for 24 h")
    ap.add_argument("--backfill-more", type=int, default=0,
                    help="after the organisations' lists, up to N more stored open tenders without a detail, "
                         "while budget and wall last")
    ap.add_argument("--feed-again", action="store_true",
                    help="after the organisation lists, read the feed once more and detail its new rows, "
                         "so new organisations are found twice as often")
    ap.add_argument("--no-lists", action="store_true",
                    help="read only tender details (the feed's new rows when --details is above 0, then --backfill rows, then "
                         "--backfill-more second reads): no seeds, organisation lists or feed-again; the cursor stays as it is, organisations are still learned from details")
    ap.add_argument("--contact", default="", help="text added to the User-Agent (default none)")
    ap.add_argument("--use-proxy", action="store_true", help="honour proxy environment variables")
    args = ap.parse_args(argv)
    if args.budget < 1 or not math.isfinite(args.wall) or args.wall <= 0 or args.details < 0 or args.backfill < 0 or args.backfill_more < 0 \
            or re.search(r"[^\x20-\x7e]", args.contact) or len(args.contact) > 200:
        ap.error("budget and wall must be positive and finite, details, backfill and backfill-more not negative, contact printable")
    if args.no_lists and args.details == 0 and args.backfill == 0 and args.backfill_more == 0:
        ap.error("--no-lists with --details 0, --backfill 0 and --backfill-more 0 would read nothing")
    state = Path(args.state_dir)
    if (state / KILL).exists():
        _emit(dict(status="stopped", stopped="kill-switch", requests=0, portals={}))
        return 0
    try:
        portals = parse_portals(json.loads(Path(args.portals).read_text("utf-8")))
    except (OSError, ValueError):
        _emit(dict(status="refused", reasons=["portals-invalid"]))
        return 2
    try:
        state.mkdir(parents=True, exist_ok=True)
        fd = os.open(state / "lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    except OSError:
        _emit(dict(status="refused", reasons=["state-dir-unusable"]))
        return 3
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise OSError("lock is not a regular file")
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        os.close(fd)
        _emit(dict(status="locked", stopped=None, requests=0, portals={}))
        return 0
    except OSError:
        os.close(fd)
        _emit(dict(status="refused", reasons=["state-dir-unusable"]))
        return 3
    try:
        if transport is None:
            opener, agent = make_opener(args.use_proxy), TOKEN + "/1" + (f" (+{args.contact})" if args.contact else "")
            transport = lambda *call: default_transport(*call, opener=opener, agent=agent)  # noqa: E731
        try:
            run = Run(state, Executor(transport, clock, sleep, mono), budget=args.budget, wall=args.wall,
                      details=args.details, backfill=args.backfill, backfill_more=args.backfill_more, feed_again=args.feed_again, lists=not args.no_lists)
        except OldFormat:
            _emit(dict(status="refused", reasons=["state-format-old: reset the state dir"]))
            return 3
        except st.Corrupt:
            _emit(dict(status="refused", reasons=["state-corrupt"]))
            return 3
        names, stopped, failed = sorted(portals), None, False
        first = run.meta.get("start", 0) % len(names) if names else 0
        order, ran = names[first:] + names[:first], 0
        try:
            for name in order:
                run_portal(run, name, *portals[name])
                ran += 1
                run.save()
        except Stop as stop:
            stopped = stop.args[0]
        except SaveFailed:
            failed = True
        finally:
            run.meta = run.meta | {"start": (first + 1) % max(len(names), 1)}  # each run begins one portal later
            try:
                run.save()
            except SaveFailed:
                failed = True
        if failed:
            _emit(dict(status="refused", reasons=["state-save-failed"]))
            return 3
    finally:
        os.close(fd)
    _emit(summary(run, stopped))
    return 0


if __name__ == "__main__":
    sys.exit(main())
