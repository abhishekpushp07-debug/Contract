"""Offline tripwire and synthetic listing rows for the B03-2 accounting tests.

Arm the tripwire before importing live code. The rows are invented. Their
references only imitate common Indian formats.
"""
from hashlib import sha256
import json
import socket


def _tripped(*args, **kwargs):
    raise AssertionError("Network access attempted in an offline test")


def arm():
    """Make every outbound socket path raise. Safe to call repeatedly."""
    socket.socket.connect = _tripped
    socket.socket.connect_ex = _tripped
    socket.socket.sendto = _tripped
    socket.create_connection = _tripped
    socket.getaddrinfo = _tripped


def prove_tripwire(test):
    # Local-only targets: an unarmed call fails with OSError, never reaching a network.
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as probe:
        calls = (lambda: probe.connect("/nonexistent/b03-2"),
                 lambda: probe.connect_ex("/nonexistent/b03-2"),
                 lambda: probe.sendto(b"x", "/nonexistent/b03-2"),
                 lambda: socket.create_connection(("127.0.0.1", 9), timeout=0.01),
                 lambda: socket.getaddrinfo("127.0.0.1", 9))
        for call in calls:
            with test.assertRaisesRegex(AssertionError, "Network access"):
                call()


def row(tender_id, reference_number, title, **extra):
    """A parsed listing row with the SHA-256 of its canonical JSON as fingerprint."""
    item = dict(tender_id=tender_id, reference_number=reference_number, title=title, **extra)
    canonical = json.dumps(item, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return dict(item, fingerprint=sha256(canonical.encode()).hexdigest())


def capture(page, coverage, *items):
    return dict(page=page, coverage=coverage, rows=list(items))


def outcomes(account):
    """The disposition of each row in account order."""
    return [(r.page, r.tender_id, r.disposition, r.reason) for r in account.rows]
