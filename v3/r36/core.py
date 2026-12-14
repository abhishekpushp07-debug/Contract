"""R36 shared helpers: digests, scoped keys, publisher dates and idempotent local records."""
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import re

from identity.model import encode, key as scoped_key  # canonical JSON and boundary-safe keys
from provenance import parse_time  # reviewed issuer clock grammar with zone evidence

SYNTHETIC = True
FULL = ("January February March April May June July August September October November December").split()
SHORT = {name[:3].casefold(): name for name in FULL} | {"sept": "September"}


class Rejected(ValueError):
    """R36 A control refused its input; `reason` is a stable machine-readable code."""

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


def _clock(text):
    """R36 Rewrite '3:00 PM', '17:00 hrs' or '15:00' as HH:MM; None when absent."""
    if not text:
        return None
    m = re.fullmatch(r"(\d{1,2})(?:[:.](\d{2}))?\s*(am|pm|a\.m\.|p\.m\.)", text, re.I)
    if m:
        hour = int(m[1]) % 12 + (12 if m[3][0].lower() == "p" else 0)
        return f"{hour:02}:{int(m[2] or 0):02}"
    m = re.fullmatch(r"(\d{1,2})[:.](\d{2})(?:\s*(?:hrs|hours|hrs\.))?", text, re.I)
    if m:
        return f"{int(m[1]):02}:{m[2]}"
    raise Rejected("unparsed_time", raw=text)


def normal_date(raw, rules):
    """R36.07 Resolve a publisher date in its calendar and zone; equal instants compare equal."""
    text = " ".join(str(raw).replace(",", " ").split())
    m = re.fullmatch(r"(\d{1,2})[-./](\d{1,2})[-./](\d{4})(?:\s+(.*))?", text)
    if m:
        if not rules.get("day_first"):
            raise Rejected("date_order_unknown", raw=raw)
        day, month, year, rest = int(m[1]), int(m[2]), m[3], m[4]
        if not 1 <= month <= 12:
            raise Rejected("unparsed_date", raw=raw)
        name = FULL[month - 1]
    else:
        m = re.fullmatch(r"(\d{1,2})(?:st|nd|rd|th)?\s+([A-Za-z]+)\.?\s+(\d{4})(?:\s+(.*))?", text)
        if not m:
            raise Rejected("unparsed_date", raw=raw)
        day, word, year, rest = int(m[1]), m[2].casefold(), m[3], m[4]
        name = next((n for n in FULL if n.casefold() == word), SHORT.get(word))
        if name is None:
            raise Rejected("unparsed_date", raw=raw)
    clock = _clock(rest)
    reading = parse_time(f"{day} {name} {year}" + (f" {clock}" if clock else ""), default_zone=rules["zone"])
    if reading["reason"] not in (None, "missing_time"):
        raise Rejected("unparsed_date", raw=raw, why=reading["reason"])
    return {"value": reading["utc"] or reading["date"], "precision": reading["precision"], "raw": raw}


def day_of(value):
    return date.fromisoformat(value[:10])


class Queue:
    """R36 Local review/alert record: one entry per identity, never delivered anywhere."""

    def __init__(self):
        self.items = []

    def add(self, kind, identity, **body):
        ident = key(kind, identity)
        if any(item["id"] == ident for item in self.items):
            return None
        entry = {"id": ident, "kind": kind, **body}
        self.items.append(entry)
        return entry


class PrivateRecord:
    """R36 Write-once private JSON records (diff and review) under a caller-owned temp directory."""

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
