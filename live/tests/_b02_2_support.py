"""Shared fixtures for the B02-2 tests. The offline tripwire is armed at import time,
before live.observation is imported, and stays armed for the whole test process.

It blocks every way out (connect, connect_ex, sendto, create_connection, DNS) but never the
socket constructor: asyncio builds a local socket pair for its event loop, and other live
suites run their event loops in the same test process."""
from unittest.mock import patch

_PATCHES = [patch(name, side_effect=AssertionError("network"))
            for name in ("socket.socket.connect", "socket.socket.connect_ex", "socket.socket.sendto",
                         "socket.create_connection", "socket.getaddrinfo")]
for _p in _PATCHES:
    _p.start()

from base64 import b64encode  # noqa: E402

from live import observation as ob  # noqa: E402,F401


def cap(body=b"<html>complete</html>", verified=True, **extra):
    """A clean, length-verified 200 capture unless told otherwise."""
    c = dict(source_key="src-a", url="https://a.example/t/1", mime="text/html",
             body_b64=b64encode(body).decode(), observed_at="2026-12-10T06:00:00Z",
             fetched_at="2026-12-10T06:00:01Z", processed_at="2026-12-10T06:01:00Z",
             truncated=False)
    if verified:
        c["content_length"] = len(body)
    c.update(extra)
    return c


def at(day, hms="06:00:00"):
    """Clock fields for an observation at the given UTC day and time."""
    h, m, s = hms.split(":")
    return dict(observed_at=f"{day}T{hms}Z", fetched_at=f"{day}T{h}:{m}:{int(s)+1:02}Z",
                processed_at=f"{day}T{h}:{int(m)+1:02}:{s}Z")
