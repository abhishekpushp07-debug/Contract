"""R40 shared helpers: canonical digests, UTC clocks, typed refusals, write-once private records and a no-send guard."""
from contextlib import contextmanager
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import smtplib
import socket
import urllib.request
from unittest import mock

from identity.model import encode  # reuse the canonical sorted JSON encoding

SYNTHETIC = True


class Rejected(ValueError):
    """R40 A control refused its input; `reason` is a stable machine-readable code."""

    def __init__(self, reason, **detail):
        super().__init__(reason)
        self.reason = reason
        self.detail = detail


class Stopped(RuntimeError):
    """R40 Injected stop of a test worker between two stages (never raised outside tests and drills)."""


def digest(value):
    return sha256(encode(value).encode()).hexdigest()


def sha(data):
    return sha256(data).hexdigest()


def utc(text):
    """R40 Parse a UTC instant written as YYYY-MM-DDTHH:MM:SSZ."""
    return datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def stamp(moment):
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def seconds(start, end):
    return int((utc(end) - utc(start)).total_seconds())


class PrivateRecord:
    """R40 Write-once private JSON records (diff and review) under a caller-owned temp directory."""

    def __init__(self, root):
        self.root = Path(root)

    def write(self, name, payload):
        path = self.root / f"{name}.json"
        data = (json.dumps(payload, sort_keys=True, ensure_ascii=False, indent=1) + "\n").encode()
        if path.exists():
            if path.read_bytes() != data:
                raise Rejected("record_conflict", name=name)
            return False
        with path.open("xb") as handle:
            handle.write(data)
        return True

    def names(self):
        return sorted(p.stem for p in self.root.glob("*.json"))


@contextmanager
def no_send():
    """R40 Patch socket, HTTP, SMTP and the existing notification recorder so any outbound attempt is counted and fails."""
    import dispatch  # existing offline notification recorder: the messaging adapter that must stay unused here
    calls = {}

    def trap(name):
        def fail(*args, **kwargs):
            calls[name] = calls.get(name, 0) + 1
            raise AssertionError(f"outbound attempt: {name}")
        return fail

    with mock.patch.object(socket.socket, "connect", trap("socket")), \
            mock.patch.object(urllib.request, "urlopen", trap("http")), \
            mock.patch.object(smtplib, "SMTP", trap("smtp")), \
            mock.patch.object(smtplib, "SMTP_SSL", trap("smtp_ssl")), \
            mock.patch.object(dispatch, "deliver", trap("dispatch")):
        yield calls
