"""R37 shared helpers: canonical digests, typed issuer clock readings and write-once private records."""
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from pathlib import Path

from identity.model import encode, key as scoped_key  # canonical JSON and boundary-safe keys
from provenance import parse_time  # reviewed issuer clock grammar with zone evidence

SYNTHETIC = True
ZONE = {"name": "Asia/Kolkata", "evidence": {"kind": "official", "observed_at": "2026-12-01T10:00:00Z",
                                             "source": "synthetic issuer clock note"}}
IST = timezone(timedelta(hours=5, minutes=30))


class Rejected(ValueError):
    """R37 A control refused its input; `reason` is a stable machine-readable code."""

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
    """R37 Parse a UTC instant written as YYYY-MM-DDTHH:MM:SSZ."""
    return datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def stamp(moment):
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def reading(raw):
    """R37.04 Read issuer clock text as an exact instant or a local date; never invent a time."""
    got = parse_time(raw, default_zone=ZONE)
    if got["reason"] not in (None, "missing_time") or got["date"] is None:
        raise Rejected("unparsed_time", raw=raw, why=got["reason"])
    if got["precision"] == "day":
        return {"type": "local_date", "date": got["date"], "utc": None, "precision": "day", "raw": raw}
    return {"type": "instant", "date": got["date"], "utc": got["utc"], "precision": got["precision"], "raw": raw}


class PrivateRecord:
    """R37 Write-once private JSON records (diff and review) under a caller-owned temp directory."""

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
