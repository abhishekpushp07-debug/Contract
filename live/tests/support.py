"""Synthetic publishers and a socket tripwire. No live hosts or real addresses are used."""
from copy import deepcopy
from unittest.mock import patch


PORTAL = "https://bids.example"
CDN = "https://cdn.example"
MIRROR = "https://mirror.example"
UNLISTED = "https://unlisted.example"
FOREIGN = "https://other.example"
START, END = "2000-01-01T00:00:00Z", "2099-01-01T00:00:00Z"
AT = "2026-12-01T09:00:00Z"
LATER = "2026-12-01T10:01:00Z"
OWNER = "District"
BODY = b"<html><table><tr><td>Bridge works</td></tr></table></html>"

RESOURCES = {
    "latest": PORTAL + "/tenders/latest",
    "corrigenda": PORTAL + "/tenders/corrigenda",
    "notice": PORTAL + "/tenders/notice-7",
    "boq": PORTAL + "/files/boq-7",
    "cdn-boq": CDN + "/files/boq-7",
    "cdn-final": CDN + "/files/boq-7-final",
    "portal-other": PORTAL + "/files/boq-9",
    "external": UNLISTED + "/files/boq-8",
    "mirror": MIRROR + "/district/latest",
    "foreign": FOREIGN + "/files/boq-7",
}
# Publisher terms grant every action by default. Tests remove or change one at a time.
GRANTS = dict(retrieve={}, listing=dict(min_minutes=60), detail={}, metadata={},
              retain=dict(days=30), mirror={}, extract={}, derivative={})

_TRIPWIRES = (
    "socket.socket.connect", "socket.socket.connect_ex", "socket.socket.sendto",
    "socket.create_connection", "socket.getaddrinfo",
    "asyncio.base_events.BaseEventLoop.create_connection",
    "asyncio.base_events.BaseEventLoop.getaddrinfo",
    "asyncio.base_events.BaseEventLoop.sock_connect",
)


def tripwire(case):
    """Fail the test on any real connection attempt or DNS query."""
    for name in _TRIPWIRES:
        patcher = patch(name, side_effect=AssertionError("tripwire: " + name))
        patcher.start()
        case.addCleanup(patcher.stop)


def host(origin):
    return origin.split("://", 1)[1]


def terms(origin):
    rules = [dict({"class": "notice"}, id=action, action=action, path="/", owner=OWNER,
                  effect="allow", start=START, end=END, **extra)
             for action, extra in GRANTS.items()]
    return dict(id="terms-" + host(origin).split(".")[0], origin=origin, url=origin + "/terms",
                observed_at=START, evidence="Synthetic terms", rules=rules,
                robots=dict(url=origin + "/robots.txt", disallow=[]))


def panel():
    origins = sorted({"https://" + url.split("/")[2] for url in RESOURCES.values()})
    return dict(snapshots=[terms(origin) for origin in origins],
                resources=[dict({"class": "notice"}, id=key, url=url, owner=OWNER)
                           for key, url in RESOURCES.items()])


def rules(spec, origin=PORTAL):
    snapshot, = (s for s in spec["snapshots"] if s["origin"] == origin)
    return snapshot["rules"]


def rule(spec, action, origin=PORTAL):
    found, = (r for r in rules(spec, origin) if r["action"] == action)
    return found


def without(spec, action, origin=PORTAL):
    spec = deepcopy(spec)
    found = rules(spec, origin)
    found[:] = [r for r in found if r["action"] != action]
    return spec
