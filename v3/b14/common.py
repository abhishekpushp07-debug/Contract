"""B14 shared helpers: canonical digests, stable rejections, Hindi-aware folding, IST clocks and a receipt ledger."""
import hashlib
import json
import unicodedata
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from identity.model import comparison  # reuse the printed-reference slash-spacing rule
from values.fields import _DIGITS  # reuse the repository's Devanagari digit table

SYNTHETIC = True
IST = ZoneInfo("Asia/Kolkata")
__all__ = ["IST", "SYNTHETIC", "Ledger", "Rejected", "after_days", "at", "canon", "digest", "fold", "host", "path",
           "ref", "sha"]


def canon(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def digest(obj):
    return hashlib.sha256(canon(obj)).hexdigest()


def sha(data):
    return hashlib.sha256(data if isinstance(data, bytes) else data.encode("utf-8")).hexdigest()


def host(url):
    return (urlsplit(url or "").hostname or "").lower()


def path(url):
    return urlsplit(url or "").path


def fold(text):
    """B14 Compare labels after NFC, Devanagari digits, case and whitespace folding; raw text is kept elsewhere."""
    return " ".join(unicodedata.normalize("NFC", text or "").translate(_DIGITS).casefold().split())


def ref(text):
    """B14 Compare printed references with the repository's slash-spacing rule after digit folding."""
    return comparison(unicodedata.normalize("NFC", text or "").translate(_DIGITS))


def at(text):
    """B14 Read a minute-precision local clock such as 2026-12-07T15:00 as an aware IST instant."""
    return datetime.strptime(text, "%Y-%m-%dT%H:%M").replace(tzinfo=IST)


def after_days(day, days):
    return (date.fromisoformat(day) + timedelta(days=days)).isoformat()


class Rejected(ValueError):
    """A control refused its input; `reason` is a stable code and `detail` names the affected IDs."""

    def __init__(self, reason, **detail):
        super().__init__(reason)
        self.reason = reason
        self.detail = detail


class Ledger:
    """Append-only JSON-lines receipts keyed by ID; an identical replay writes nothing."""

    def __init__(self, path_):
        self.path = Path(path_)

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
