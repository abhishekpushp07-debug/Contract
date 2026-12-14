"""Shared fixtures. Importing this module arms the socket tripwire first."""
import socket
import unittest


def _tripwire(*_args, **_kwargs):
    raise AssertionError("network access attempted")


def arm():
    # The constructor stays intact: asyncio needs local socket pairs.
    for owner, name in ((socket.socket, "connect"), (socket.socket, "connect_ex"),
                        (socket.socket, "sendto"), (socket, "create_connection"),
                        (socket, "getaddrinfo")):
        setattr(owner, name, _tripwire)


arm()

from datetime import UTC, datetime  # noqa: E402

from live.scan import (HostBudget, PageView, Row, freeze_plan, resume_sync,  # noqa: E402
                       scan_sync)

HOST = "etender.example"
BINDING = ("src-nic-bihar", "bihar", "listing")


def clock():
    return datetime(2026, 4, 2, 4, 30, tzinfo=UTC)


class Tripwire(unittest.TestCase):
    def test_tripwire_fires(self):
        sock = None
        try:
            sock = socket.socket()
            with self.assertRaises(AssertionError):
                sock.connect(("192.0.2.1", 443))
            with self.assertRaises(AssertionError):
                sock.connect_ex(("192.0.2.1", 443))
            with self.assertRaises(AssertionError):
                sock.sendto(b"x", ("192.0.2.1", 443))
            with self.assertRaises(AssertionError):
                socket.create_connection(("192.0.2.1", 443))
            with self.assertRaises(AssertionError):
                socket.getaddrinfo("example.invalid", 443)
        finally:
            if sock is not None:
                sock.close()

    def test_local_socket_pairs_still_work(self):
        one, two = socket.socketpair()
        one.close()
        two.close()


def spec(**change):
    return dict(
        dates=["2026-04-01", "2026-04-02"], categories=["works", "goods"],
        events=["published", "corrigendum"], low_volume_max=2,
        source_key=BINDING[0], tenant=BINDING[1], route=BINDING[2], host=HOST,
        valid_from="2026-03-01T00:00:00Z", valid_until="2026-06-01T00:00:00Z",
        offices=[
            dict(office="PWD-DIV-PATNA-01", buyer="BR-PWD", observed=40),
            dict(office="PWD-DIV-GAYA-02", buyer="BR-PWD", observed=1),
            dict(office="RWD-DIV-ARARIA-07", buyer="BR-RWD", observed=0),
            dict(office="WRD-DIV-KOTA-03", buyer="RJ-WRD", observed=9, categories=["works"]),
            dict(office="DEO-DIV-SAHARSA-05", buyer="BR-DEO", observed=2),
            dict(office="MPD-DIV-REWA-09", buyer="MP-MPD", observed=3),
        ], **change)


def row(item):
    if isinstance(item, Row):
        return item
    return Row(*item) if isinstance(item, tuple) else Row(tender_id=item)


def mk(page, refs, nxt, coverage="rows", reason=None, binding=BINDING):
    return PageView(page, tuple(row(r) for r in refs), coverage, *binding, "0" * 64, nxt, reason)


def rows(page, refs, nxt):
    return mk(page, refs, nxt)


class Site:
    """Scripted listing: cursor -> view (or list answered in call order, or an exception)."""

    def __init__(self, script):
        self.script, self.log = script, []

    @property
    def calls(self):
        return [c for c, _p, _a in self.log]

    @property
    def purposes(self):
        return [p for _c, p, _a in self.log]

    async def __call__(self, cursor, purpose="walk", attempt=1):
        self.log.append((cursor, purpose, attempt))
        answers = self.script[cursor]
        if isinstance(answers, Exception):
            raise answers
        if not isinstance(answers, list):
            answers = [answers]
        n = sum(1 for c in self.calls if c == cursor) - 1
        return answers[min(n, len(answers) - 1)]


def target(plan=None):
    plan = plan or freeze_plan(spec())
    return plan, dict(plan=plan, expected_plan=plan["sha256"], group="2026-04-01/works",
                      office="PWD-DIV-PATNA-01", event="published")


def run(site, limit=10, start="c1", book=None, plan=None, **extra):
    _, args = target(plan)
    return scan_sync(start_cursor=start, fetch_page=site, budget=HostBudget(HOST, limit),
                     clock=extra.pop("clock", clock), cursor_book=book, **args, **extra)


def again(previous, site, limit=10, book=None, plan=None, **extra):
    plan, _ = target(plan)
    return resume_sync(plan, plan["sha256"], previous, site, HostBudget(HOST, limit), clock,
                       cursor_book=book, **extra)
