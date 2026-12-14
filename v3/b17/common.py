"""B17 shared helpers: canonical digests, stable rejections, Gujarati digit folding, IST clocks and receipts."""
import hashlib
import json
import re
import unicodedata
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from identity.model import comparison  # reuse the printed-reference slash-spacing rule
from values.fields import _DIGITS as _DEVANAGARI  # reuse the repository's Devanagari digit table

SYNTHETIC = True
IST = ZoneInfo("Asia/Kolkata")
GUJARATI_DIGITS = str.maketrans("૦૧૨૩૪૫૬૭૮૯", "0123456789")
__all__ = ["IST", "SYNTHETIC", "Ledger", "Rejected", "at", "canon", "digest", "dmy", "fold", "host", "latin_digits",
           "ref", "sha"]


def canon(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def digest(obj):
    return hashlib.sha256(canon(obj)).hexdigest()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def host(url):
    """B17 The full lower-case hostname of a link (never shortened to the registrable domain)."""
    return (urlsplit(url or "").hostname or "").lower().rstrip(".")


def latin_digits(text):
    """B17 Read Gujarati and Devanagari digits as ASCII digits; the original string is kept by callers."""
    return unicodedata.normalize("NFC", text or "").translate(GUJARATI_DIGITS).translate(_DEVANAGARI)


def fold(text):
    """B17 Compare labels after NFC, digit, case and whitespace folding."""
    return " ".join(latin_digits(text).casefold().split())


def ref(text):
    """B17 Compare printed references with the repository's slash-spacing rule; case and zeros are kept."""
    return comparison(latin_digits(text))


_DMY = re.compile(r"(?<!\d)(\d{1,2})[./-](\d{1,2})[./-](\d{4})(?!\d)")
_TIME = re.compile(r"(?<!\d)(\d{1,2}):(\d{2})(?!\d)")


def dmy(text):
    """B17 Every printed day-month-year date in a line, in reading order, as ISO dates."""
    return [date(int(y), int(m), int(d)).isoformat() for d, m, y in _DMY.findall(latin_digits(text))]


def clock_times(text):
    """B17 Every printed 24-hour clock time in a line, as HH:MM strings."""
    return ["%02d:%s" % (int(h), m) for h, m in _TIME.findall(latin_digits(text))]


def at(text):
    """B17 An ISO local timestamp (YYYY-MM-DDTHH:MM) as an aware IST instant."""
    return datetime.strptime(text, "%Y-%m-%dT%H:%M").replace(tzinfo=IST)


class Rejected(ValueError):
    """B17 A control refused its input; `reason` is a stable code and `detail` names the affected IDs."""

    def __init__(self, reason, **detail):
        super().__init__(reason)
        self.reason = reason
        self.detail = detail


class Ledger:
    """B17 Append-only JSON-lines receipts keyed by ID; an identical replay writes nothing."""

    def __init__(self, path):
        self.path = Path(path)

    def rows(self):
        if not self.path.exists():
            return []
        return [json.loads(line) for line in self.path.read_text(encoding="utf-8").splitlines()]

    def keys(self):
        return [row["key"] for row in self.rows()]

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
