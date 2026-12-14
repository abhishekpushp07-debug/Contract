"""B10 shared helpers: canonical digests, stable rejections, receipts and a private diff record."""
import hashlib
import json
from pathlib import Path

from identity.model import comparison, key as scoped_key  # reuse the printed-reference spacing rule and scoped key

SYNTHETIC = True
__all__ = ["SYNTHETIC", "Ledger", "Rejected", "canon", "comparison", "diff", "digest", "review_record", "scoped_key"]


def canon(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def digest(obj):
    return hashlib.sha256(canon(obj)).hexdigest()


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


def diff(a, b, path=""):
    """Sorted JSON paths whose values differ between two runs."""
    if isinstance(a, dict) and isinstance(b, dict):
        out = []
        for k in sorted(set(a) | set(b)):
            p = "%s/%s" % (path, k)
            out.extend([p] if (k not in a or k not in b) else diff(a[k], b[k], p))
        return out
    if isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        out = []
        for i, (x, y) in enumerate(zip(a, b)):
            out.extend(diff(x, y, "%s/%d" % (path, i)))
        return out
    return [] if a == b else [path or "/"]


def review_record(check_id, original, changed, replay):
    """Private diff and review record for a group check: digests, changed paths and replay equality."""
    return {"check": check_id, "original": digest(original), "changed": digest(changed), "replay": digest(replay),
            "replay_equal": digest(original) == digest(replay), "diff": diff(original, changed),
            "review": "pending separate V3 reviewer"}
