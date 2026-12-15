"""Shared offline fixtures for the L06 tests (Bihar eproc2): a synthetic open-area listing, tender
list and organisation tree, a fake clock and a fake opener. Every name, reference and title is
invented; the guest token is a made-up JWT. The tripwire is the one of support.py."""
from datetime import datetime, timezone
import email.message
import io
import json
from pathlib import Path
import _socket
import socket
import tempfile
import threading
import time
from unittest import TestCase
from unittest.mock import patch
import urllib.error

import support

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "tests" / "fixtures"
LISTING = (FIXTURES / "bihar-listing.html").read_bytes()
TENDERS = (FIXTURES / "bihar-tenders.json").read_bytes()
DEPARTMENTS = (FIXTURES / "bihar-departments.json").read_bytes()
EDITION = FIXTURES / "bihar-edition.json"
MANIFEST = FIXTURES / "bihar-current.json"
TOKEN = "Bearer eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJkZW1vLWd1ZXN0IiwiZXhwIjoxfQ.c2lnbmF0dXJlLWRlbW8"
HOST = "https://eproc2.bihar.gov.in"
PAGE = HOST + "/EPSV2Web/openarea/tenderListingPage.action"
LIST = HOST + "/EPSV2Web/rest/openarea/getTenderList"
TREE = HOST + "/EPSV2Web/rest/organization/loadAllDeptWithParent?orgId=538"
ROBOTS = HOST + "/robots.txt"
NOW = datetime(2026, 12, 20, 6, 0, tzinfo=timezone.utc)
STAMP = "2026-12-20T06:00:00Z"
ISO = "2026-12-20T06:00:00+00:00"
CONTACT = ("x-contact-email", "x-contact-name", "x-contact-address", "x-contact-phone")


def dump(value):
    return json.dumps(value, separators=(",", ":")).encode()


def rows():
    return json.loads(TENDERS)


def tree():
    return json.loads(DEPARTMENTS)


def files(path):
    """Everything under `path` with its bytes (None for a directory), inode and modification time."""
    return {str(p.relative_to(path)): (p.read_bytes() if p.is_file() else None, p.stat().st_ino, p.stat().st_mtime_ns)
            for p in sorted(path.rglob("*"))}


def quiet(path):
    """files() without the attempt file, which every started round touches."""
    return {k: v for k, v in files(path).items() if v[0] is not None and not k.endswith("bihar.attempt")}


def names(path):
    return sorted(p.name for p in path.iterdir() if p.name != "bihar.attempt")


class Offline(TestCase):
    """The tripwire and a temporary directory holding state/ and editions/."""
    def setUp(self):
        super().setUp()
        support.tripwire(self)
        self.dir = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.state, self.editions = self.dir / "state", self.dir / "editions"
        self.state.mkdir()
        self.editions.mkdir()


class Clock:
    """A monotonic clock, a wall clock and a sleep that only moves the clock."""
    def __init__(self, wall=NOW):
        self.t, self.wall, self.slept = 1000.0, wall, []

    def mono(self):
        return self.t

    def sleep(self, seconds):
        self.slept.append(seconds)
        self.t += seconds

    def clock(self):
        return self.wall


class Response:
    def __init__(self, clock, status, body, took):
        self.status, self.clock, self.took, self.body = status, clock, took, io.BytesIO(body)
        self.headers = email.message.Message()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self, n=-1):
        self.clock.t += self.took
        self.took = 0  # time passes once, however many reads follow
        return self.body.read(n)

    read1 = read

    def close(self):
        pass


class Opener:
    """Serves {(method, url): (status, body)} and records each call with its start and end time. A
    route whose value is an exception instance raises it instead."""
    def __init__(self, clock, routes, took=1.0):
        self.clock, self.routes, self.took, self.calls = clock, routes, took, []

    def open(self, request, timeout=None):
        key = (request.get_method(), request.full_url)
        call = dict(method=key[0], url=key[1], headers={k.lower(): v for k, v in request.header_items()},
                    body=request.data, timeout=timeout, start=self.clock.t)
        self.calls.append(call)
        served = self.routes[key]
        if isinstance(served, BaseException):
            raise served
        status, body = served
        response = Response(self.clock, status, body, self.took)
        call["end"] = self.clock.t + self.took
        if status >= 300:
            self.clock.t += self.took  # an error answer takes its time too
            raise urllib.error.HTTPError(key[1], status, "x", response.headers, response)
        return response


def routes(**changes):
    base = {("GET", ROBOTS): (404, b""), ("GET", PAGE): (200, LISTING), ("POST", LIST): (200, TENDERS),
            ("POST", TREE): (200, DEPARTMENTS)}
    base.update({k: v for k, v in changes.items()})
    return base


def run(state, *, route=None, clock=None, took=1.0, **options):
    """One fetch round against a fake opener. Returns (code, summary, opener, clock)."""
    from live import eproc2_fetch as fetch
    clock = clock or Clock()
    opener = Opener(clock, route or routes(), took)
    options.setdefault("max_details", 0)  # the L06 tests know no previews; the L08 tests ask for them
    code, summary = fetch.fetch(state, opener=opener, sleep=clock.sleep, mono=clock.mono, clock=clock.clock, **options)
    return code, summary, opener, clock


# A real loopback server for the transport tests. The genuine functions are the C ones, which no
# tripwire replaces (another suite swaps the Python-level names for good), and a test lets through
# exactly one address: 127.0.0.1 and one port.
_connect, _lookup = _socket.socket.connect, _socket.getaddrinfo


def allow_loopback(case, port):
    """Re-arm the tripwire on top of support.tripwire so only 127.0.0.1:port may be reached."""
    def guard(address):
        if tuple(address[:2]) != ("127.0.0.1", port):
            raise AssertionError(f"tripwire: {address}")

    def connect(self, address):
        guard(address)
        return _connect(self, address)

    def create(address, timeout=socket._GLOBAL_DEFAULT_TIMEOUT, *args, **kwargs):
        guard(address)
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        if timeout is not socket._GLOBAL_DEFAULT_TIMEOUT:
            sock.settimeout(timeout)
        sock.connect(address)
        return sock

    def lookup(host, service, *args, **kwargs):
        guard((host, service))
        return _lookup(host, service, *args, **kwargs)
    for target, new in (("socket.socket.connect", connect), ("socket.create_connection", create), ("socket.getaddrinfo", lookup)):
        patcher = patch(target, new)
        patcher.start()
        case.addCleanup(patcher.stop)


class Slow:
    """A loopback HTTP server that sends `head` at once and then `drip` one byte at a time, `pause`
    seconds apart, until it is stopped or the client goes away."""
    def __init__(self, head, drip=b"x", pause=0.05):
        self.head, self.drip, self.pause, self.stop = head, drip, pause, threading.Event()
        self.listener = socket.socket()
        self.listener.bind(("127.0.0.1", 0))
        self.listener.listen(5)
        self.port = self.listener.getsockname()[1]
        self.url = f"http://127.0.0.1:{self.port}/"
        self.thread = threading.Thread(target=self.serve, daemon=True)
        self.thread.start()

    def serve(self):
        self.listener.settimeout(0.2)
        while not self.stop.is_set():
            try:
                client, _ = self.listener.accept()
            except OSError:
                continue
            threading.Thread(target=self.talk, args=(client,), daemon=True).start()

    def talk(self, client):
        try:
            client.settimeout(2)
            client.recv(65536)
            client.sendall(self.head)
            while not self.stop.is_set():
                client.sendall(self.drip)
                time.sleep(self.pause)
        except OSError:
            pass
        finally:
            client.close()

    def close(self):
        self.stop.set()
        self.listener.close()
