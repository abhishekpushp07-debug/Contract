"""R35 Shared helpers: digests, IST days, stable rejection reasons, the offline-only dispatcher and a review ledger."""
from contextlib import contextmanager
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from zoneinfo import ZoneInfo

from identity.model import encode  # reuse the canonical sorted-key JSON encoder

SYNTHETIC = True
IST = ZoneInfo("Asia/Kolkata")
PAID_AI = False  # paid AI stays off; nothing in this package can reach a model


class Rejected(ValueError):
    """R35 A control refused its input; `reason` is a stable machine-readable code."""

    def __init__(self, reason, **detail):
        super().__init__(reason)
        self.reason = reason
        self.detail = detail


def digest(value):
    return sha256(encode(value).encode()).hexdigest()


def sha(data):
    return sha256(data).hexdigest()


def utc(stamp):
    """R35 Parse a UTC stamp written as YYYY-MM-DDTHH:MM:SSZ; anything else is refused."""
    try:
        moment = datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ")
    except (TypeError, ValueError):
        raise Rejected("bad_utc_stamp", stamp=stamp) from None
    return moment.replace(tzinfo=timezone.utc)


def ist_day(stamp):
    """R35 Calendar date in Asia/Kolkata for a UTC stamp."""
    return utc(stamp).astimezone(IST).date().isoformat()


@contextmanager
def connect(path, **options):
    """R35 One SQLite transaction that is committed (or rolled back) and then closed."""
    con = sqlite3.connect(path, **options)
    try:
        with con:
            yield con
    finally:
        con.close()


class OfflineStub:
    """R35 Test double that plays back fixed outcomes; it never opens a socket or names a model."""

    offline_stub = True

    def __init__(self, *outcomes):
        self.outcomes = list(outcomes)
        self.calls = []

    def __call__(self, request):
        self.calls.append(digest(request))
        return self.outcomes.pop(0) if self.outcomes else "ok"


def dispatch(dispatcher, request):
    """R35 Only an offline stub may be invoked; any other callable is refused because paid AI is off."""
    if PAID_AI or getattr(dispatcher, "offline_stub", False) is not True:
        raise Rejected("paid_ai_off")
    return dispatcher(request)


class Ledger:
    """R35 Private append-only JSON-lines diff and review record; an identical record is never written twice."""

    def __init__(self, path):
        self.path = Path(path)

    def rows(self):
        if not self.path.exists():
            return []
        return [json.loads(line) for line in self.path.read_text(encoding="utf-8").splitlines()]

    def record(self, kind, key, payload):
        entry = {"kind": kind, "key": key, "digest": digest(payload)}
        for row in self.rows():
            if (row["kind"], row["key"]) == (kind, key):
                if row["digest"] != entry["digest"]:
                    raise Rejected("conflicting_record", key=key)
                return False
        with self.path.open("a", encoding="utf-8") as out:
            out.write(encode(dict(entry, payload=payload)) + "\n")
        return True


def diff(before, after):
    """R35 Keys whose values differ between two flat mappings (the private diff kept by group checks)."""
    keys = sorted(set(before) | set(after))
    return {k: {"before": before.get(k), "after": after.get(k)} for k in keys if before.get(k) != after.get(k)}
