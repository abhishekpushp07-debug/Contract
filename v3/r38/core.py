"""R38 shared helpers: canonical digests, stable rejection codes, UTC clocks and write-once private records."""
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path

from identity.model import encode, key as scoped_key  # canonical JSON and boundary-safe keys

SYNTHETIC = True


class Rejected(ValueError):
    """R38 A control refused its input; `reason` is a stable machine-readable code."""

    def __init__(self, reason, **detail):
        super().__init__(reason)
        self.reason = reason
        self.detail = detail


def digest(value):
    return sha256(encode(value).encode()).hexdigest()


def sha(data):
    return sha256(data).hexdigest()


def key(prefix, *parts):
    return scoped_key(prefix, *parts)


def utc(text):
    """R38 Parse a UTC instant written as YYYY-MM-DDTHH:MM:SSZ."""
    if not isinstance(text, str):
        raise Rejected("bad_instant", value=text)
    try:
        return datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError as exc:
        raise Rejected("bad_instant", value=text) from exc


def copy(value):
    return json.loads(encode(value))


class PrivateRecord:
    """R38 Write-once private JSON records (diff and review) under a caller-owned temp directory."""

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
