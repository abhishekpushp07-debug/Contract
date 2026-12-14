"""Shared fixtures. Importing this module arms the socket tripwire first."""
import socket
import unittest


def _tripwire(*_args, **_kwargs):
    raise AssertionError("network access attempted")


def arm():
    for owner, name in ((socket.socket, "connect"), (socket.socket, "connect_ex"),
                        (socket.socket, "sendto"), (socket, "create_connection"),
                        (socket, "getaddrinfo")):
        setattr(owner, name, _tripwire)


arm()

from datetime import UTC, datetime  # noqa: E402


def clock():
    return datetime(2026, 4, 2, 4, 30, tzinfo=UTC)


class Tripwire(unittest.TestCase):
    def test_tripwire_fires(self):
        sock = socket.socket()
        self.addCleanup(sock.close)
        for call in (lambda: socket.getaddrinfo("example.invalid", 443),
                     lambda: socket.create_connection(("192.0.2.1", 443)),
                     lambda: sock.connect(("192.0.2.1", 443)),
                     lambda: sock.connect_ex(("192.0.2.1", 443)),
                     lambda: sock.sendto(b"x", ("192.0.2.1", 443))):
            with self.assertRaises(AssertionError):
                call()


def spec():
    return dict(
        dates=["2026-04-01", "2026-04-02"], categories=["works", "goods"],
        events=["published", "corrigendum"], low_volume_max=2,
        offices=[
            dict(office="PWD-DIV-PATNA-01", buyer="BR-PWD", observed=40),
            dict(office="PWD-DIV-GAYA-02", buyer="BR-PWD", observed=1),
            dict(office="RWD-DIV-ARARIA-07", buyer="BR-RWD", observed=0),
            dict(office="WRD-DIV-KOTA-03", buyer="RJ-WRD", observed=9, categories=["works"]),
        ])
