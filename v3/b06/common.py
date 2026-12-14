"""B06 shared helpers: canonical digests, rejections, GeM number checks and an append-only receipt ledger."""
import hashlib
import json
from pathlib import Path

from gem.reader import NUMBER, kind as _gem_kind  # reuse the repository's GeM number grammar (B, R and RA)

SYNTHETIC = True
__all__ = ["NUMBER", "SYNTHETIC", "Ledger", "Rejected", "canon", "digest", "gem_kind", "sha"]


def canon(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def digest(obj):
    return hashlib.sha256(canon(obj)).hexdigest()


def sha(data):
    return hashlib.sha256(data if isinstance(data, bytes) else data.encode("utf-8")).hexdigest()


class Rejected(ValueError):
    """A control refused its input; `reason` is a stable code and `detail` names the affected IDs."""

    def __init__(self, reason, **detail):
        super().__init__(reason)
        self.reason = reason
        self.detail = detail


def gem_kind(number):
    """B06 Return 'bid' or 'reverse_auction' for a full GeM number, or reject a partial one."""
    try:
        return _gem_kind(number)
    except ValueError:
        raise Rejected("not-a-full-gem-number", number=number) from None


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
