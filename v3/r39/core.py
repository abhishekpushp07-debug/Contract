"""R39 shared helpers: canonical digests, UTC clocks, typed refusals and write-once private records."""
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import unicodedata

from identity.model import encode  # reuse the canonical sorted JSON encoding

SYNTHETIC = True


class Rejected(ValueError):
    """R39 A control refused its input; `reason` is a stable machine-readable code."""

    def __init__(self, reason, **detail):
        super().__init__(reason)
        self.reason = reason
        self.detail = detail


def digest(value):
    return sha256(encode(value).encode()).hexdigest()


def norm(text):
    """R39 Comparison key only: NFC, case-folded, single spaces (never replaces the stored text)."""
    return unicodedata.normalize("NFC", " ".join(str(text).split()).casefold())


def utc(text):
    """R39 Parse a UTC instant written as YYYY-MM-DDTHH:MM:SSZ."""
    return datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def stamp(moment):
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def seconds(start, end):
    return int((utc(end) - utc(start)).total_seconds())


class Clock:
    """R39 Injected test clock: returns the given UTC stamps in order, never the wall clock."""

    def __init__(self, *stamps):
        self.stamps = list(stamps)
        self.used = 0

    def __call__(self):
        value = self.stamps[min(self.used, len(self.stamps) - 1)]
        self.used += 1
        return value


class PrivateRecord:
    """R39 Write-once private JSON records (diff and review) under a caller-owned temp directory."""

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
