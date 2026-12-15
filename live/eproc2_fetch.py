"""Bihar eProcurement (eproc2) open-area client (L06.02).

    python3 -m live.eproc2_fetch --state-dir S [--use-proxy]

One round is a robots.txt check and three requests to https://eproc2.bihar.gov.in/EPSV2Web/, one
cookie jar, each at least 8 seconds after the previous one ended: the listing page (which hands
every visitor a guest token), the tender list and the organisation tree. The round either
completes and replaces S/bihar.json, or stops with a reason and leaves it as it was.

Rules: a 60 s timeout per request and a 16 MiB cap on a body (cap + 1 bytes are read, so a larger
one is refused); robots.txt is read once per round (404 = no rules; 200 = the Disallow and Allow
lines of the group naming our agent token (ContractProbe), else of "User-agent: *", must leave our
three paths, queries included, open, the longest matching rule winning; a Crawl-delay above 8 s
becomes the gap between requests and one above 120 s stops the round; any other answer, or a body
over 512 KiB, stops the round); no redirect is ever followed; a request to any host but
eproc2.bihar.gov.in is refused before it is sent; cookies are accepted only for that host;
proxy variables are ignored unless --use-proxy; the User-Agent is "ContractProbe/0.2 (public
tender research)" with no contact. A non-200 status, a body that is not the expected JSON, a login
or captcha marker, a tender list or tree that live/eproc2.py refuses, or an organisation other
than 538 stops the round. Verification stays on: the portal does not send its intermediate
certificate, so the client adds the bundled public Sectigo intermediate (pinned by sha256) to
the default TLS context.

Details (L08.01): after the list and the tree, the preview of each open tender that has no stored
detail is read (POST rest/tender/previewTenderByTenderId?tenderId=<id>, the same guest headers, an
empty body), in the queue order below, at most MAX_DETAILS (20) per round, each at least GAP after the
previous request ended, and none started once DETAIL_WALL (120 s) have passed since the phase began.
Only the estimated value (when the portal marks it visible), the office chain and (L09.01) the
documents a guest may download (at most 12: name, kind, size and the portal's stored-file
reference, which is kept for a later archive and never exported or printed) and the EMD, tender
fee and processing fee with the EMD's exemption flag are kept, under "details" in the state, for
tenders still in the latest list; the rest of a preview, a dealing officer's name, any uploader,
payment mode or supporting document included, is dropped unread. A detail stored before L09.01
has no "docs" or "pay" and is not asked for again. The phase is skipped when robots.txt closes the
preview path or its Crawl-delay is above GAP. A refused preview is counted (detail-<reason>), asked
for again next round (a tender refused MISS_LIMIT times is not asked again while it is listed; the
queue goes by miss count, fewest first, then newest published first; among tenders at 2 misses,
by sha256 of "<round instant // 600 s>:<id>", which rotates the lead fairly at any cadence and
keeps no state) and never fails the round;
robots.txt is applied to each preview URL; a timeout, network error, too large an answer, 401, 403,
429, 5xx, redirect or a login/captcha page ends the phase and counts a miss for the tender it ended
at, but never takes it past MISS_LIMIT - 1, so only a 404 (or another status that does not end the
phase) or a refused preview can drop a tender: an outage drops nobody. robots.txt is parsed once
per round. Worst case of one round: robots, page, list and tree at 60 s each plus three gaps of 8 s
(264 s), then the phase (a request may start just before the wall and run 60 s: 180 s): 444 s when the details
phase runs. With a Crawl-delay (above 8 s, at most 120 s) the phase is skipped and the worst case
is 600 s overall: four requests at 60 s plus three Crawl-delay gaps of 120 s.
--max-details N sets the limit (0: no detail phase).

State: S/bihar.json is sealed canonical JSON, as gepnic_store writes it: kind "bihar", the
fetch instant, the rows live/eproc2.py kept, how many it refused and why, and the organisation
names (id, name, parent only). It never holds the guest token, a response body or a contact field.
The file is not rewritten when its bytes would be the same. A state file that does not verify is
never replaced. Run one round at a time per state directory (a lock on the directory enforces it).

A round is not started when the state was fetched, or a round was last started (S/bihar.attempt,
one UTC stamp outside the sealed state, written atomically before the first request, so a failed
round counts too), less than 10 minutes ago: status too-soon, exit 0, no request, and the attempt
time does not move. A missing or unreadable attempt file counts as no attempt and is overwritten.
Exit codes: 0 written, unchanged or too-soon; 2 stopped or refused, nothing else written; 3 I/O error. stdout is
one JSON line: status, rows, refused (by reason), departments, changed and, when stopped, reasons.
It never holds tender text or the token. With details enabled it also holds details (stored),
detail_refused (by reason) and detail_skipped (crawl-delay, robots-disallow or null).
"""
import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
import fcntl
from hashlib import sha256
import http.client
import http.cookiejar
import json
import math
import os
from pathlib import Path
import re
import ssl
import sys
import threading
import time
import urllib.error
import urllib.request
from urllib.parse import urlsplit

from live import eproc2 as p
from live import gepnic_export as ex
from live import gepnic_store as st

HOST = "eproc2.bihar.gov.in"
BASE = "https://" + HOST
ROBOTS = BASE + "/robots.txt"
PAGE = BASE + "/EPSV2Web/openarea/tenderListingPage.action"
LIST = BASE + "/EPSV2Web/rest/openarea/getTenderList"
TREE = BASE + "/EPSV2Web/rest/organization/loadAllDeptWithParent?orgId=538"
PREVIEW = BASE + "/EPSV2Web/rest/tender/previewTenderByTenderId?tenderId="  # + the tender id
ORG = "538"
AGENT = "ContractProbe/0.2 (public tender research)"
AGENT_TOKEN = "contractprobe"  # the robots.txt name of our User-Agent
MAX_DELAY = 120  # a Crawl-delay above this many seconds stops the round
MIN_INTERVAL = timedelta(minutes=10)  # between two rounds
MAX_DETAILS = 20  # previews read in one round, at most
DETAIL_WALL = 120.0  # seconds from the start of the detail phase after which no preview is started
MAX_DETAIL_WALL = 900.0  # L10.06: the largest --detail-wall (the runner stops any job after 900 s)
MISS_LIMIT = 3  # refusals of one tender's preview after which it is not asked for again
ENDING_MISSES = MISS_LIMIT - 1  # the most misses that outcomes ending the phase can add up to
DETAIL_CAP = 8 * 1024 * 1024  # bytes of one preview
GAP = 8.0  # seconds between the end of one request and the start of the next
TIMEOUT = 60  # seconds for one request, the whole body included
CAP = 16 * 1024 * 1024  # bytes of one response
ROBOTS_CAP = 512 * 1024
STATE = "bihar.json"
ATTEMPT = "bihar.attempt"  # the UTC instant the last round started, outside the sealed state
KIND = "bihar"
_DETAIL_FIELDS = ("estimate", "offices")  # and "docs" and "pay" (L09.01), which a detail stored before it lacks
_PAY_FIELDS = ("emd", "fee", "processing", "exempt")
_FIELDS = ("id", "ref", "title", "dept", "published", "end", "status", "cancelled")
_STAMP = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")
_WALL = re.compile(rb"captcha|login|password", re.I)

# The public Sectigo intermediate ("Sectigo Public Server Authentication CA OV R36") that the portal
# omits from its TLS handshake. Its sha256 is checked before every use.
INTERMEDIATE = (
    "-----BEGIN CERTIFICATE-----\n"
    "MIIGTDCCBDSgAwIBAgIQLBo8dulD3d3/GRsxiQrtcTANBgkqhkiG9w0BAQwFADBf\n"
    "MQswCQYDVQQGEwJHQjEYMBYGA1UEChMPU2VjdGlnbyBMaW1pdGVkMTYwNAYDVQQD\n"
    "Ey1TZWN0aWdvIFB1YmxpYyBTZXJ2ZXIgQXV0aGVudGljYXRpb24gUm9vdCBSNDYw\n"
    "HhcNMjEwMzIyMDAwMDAwWhcNMzYwMzIxMjM1OTU5WjBgMQswCQYDVQQGEwJHQjEY\n"
    "MBYGA1UEChMPU2VjdGlnbyBMaW1pdGVkMTcwNQYDVQQDEy5TZWN0aWdvIFB1Ymxp\n"
    "YyBTZXJ2ZXIgQXV0aGVudGljYXRpb24gQ0EgT1YgUjM2MIIBojANBgkqhkiG9w0B\n"
    "AQEFAAOCAY8AMIIBigKCAYEApkMtJ3R06jo0fceI0M52B7K+TyMeGcv2BQ5AVc3j\n"
    "lYt76TvHIu/nNe22W/RJXX9rWUD/2GE6GF5x0V4bsY7K3IeJ8E7+KzG/TGboySfD\n"
    "u+F52jqQBbY62ofhYjMeiAbLI02+FqwHeM8uIrUtcX8b2RCxF358TB0NHVccAXZc\n"
    "FYgZndZCeXxjuca7pJJ20LLUnXtgXcjAE1vY4WvbReW0W6mkeZyNGdmpTcFs5Y+s\n"
    "yy6LtE5Zocji9J9NlNnReox2RWVyEXpA1ChZ4gqN+ZpVSIQ0HBorVFbBKyhdZyEX\n"
    "gZgNSNtBRwxqwIzJePJhYd4ZUhO1vk+/uP3nwDk0p95q/j7naXNCSvESnrHPypaB\n"
    "WRK066nKfPRPi9m9kIOhMdYfS8giFRTcdgL24Ycilj7ecAK9Trh0VbjwouJ4WH+x\n"
    "bt47u68ZFCD/ac55I0DNHkCpaPruj6e9Rmr7K46wZDAYXuEAqB7tGG/jd6JAA+H2\n"
    "O44CV98NRsU213f1kScIZntNAgMBAAGjggGBMIIBfTAfBgNVHSMEGDAWgBRWc1hk\n"
    "lfmSGrASKgRieaFAFYghSTAdBgNVHQ4EFgQU42Z0u3BojSxdTg6mSo+bNyKcgpIw\n"
    "DgYDVR0PAQH/BAQDAgGGMBIGA1UdEwEB/wQIMAYBAf8CAQAwHQYDVR0lBBYwFAYI\n"
    "KwYBBQUHAwEGCCsGAQUFBwMCMBsGA1UdIAQUMBIwBgYEVR0gADAIBgZngQwBAgIw\n"
    "VAYDVR0fBE0wSzBJoEegRYZDaHR0cDovL2NybC5zZWN0aWdvLmNvbS9TZWN0aWdv\n"
    "UHVibGljU2VydmVyQXV0aGVudGljYXRpb25Sb290UjQ2LmNybDCBhAYIKwYBBQUH\n"
    "AQEEeDB2ME8GCCsGAQUFBzAChkNodHRwOi8vY3J0LnNlY3RpZ28uY29tL1NlY3Rp\n"
    "Z29QdWJsaWNTZXJ2ZXJBdXRoZW50aWNhdGlvblJvb3RSNDYucDdjMCMGCCsGAQUF\n"
    "BzABhhdodHRwOi8vb2NzcC5zZWN0aWdvLmNvbTANBgkqhkiG9w0BAQwFAAOCAgEA\n"
    "BZXWDHWC3cubb/e1I1kzi8lPFiK/ZUoH09ufmVOrc5ObYH/XKkWUexSPqRkwKFKr\n"
    "7r8OuG+p7VNB8rifX6uopqKAgsvZtZsq7iAFw04To6vNcxeBt1Eush3cQ4b8nbQR\n"
    "MQLChgEAqwhuXp9P48T4QEBSksYav7+aFjNySsLYlPzNqVM3RNwvBdvp6vgDtGwc\n"
    "xlKQZVuuNVIaoYyls8swhxDeSHKpRdxRauTLZ+pl+wGvy0pnrLEJGSz9mOEmfbod\n"
    "e/XopR2NGqaHJ6bIjyxPu6UtyQGI26En7UAEozACrHz06Nx2jTAY9E6NeB6XuobE\n"
    "wLK025ZRmvglcURG1BrV24tGHHTgxCe8M3oGlpUSMTKQ2dkgljZVYt+gKdFtWELZ\n"
    "MuRdi+X3XsrR8LFz+aLUiDRfQqhmw3RxjIyVKvvu9UPYY1nsvxYmFnUSeM+2q1z/\n"
    "iPUry+xDY9MC6+IhleKT094VKdFVp7LXH42+wvU+17lRolQ2mK2N/nBLVBwaIhib\n"
    "QXw4VYKwB86Bc6eS6iqsc94KEgD/U4VsjmgfhK+Xp4NM+VYzTTa3QeV3p8xOM0cw\n"
    "q1p8oZFA+OBcz3FYWpDIe5j0NWKlw9hXsTyPY/HeZUV59akskSOSRSmDfe8wJDPX\n"
    "58uB9/7lud0G3x0pxQAcffP0ayKavNwDTw4UfJ34cEw=\n"
    "-----END CERTIFICATE-----\n")
FINGERPRINT = "6542d176bed50f193c0ce297ae44ecd8a0a86bec2ede682769344059b4e78530"


class Stop(Exception):
    """The round ends with nothing written; args[0] is a fixed short reason, never a body or a token."""


# L06.02 Transport.

def make_context():
    """The default verifying TLS context plus the bundled intermediate, which is taken as a
    trust anchor (a partial chain), so the portal's own certificate must still chain to it."""
    if sha256(ssl.PEM_cert_to_DER_cert(INTERMEDIATE)).hexdigest() != FINGERPRINT:
        raise RuntimeError("the bundled certificate does not match its pinned fingerprint")
    context = ssl.create_default_context()
    context.load_verify_locations(cadata=INTERMEDIATE)
    context.verify_flags |= getattr(ssl, "VERIFY_X509_PARTIAL_CHAIN", 0)
    return context


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None  # a 3xx surfaces as an HTTPError and stops the round


def make_jar():
    """Cookies for the portal host only."""
    return http.cookiejar.CookieJar(http.cookiejar.DefaultCookiePolicy(allowed_domains=[HOST]))


def make_opener(use_proxy=False):
    """TLS verification on, no redirects, one cookie jar, proxy variables ignored unless asked."""
    handlers = [_NoRedirect, urllib.request.HTTPSHandler(context=make_context()),
                urllib.request.HTTPCookieProcessor(make_jar())]
    return urllib.request.build_opener(*([] if use_proxy else [urllib.request.ProxyHandler({})]), *handlers)


def _read(response, deadline, mono, cap):
    """At most cap bytes; one more byte than that is refused. read1 returns what has arrived."""
    data = bytearray()
    while len(data) <= cap:
        if mono() > deadline:
            raise Stop("timeout")
        chunk = response.read1(min(65536, cap + 1 - len(data)))
        if not chunk:
            break
        data += chunk
    if len(data) > cap:
        raise Stop("too-large")
    return bytes(data)


def _quietly(call):
    try:
        call()
    except (OSError, AttributeError, ValueError):
        pass


def transport(opener, request, limit, cap, mono=time.monotonic):
    """(status, body) of one request, the whole of it (connect, headers, body) bounded by `limit`
    seconds however slowly the server drips. A request still running at the limit is abandoned on
    its daemon thread and its response, if it got that far, is closed: Stop("timeout"). A 3xx or
    error status comes back as its code with an empty body. The socket timeout is the same limit,
    so when it fires first its TimeoutError (socket.timeout) is the same Stop("timeout")."""
    box = {}

    def work():
        try:
            deadline = mono() + limit
            try:
                with opener.open(request, timeout=limit) as response:
                    box["open"] = response
                    box["done"] = response.status, _read(response, deadline, mono, cap)
            except urllib.error.HTTPError as error:
                try:
                    box["done"] = error.code, b""
                finally:
                    error.close()
        except BaseException as error:  # handed to the caller below
            box["error"] = error
    worker = threading.Thread(target=work, daemon=True)
    worker.start()
    worker.join(limit)
    if worker.is_alive():
        response = box.get("open")
        if response is not None:  # closing waits for a read in progress, so never on this thread
            threading.Thread(target=lambda: _quietly(response.close), daemon=True).start()
        raise Stop("timeout")
    if isinstance(box.get("error"), TimeoutError):
        raise Stop("timeout") from None
    if "error" in box:
        raise box["error"]
    return box["done"]


class Session:
    """Sends requests one at a time, `gap` seconds after the previous one ended."""
    def __init__(self, opener, sleep, mono, limit=TIMEOUT):
        self.opener, self.sleep, self.mono, self.limit, self.gap, self.last = opener, sleep, mono, limit, GAP, None

    def call(self, method, url, headers=None, body=None, cap=CAP):
        """(status, body). A 3xx or error status comes back as its code with an empty body."""
        parts = urlsplit(url)
        if parts.scheme != "https" or parts.netloc != HOST:
            raise Stop("foreign-host")
        if self.last is not None and self.mono() - self.last < self.gap:
            self.sleep(self.gap - (self.mono() - self.last))
        request = urllib.request.Request(url, data=body, method=method, headers=dict(headers or {}) | {"User-Agent": AGENT})
        try:
            return transport(self.opener, request, self.limit, cap, self.mono)
        except Stop:
            raise
        except TimeoutError:
            raise Stop("timeout") from None
        except urllib.error.URLError as error:
            raise Stop("timeout" if isinstance(error.reason, TimeoutError) else "network-error") from None
        except (OSError, http.client.HTTPException, ValueError):
            raise Stop("network-error") from None
        finally:
            self.last = self.mono()


# L06.02 Robots.

def _rules(text):
    """(rules, crawl delay or None) of the robots.txt group for us: the groups naming our agent
    token if there are any, else those of "*". A rule is (length, allowed, compiled pattern)."""
    groups, agents, open_group = [], [], False
    for line in text.splitlines():
        name, colon, value = line.split("#", 1)[0].partition(":")
        name, value = name.strip().lower(), value.strip()
        if not colon:
            continue
        if name == "user-agent":
            if open_group or not groups:
                groups.append(([], [], []))
            groups[-1][0].append(value.lower().split("/")[0])
            open_group = False
            continue
        if not groups:
            continue
        open_group = True
        if name in ("allow", "disallow") and value:
            pattern = re.compile(re.escape(value).replace(r"\*", ".*").replace(r"\$", "$"))
            groups[-1][1].append((len(value), name == "allow", pattern))
        elif name == "crawl-delay":
            try:
                delay = float(value)
            except ValueError:
                continue
            if delay >= 0 and delay != float("inf"):
                groups[-1][2].append(delay)
    chosen = [g for g in groups if AGENT_TOKEN in g[0]] or [g for g in groups if "*" in g[0]]
    return [r for g in chosen for r in g[1]], max((d for g in chosen for d in g[2]), default=None)


def blocked(text, paths):
    """The first of `paths` (with their query) that the robots.txt rules for us disallow, or
    None. The longest matching rule wins and Allow wins a tie."""
    return match(_rules(text)[0], paths)


def match(rules, paths):
    """blocked() for rules that _rules already parsed (parse once, match many)."""
    for path in paths:
        best = max(((n, allow) for n, allow, pattern in rules if pattern.match(path)), default=None)
        if best is not None and not best[1]:
            return path
    return None


def crawl_delay(text):
    """The Crawl-delay in seconds for us, or None."""
    return _rules(text)[1]


def _robots(session):
    """The parsed robots.txt rules ([] when there is none), parsed once per round; the previews are
    checked against them one by one."""
    status, body = session.call("GET", ROBOTS, {"Accept": "text/plain"}, cap=ROBOTS_CAP)
    if status == 404:
        return []
    if status != 200:
        raise Stop("robots-unavailable")
    text = body.decode("utf-8", "replace")
    paths = [urlsplit(url).path + ("?" + urlsplit(url).query if urlsplit(url).query else "") for url in (PAGE, LIST, TREE)]
    rules, delay = _rules(text)  # the one parse of the round
    if match(rules, paths):
        raise Stop("robots-disallow")
    if delay is not None and delay > MAX_DELAY:
        raise Stop("crawl-delay-too-long")
    if delay is not None and delay > GAP:
        session.gap = delay
    return rules


# L06.02 Round.

def _json(session, method, url, headers, body, parse, label):
    status, data = session.call(method, url, headers, body)
    if status != 200:
        raise Stop("redirect" if 300 <= status < 400 else f"http-{status}")
    try:
        return parse(data)
    except p.Refused as refused:
        if refused.args[0] == "not-json":
            raise Stop("login-or-captcha" if _WALL.search(data[:200000]) else label + "-not-json") from None
        raise Stop(f"{label}-{refused.args[0]}") from None


def _stamp(moment):
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _asked(row_id):
    """The path and query of one preview, as robots.txt rules see it."""
    parts = urlsplit(PREVIEW + str(row_id))
    return parts.path + "?" + parts.query


def _miss(misses, key, ending=False):
    """One more miss for `key`. An outcome that ends the phase may be the portal's fault, not the
    tender's, so it never takes a tender past ENDING_MISSES: only a 404 (or another status that
    does not end the phase) or a refused preview can bring it to MISS_LIMIT."""
    misses[key] = min(misses.get(key, 0) + 1, ENDING_MISSES if ending else MISS_LIMIT)


def _queue(rows, misses, epoch):
    """The candidate order: fewest misses first, newest published first (then the higher id) at 0
    and 1 miss. At ENDING_MISSES a tender may be one that always ends the phase, so newest first
    would let the newest such tender lead every round and starve the others for good: there the
    order is sha256 of "<epoch // MIN_INTERVAL in seconds>:<id>", a new draw each round (rounds are
    at least MIN_INTERVAL apart) that is fair at any cadence and needs no state."""
    window = epoch // int(MIN_INTERVAL.total_seconds())

    def key(r):
        count = misses.get(str(r.id), 0)
        draw = sha256(f"{window}:{r.id}".encode()).hexdigest() if count >= ENDING_MISSES else ""
        return count, draw, -r.published, -r.id
    return sorted(rows, key=key)


def _details(session, headers, rows, old, misses, max_details, wall, robots, epoch=0):
    """(details, {reason: count}, misses) for the tenders still listed. Stored details are kept,
    those stored before L09.01 (no "docs" or "pay") included; each open tender without one is asked for
    once in _queue order (`epoch`: the round instant in epoch seconds), at most max_details of them,
    and none started at or after `wall` seconds from now. A tender whose preview robots.txt closes
    is counted (detail-robots-disallow) and not asked. A refused preview or a status that is no
    success (404 ...) is counted as detail-<reason> and is a miss; after MISS_LIMIT misses the
    tender is not asked again. A timeout, network error, too large an answer, 401, 403, 429, 5xx,
    redirect or login/captcha page ends the phase and counts a miss for the tender it ended at, up
    to ENDING_MISSES: such a tender goes to the back of the queue and cannot block the others for
    good, and no outage, however long, drops a tender. Nothing here ever raises Stop."""
    keep, counts, begun = dict(old), Counter(), session.mono()
    todo = []
    for r in rows:
        if r.status == p.OPEN_STATUS and not r.cancelled and str(r.id) not in keep and misses.get(str(r.id), 0) < MISS_LIMIT:
            if match(robots, [_asked(r.id)]):
                counts["detail-robots-disallow"] += 1
            else:
                todo.append(r)
    todo = _queue(todo, misses, epoch)[:max_details]
    for row in todo:
        due = session.mono() if session.last is None else max(session.mono(), session.last + session.gap)
        if due - begun >= wall:
            break
        key = str(row.id)
        try:
            status, body = session.call("POST", PREVIEW + key, headers, b"", DETAIL_CAP)
        except Stop as stop:
            counts["detail-" + stop.args[0]] += 1
            _miss(misses, key, ending=True)  # the tender the phase ended at goes to the back of the queue
            break
        if status != 200:
            counts[f"detail-http-{status}"] += 1
            ending = status in (401, 403, 429) or 300 <= status < 400 or status >= 500
            _miss(misses, key, ending)
            if ending:
                break
            continue
        try:
            found = p.detail(body, row.id)
        except p.Refused as refused:
            reason = refused.args[0]
            if reason == "not-json" and _WALL.search(body[:200000]):
                counts["detail-login-or-captcha"] += 1
                _miss(misses, key, ending=True)
                break
            counts[reason if reason.startswith("detail-") else "detail-" + reason] += 1
            _miss(misses, key)
            continue
        misses.pop(key, None)
        pay = found.pay
        keep[key] = {"estimate": found.estimate, "offices": list(found.offices),
                     "docs": [[d.name, d.kind, d.size, d.ref] for d in found.docs],
                     "pay": {"emd": pay.emd, "fee": pay.fee, "processing": pay.processing, "exempt": pay.exempt}}
    return dict(sorted(keep.items(), key=lambda kv: int(kv[0]))), dict(sorted(counts.items())), misses


def round_trip(session, clock, old=None, max_details=MAX_DETAILS, wall=DETAIL_WALL):
    """One round: (the state data to store, {reason: count} of refused previews, why the detail phase
    was skipped or None), or Stop. The details are read after the list and the tree, so no detail
    problem can lose them."""
    robots = _robots(session)
    status, page = session.call("GET", PAGE, {"Accept": "text/html,application/xhtml+xml"})
    if status != 200:
        raise Stop("redirect" if 300 <= status < 400 else f"http-{status}")
    html = page.decode("utf-8", "replace")
    try:
        auth, org = p.token(html), p.org_id(html)
    except p.Refused as refused:
        raise Stop(refused.args[0]) from None
    if org != ORG:
        raise Stop("unexpected-org")
    headers = {"Content-Type": "application/json;charset=utf-8;", "Authorization": auth, "Referer": PAGE,
               "Accept": "application/json, text/plain, */*"}
    rows, refused = _json(session, "POST", LIST, headers, b'{"orgId":"%s"}' % ORG.encode(), p.tenders, "tenders")
    fetched = _stamp(clock())  # the instant the tender list arrived
    depts, lost = _json(session, "POST", TREE, headers, b"", p.departments, "departments")
    data = {"departments": {str(i): [name, parent] for i, (name, parent) in sorted(depts.items())},
            "fetched_at": fetched, "refused": dict(sorted((refused | lost).items())),
            "rows": [{k: getattr(r, k) for k in _FIELDS} for r in sorted(rows, key=lambda r: r.id)]}
    listed = {str(r.id) for r in rows}
    stored = {k: v for k, v in (old or {}).get("details", {}).items() if k in listed}  # the others left the list
    misses = {k: v for k, v in (old or {}).get("detail_misses", {}).items() if k in listed}
    counts, skipped = {}, None
    if max_details > 0:
        skipped = "crawl-delay" if session.gap > GAP else "robots-disallow" if match(robots, [urlsplit(PREVIEW).path]) else None
        if skipped is None:
            epoch = int(ex._instant(fetched).timestamp())  # the round instant, as the state records it
            stored, counts, misses = _details(session, headers, rows, stored, misses, max_details, wall, robots, epoch)
    if max_details > 0 or stored:
        data["details"] = stored
    if misses:
        data["detail_misses"] = misses
    return data, counts, skipped


# L06.02 State.

def _valid(data):
    """Sealed does not mean sane: the shape export relies on, or the file is Corrupt."""
    def whole(v, low=0):
        return type(v) is int and v >= low
    try:
        assert set(data) - {"details", "detail_misses"} == {"departments", "fetched_at", "refused", "rows"}
        assert isinstance(data["fetched_at"], str) and _STAMP.fullmatch(data["fetched_at"]) and ex._instant(data["fetched_at"])
        assert all(re.fullmatch(r"[1-9][0-9]{0,17}", k) and isinstance(v, list) and len(v) == 2 and isinstance(v[0], str)
                   and v[0] and whole(v[1]) for k, v in data["departments"].items())
        assert all(isinstance(k, str) and whole(v, 1) for k, v in data["refused"].items())
        for row in data["rows"]:
            assert set(row) == set(_FIELDS) and whole(row["id"], 1) and whole(row["dept"], 1)
            assert all(isinstance(row[k], str) and row[k] for k in ("ref", "title"))
            assert all(whole(row[k], 1) for k in ("published", "end")) and type(row["cancelled"]) is bool
            assert type(row["status"]) is int
        for key, value in data.get("details", {}).items():
            assert re.fullmatch(r"[1-9][0-9]{0,17}", key) and set(value) - {"docs", "pay"} == set(_DETAIL_FIELDS)
            assert value["estimate"] is None or (type(value["estimate"]) is int and 0 < value["estimate"] <= p.ESTIMATE_MAX)
            assert isinstance(value["offices"], list) and len(value["offices"]) <= p.MAX_DEPTH
            assert all(isinstance(o, str) and p._text(o, p.NAME_LIMIT) == o for o in value["offices"])
            docs = value.get("docs", [])  # a detail stored before L09.01 has none
            assert isinstance(docs, list) and len(docs) <= p.MAX_DOCS
            # Each stored doc must be exactly what attachment() gives for its name and ref today, so
            # ref passed every rule. This re-validates docs stored by earlier rounds: a later change
            # to _text, the ref pattern or DOC_KINDS can make an existing state corrupt, and needs
            # a migration of the stored docs.
            for doc in docs:
                assert isinstance(doc, list) and len(doc) == 4 and (doc[2] is None or type(doc[2]) is int)
                assert p.attachment(doc[0], doc[3]) == p.Doc(*doc)
            if "pay" in value:  # a detail stored before L09.01 has none
                pay = value["pay"]
                assert isinstance(pay, dict) and set(pay) == set(_PAY_FIELDS)
                assert all(pay[k] is None or (type(pay[k]) is int and 0 <= pay[k] <= p.PAY_MAX) for k in _PAY_FIELDS[:3])
                assert pay["exempt"] is None or (type(pay["exempt"]) is bool and pay["emd"] is not None)
        for key, count in data.get("detail_misses", {}).items():
            assert re.fullmatch(r"[1-9][0-9]{0,17}", key) and type(count) is int and 1 <= count <= MISS_LIMIT
    except (AssertionError, TypeError, AttributeError):
        raise st.Corrupt("shape") from None


def load_state(path):
    """The data of a sealed state file, None when there is no file, st.Corrupt for anything else."""
    try:
        raw = Path(path).read_bytes()
    except FileNotFoundError:
        return None
    try:
        doc = json.loads(raw)
        if not (isinstance(doc, dict) and isinstance(doc.get("data"), dict)
                and st.canon(doc) == raw and st._seal(KIND, doc["data"]) == raw):
            raise ValueError("seal does not verify")
        _valid(doc["data"])
    except (ValueError, TypeError, KeyError, AttributeError, RecursionError, st.Corrupt):
        raise st.Corrupt(f"{Path(path).name} is corrupted or was changed; refusing to reset it") from None
    return doc["data"]


def save_state(path, data):
    """Write atomically; False (and no write) when the file already holds these bytes."""
    raw = st._seal(KIND, data)
    try:
        if path.read_bytes() == raw:
            return False
    except FileNotFoundError:
        pass
    ex.write_atomic(path, raw)
    return True


def _attempt(path):
    """The instant of the last attempt, or None when the file is missing, unreadable or not a stamp
    (it is then overwritten, so it can never block a round for good)."""
    try:
        return ex._instant(path.read_bytes().decode("ascii"))
    except (OSError, ValueError):
        return None


def fetch(state_dir, *, opener, sleep=time.sleep, mono=time.monotonic, clock=lambda: datetime.now(timezone.utc),
          limit=TIMEOUT, max_details=MAX_DETAILS, detail_wall=DETAIL_WALL):
    """Run one round. Returns (exit code, summary of counts)."""
    summary = dict(status="refused", rows=0, refused={}, departments=0, changed=False)
    root = Path(state_dir)
    if not root.is_dir():
        return 2, summary | {"reasons": ["state-dir-missing"]}
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return 2, summary | {"reasons": ["already-running"]}
        try:
            old = load_state(root / STATE)  # a damaged state file is never replaced
        except st.Corrupt:
            return 2, summary | {"reasons": ["state-corrupt"]}
        except OSError:
            return 3, summary | {"status": "io-error"}
        now = clock()
        last = _attempt(root / ATTEMPT)
        recent = lambda t: t is not None and timedelta(0) <= now - t < MIN_INTERVAL  # a future instant blocks nothing
        if recent(ex._instant(old["fetched_at"]) if old is not None else None) or recent(last):
            return 0, summary | {"status": "too-soon", "rows": len(old["rows"]) if old else 0,
                                 "refused": old["refused"] if old else {}, "departments": len(old["departments"]) if old else 0}
        try:
            ex.write_atomic(root / ATTEMPT, _stamp(now).encode())  # a failed round counts as an attempt too
        except OSError:
            return 3, summary | {"status": "io-error"}
        try:
            data, counts, skipped = round_trip(Session(opener, sleep, mono, limit), clock, old, max_details, detail_wall)
        except Stop as stop:
            return 2, summary | {"status": "stopped", "reasons": [stop.args[0]]}
        summary |= {"rows": len(data["rows"]), "refused": data["refused"], "departments": len(data["departments"])}
        if max_details:
            summary |= {"details": len(data["details"]), "detail_refused": counts, "detail_skipped": skipped}
        try:
            summary["changed"] = save_state(root / STATE, data)
        except OSError:
            return 3, summary | {"status": "io-error"}
        return 0, summary | {"status": "written" if summary["changed"] else "unchanged"}
    finally:
        os.close(fd)


def main(argv=None, **injected):
    ap = argparse.ArgumentParser(prog="eproc2_fetch", description="Fetch the open Bihar eproc2 tenders into the state directory.")
    ap.add_argument("--state-dir", required=True, help="where bihar.json is kept")
    ap.add_argument("--use-proxy", action="store_true", help="honour the proxy environment variables (ignored otherwise)")
    ap.add_argument("--max-details", type=int, default=MAX_DETAILS, help="tender previews to read per round (0: none)")
    ap.add_argument("--detail-wall", type=float, default=DETAIL_WALL,
                    help=f"seconds after which no preview is started (default {DETAIL_WALL:g}, at most {MAX_DETAIL_WALL:g})")
    args = ap.parse_args(argv)
    if not (math.isfinite(args.detail_wall) and 0 < args.detail_wall <= MAX_DETAIL_WALL):
        ap.error(f"--detail-wall must be above 0 and at most {MAX_DETAIL_WALL:g} seconds")
    injected.setdefault("max_details", max(0, args.max_details))
    injected.setdefault("detail_wall", args.detail_wall)  # L10.06: the parallel live job gives Bihar the whole job
    if "opener" not in injected:
        injected["opener"] = make_opener(args.use_proxy)
    code, summary = fetch(args.state_dir, **injected)
    print(json.dumps(summary, sort_keys=True, separators=(",", ":")))
    return code


if __name__ == "__main__":
    sys.exit(main())
