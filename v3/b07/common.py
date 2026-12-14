"""B07 shared helpers: canonical digests, stable rejections, IST clock parsing and an append-only receipt ledger."""
import hashlib
import json
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from identity.model import comparison, key as scoped_key  # reuse the printed-reference spacing rule and scoped key

SYNTHETIC = True
IST = ZoneInfo("Asia/Kolkata")
__all__ = ["IST", "SYNTHETIC", "Ledger", "Rejected", "canon", "comparison", "digest", "host", "local", "scoped_key"]


def canon(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def digest(obj):
    return hashlib.sha256(canon(obj)).hexdigest()


def host(url):
    return (urlsplit(url).hostname or "").lower()


def local(day, hhmm):
    """B07 Read a printed dd.mm.yyyy date and HH:MM time as an aware Indian Standard Time instant."""
    return datetime.strptime("%s %s" % (day, hhmm), "%d.%m.%Y %H:%M").replace(tzinfo=IST)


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
