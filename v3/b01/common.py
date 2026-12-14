"""B01 shared helpers: canonical digests, comparison keys, rejections and an append-only receipt ledger."""
import hashlib
import json
import unicodedata
from pathlib import Path

SYNTHETIC = True
OPEN_END = "9999-12-31"


def canon(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def digest(obj):
    return hashlib.sha256(canon(obj)).hexdigest()


def norm(label):
    """Comparison key only (NFC, case fold, collapsed spaces); never replaces the source string."""
    return unicodedata.normalize("NFC", " ".join(label.split()).casefold())


def within(day, start, end):
    """Half-open date interval test; a missing end is open."""
    return start <= day < (end or OPEN_END)


def overlaps(a_start, a_end, b_start, b_end):
    return a_start < (b_end or OPEN_END) and b_start < (a_end or OPEN_END)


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
