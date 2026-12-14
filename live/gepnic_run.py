"""GePNIC executor and portal run. This is the only module that can reach the network, and only
through an injectable transport: transport(method, url, headers, body) -> (status, body)."""
from collections import namedtuple
import http.client
import ssl
import time
import urllib.error
import urllib.request

from live import gepnic as g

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
