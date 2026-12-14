"""B30 shared helpers: canonical digests, rejections, private diffs, clocks and a receipt ledger."""
import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from identity.model import comparison  # reuse the printed-reference spacing rule

SYNTHETIC = True
IST = timezone(timedelta(hours=5, minutes=30), "IST")
ZONES = {"IST": IST, "UTC": timezone.utc}
__all__ = ["IST", "SYNTHETIC", "ZONES", "Ledger", "Rejected", "canon", "diff", "digest", "instant", "minutes",
           "ref_key", "utc_text"]


def canon(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str).encode("utf-8")


def digest(obj):
    return hashlib.sha256(canon(obj)).hexdigest()


def instant(text):
    """B30 Parse an ISO timestamp that carries an explicit offset; naive clocks are refused."""
    value = datetime.fromisoformat(text)
    if value.tzinfo is None:
        raise Rejected("clock-without-offset", value=text)
    return value


def utc_text(value):
    return value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def minutes(later, earlier):
    """B30 Whole-minute difference between two offset-aware instants (exact seconds kept as a fraction)."""
    seconds = (later - earlier).total_seconds()
    return int(seconds // 60) if seconds % 60 == 0 else round(seconds / 60, 4)


def ref_key(text):
    """B30 Comparable reference using the identity spacing rule (case, years and suffixes kept)."""
    return comparison(text)


def diff(before, after):
    """B30 Private diff of two control outputs: the top-level keys whose values changed."""
    keys = sorted(set(before) | set(after))
    return {k: {"before": before.get(k), "after": after.get(k)} for k in keys if before.get(k) != after.get(k)}


def review_record(check_id, before, after):
    """B30 Private review record for a group check: diff keys and digests, reviewer still to be assigned."""
    changed = diff(before, after)
    return {"check": check_id, "changed": sorted(changed), "before": digest(before), "after": digest(after),
            "reviewer": None, "decision": "pending-v3-review"}


class Rejected(ValueError):
    """A control refused its input; `reason` is a stable code and `detail` names the affected IDs."""

    def __init__(self, reason, **detail):
        super().__init__(reason)
        self.reason = reason
        self.detail = detail


class Ledger:
    """Append-only JSON-lines receipts keyed by ID; an identical replay writes nothing."""

    def __init__(self, path):
        self.path = Path(path)

    def rows(self):
        if not self.path.exists():
            return []
        return [json.loads(line) for line in self.path.read_text(encoding="utf-8").splitlines()]

    def put(self, key, record):
        body = digest(record)
        for row in self.rows():
            if row["key"] == key:
                return "duplicate" if row["digest"] == body else "conflict"
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(canon({"key": key, "digest": body, "record": record}).decode("utf-8") + "\n")
        return "written"

    def bytes(self):
        return self.path.read_bytes() if self.path.exists() else b""
