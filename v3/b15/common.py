"""B15 shared helpers: canonical digests, stable rejections, text folding, IST clocks and an append-only ledger."""
import hashlib
import json
import re
import unicodedata
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from identity.model import comparison  # reuse the printed-reference spacing rule
from values.fields import _DIGITS  # reuse the repository's Devanagari digit table

SYNTHETIC = True
IST = ZoneInfo("Asia/Kolkata")
__all__ = ["IST", "SYNTHETIC", "Ledger", "Rejected", "at", "canon", "day", "digest", "fold", "host", "norm_host",
           "ref", "sha"]


def canon(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def digest(obj):
    return hashlib.sha256(canon(obj)).hexdigest()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def host(url):
    return (urlsplit(url or "").hostname or "").lower()


def norm_host(url):
    """B15 Normalise a link's host: lower case, no trailing dot and no leading www label."""
    name = host(url).rstrip(".")
    return name[4:] if name.startswith("www.") else name


def fold(text):
    """B15 Compare labels after NFC, Devanagari digits, case and whitespace folding; raw text is kept elsewhere."""
    return " ".join(unicodedata.normalize("NFC", text or "").translate(_DIGITS).casefold().split())


def ref(text):
    """B15 Compare printed references with the repository's slash-spacing rule; case and zeros are kept."""
    return comparison(unicodedata.normalize("NFC", text or "").translate(_DIGITS))


def day(text):
    return date.fromisoformat(text)


_CLOCK = re.compile(r"(\d{2})[.\-/](\d{2})[.\-/](\d{4})\D{0,6}?(\d{1,2}):(\d{2})\s*(AM|PM|hrs)?", re.I)
_CLOCK_FIRST = re.compile(r"(\d{1,2}):(\d{2})\s*(AM|PM|hrs)?\s+on\s+(\d{2})[.\-/](\d{2})[.\-/](\d{4})", re.I)


def at(text):
    """B15 Read a printed local clock (30.10.2026 at 15:00 hrs, 03:00 PM on 04-12-2026 or ISO) as an aware IST instant."""
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}", text or ""):
        return datetime.strptime(text, "%Y-%m-%dT%H:%M").replace(tzinfo=IST)
    found, first = _CLOCK.search(text or ""), _CLOCK_FIRST.search(text or "")
    if first:
        hh, mm, mark, d, m, y = first.groups()
    elif found:
        d, m, y, hh, mm, mark = found.groups()
    else:
        raise Rejected("unreadable-clock", text=text)
    hour = int(hh)
    if mark and mark.upper() in ("AM", "PM"):
        hour = hour % 12 + (12 if mark.upper() == "PM" else 0)
    return datetime(int(y), int(m), int(d), hour, int(mm), tzinfo=IST)


class Rejected(ValueError):
    """B15 A control refused its input; `reason` is a stable code and `detail` names the affected IDs."""

    def __init__(self, reason, **detail):
        super().__init__(reason)
        self.reason = reason
        self.detail = detail


class Ledger:
    """B15 Append-only JSON-lines receipts keyed by ID; an identical replay writes nothing."""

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
