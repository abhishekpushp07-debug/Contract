"""R33 Shared helpers: canonical digests, stable rejection reasons and an idempotent review ledger."""
from hashlib import sha256
import json
from pathlib import Path

from identity.model import encode  # reuse the canonical sorted-key JSON encoder

SYNTHETIC = True


class Rejected(ValueError):
    """R33 A control refused its input; `reason` is a stable machine-readable code."""

    def __init__(self, reason, **detail):
        super().__init__(reason)
        self.reason = reason
        self.detail = detail


def digest(value):
    return sha256(encode(value).encode()).hexdigest()


def sha(data):
    return sha256(data).hexdigest()


def fold(text):
    """R33 Comparison form for labels only (never for amounts)."""
    return " ".join(str(text).casefold().split())


def overlap(a, b):
    """R33 Intersection area of two [left, bottom, right, top] boxes."""
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    return w * h if w > 0 and h > 0 else 0


def area(box):
    return max(0, box[2] - box[0]) * max(0, box[3] - box[1])


class Ledger:
    """R33 Private append-only JSON-lines record; an identical record is never written twice."""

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
