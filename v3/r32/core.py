"""R32 shared helpers: stable rejections, canonical digests and a test clock."""
from datetime import datetime
from hashlib import sha256

from indexing.model import digest  # reuse the index's canonical JSON digest

__all__ = ["Rejected", "digest", "sha", "when", "TickClock"]


class Rejected(ValueError):
    """R32 A control refused its input; `reason` is a stable machine-readable code."""

    def __init__(self, reason, **detail):
        super().__init__(reason)
        self.reason = reason
        self.detail = detail


def sha(data):
    """R32 Hex SHA-256 of bytes."""
    return sha256(data).hexdigest()


def when(text):
    """R32 Parse a UTC timestamp written as YYYY-MM-DDTHH:MM:SSZ."""
    if not (isinstance(text, str) and len(text) == 20 and text.endswith("Z")):
        raise Rejected("bad_timestamp", value=text)
    return datetime.fromisoformat(text)


class TickClock:
    """R32 Injected monotonic clock that only moves when told to."""

    def __init__(self, start=100.0):
        self.now = float(start)

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now = round(self.now + seconds, 6)
