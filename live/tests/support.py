"""Synthetic publishers, an in-memory network and a socket tripwire. No live hosts."""
import asyncio
from copy import deepcopy
from datetime import datetime, timedelta
import socket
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
    "active": PORTAL + "/tenders/active",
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


# Public-looking addresses as in network/tests. Data for the fakes only, never contacted.
ADDRESSES = {"bids.example": "93.184.216.34", "cdn.example": "93.184.216.35",
             "mirror.example": "93.184.216.36", "unlisted.example": "93.184.216.37",
             "other.example": "93.184.216.38"}
IDENTITY = dict(buyer="district", source_id="portal", tenant="north", selector="all")
AGENT = "ContractV3/1 (ops@contract.example)"


def grant(key, origin, path):
    return dict(id=key, origin=origin, path=path, addresses=[ADDRESSES[host(origin)]])


def profile():
    listing = RESOURCES["latest"]
    citation = dict(kind="official", source="District directory", observed_at=START)
    routes = dict(latest=("latest", "listing"), active=("active", "listing"),
                  corrigenda=("corrigenda", "correction"),
                  notice=("notice", "detail"), boq=("boq", "document"),
                  external=("external", "document"), foreign=("foreign", "document"),
                  mirror=("mirror", "listing"), other=("portal-other", "document"))
    spec = dict(
        onboarding=dict(candidates=[dict(IDENTITY, display_name="District tenders", url=listing)],
                        links=[dict(IDENTITY, url=listing, evidence=citation)]),
        revision="r1", agent=AGENT,
        allowlist=[grant("portal", PORTAL, "/tenders/"), grant("files", PORTAL, "/files/"),
                   grant("cdn", CDN, "/files/"), grant("mirror", MIRROR, "/district/")],
        panel=panel(),
        routes={key: dict(resource=resource, kind=kind, interval_minutes=60)
                for key, (resource, kind) in routes.items()})
    spec["routes"]["boq"]["redirects"] = ["cdn-boq", "cdn-final"]
    return spec


class Clock:
    def __init__(self, at=AT):
        self.moment = datetime.fromisoformat(at)

    def __call__(self):
        return self.moment

    def advance(self, minutes=0, seconds=0):
        self.moment += timedelta(minutes=minutes, seconds=seconds)


def ok(body=BODY):
    return b"HTTP/1.1 200 OK\r\nContent-Length: %d\r\n\r\n" % len(body) + body


def moved(location):
    return f"HTTP/1.1 302 Found\r\nLocation: {location}\r\n\r\n".encode()


def status(code):
    return f"HTTP/1.1 {code} Synthetic\r\nContent-Length: 0\r\n\r\n".encode()


STALL = "stall"   # headers promise a body that never arrives
HANG = "hang"     # the peer accepts the request and never answers


class Drip:
    """Declare `size` bytes, then send one every `seconds`. Each read is prompt, the whole is slow."""

    def __init__(self, size, seconds):
        self.size, self.seconds = size, seconds

    async def feed(self, reader):
        reader.feed_data(b"HTTP/1.1 200 OK\r\nContent-Length: %d\r\n\r\n" % self.size)
        for _ in range(self.size):
            await asyncio.sleep(self.seconds)
            reader.feed_data(b"x")
        reader.feed_eof()


class _Reader(asyncio.StreamReader):
    def __init__(self, net):
        super().__init__(limit=8192)
        self.net = net

    async def readline(self):
        line = await super().readline()
        self.net.consumed += len(line)
        return line

    async def read(self, n=-1):
        data = await super().read(n)
        self.net.consumed += len(data)
        return data


class _Writer:
    def __init__(self, net, reader, peer):
        self.net, self.reader, self.peer = net, reader, peer
        self.transport = self

    def get_extra_info(self, key):
        return {"peername": self.peer, "ssl_object": "synthetic-tls"}.get(key)

    def write(self, data):
        head, *lines = data.decode("ascii").split("\r\n")
        method, target, _ = head.split(" ")
        headers = dict(line.split(": ", 1) for line in lines if line)
        url = "https://" + headers["Host"] + target
        self.net.wire.append(dict(method=method, url=url, headers=sorted(headers),
                                  agent=headers["User-Agent"]))
        self.net.serve(url, self.reader)

    async def drain(self):
        pass

    def abort(self):
        self.net.closed += 1

    close = abort


class FakeNet:
    """In-memory resolver and connector. Every lookup, connection and request is recorded."""

    def __init__(self, pages=None, dns=None):
        # A list serves its responses in order and then repeats the last one.
        self.pages = {url: list(page) if isinstance(page, list) else page
                      for url, page in (pages or {}).items()}
        self.dns = {name: [ip] for name, ip in ADDRESSES.items()} if dns is None else dns
        self.lookups, self.connections, self.wire = [], [], []
        self.closed = self.consumed = 0
        self.stalled = asyncio.Event()
        self.tasks = []

    async def resolve(self, name, port):
        self.lookups.append(name)
        if name not in self.dns:
            raise socket.gaierror("synthetic")
        return list(self.dns[name])

    async def connect(self, address, port, **options):
        self.connections.append(dict(address=address, port=port,
                                     host=options.get("server_hostname"),
                                     tls=options.get("ssl") is not None))
        reader = _Reader(self)
        return reader, _Writer(self, reader, (address, port))

    def serve(self, url, reader):
        response = self.pages.get(url, status(404))
        if isinstance(response, list):
            response = response.pop(0) if len(response) > 1 else response[0]
        if isinstance(response, Drip):
            self.tasks.append(asyncio.get_running_loop().create_task(response.feed(reader)))
            self.stalled.set()
        elif response == HANG:
            self.stalled.set()
        elif response == STALL:
            reader.feed_data(b"HTTP/1.1 200 OK\r\nContent-Length: 512\r\n\r\n")
            self.stalled.set()
        else:
            reader.feed_data(response)
            reader.feed_eof()

    def hosts(self):
        return [entry["url"].split("/")[2] for entry in self.wire]
