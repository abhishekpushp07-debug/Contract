"""B24 shared helpers: digests, rejections, Indic digit folding, dates, FY quarters and a receipt ledger."""
import hashlib
import json
import re
import unicodedata
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import urlsplit

from identity.model import comparison, key as scoped_key  # reuse the printed-reference spacing rule and scoped key

SYNTHETIC = True
ONE_DAY = timedelta(days=1)
__all__ = ["ONE_DAY", "SYNTHETIC", "Ledger", "Rejected", "canon", "comparison", "day", "diff", "digest",
           "digit_scripts", "fold_digits", "fy_quarter", "host", "printed_date", "ref_key", "scoped_key"]


def canon(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str).encode("utf-8")


def digest(obj):
    return hashlib.sha256(canon(obj)).hexdigest()


def host(url):
    return (urlsplit(url).hostname or "").lower()


def day(text):
    """B24 Parse an ISO calendar date (YYYY-MM-DD); anything else is refused."""
    return date.fromisoformat(text)


def fold_digits(text):
    """B24 Map every Unicode decimal digit (Odia, Bengali, ...) to ASCII; every other character is kept."""
    return "".join(str(unicodedata.decimal(ch)) if unicodedata.decimal(ch, None) is not None else ch
                   for ch in text)


def digit_scripts(text):
    """B24 Name the scripts of the digits in `text` (for example ODIA, BENGALI, ASCII)."""
    out = set()
    for ch in text:
        if unicodedata.decimal(ch, None) is not None:
            name = "ASCII" if ch.isascii() else unicodedata.name(ch).split(" DIGIT")[0]
            out.add({"ORIYA": "ODIA"}.get(name, name))
    return sorted(out)


def ref_key(text):
    """B24 Comparable reference: folded digits plus the identity spacing rule (case and suffixes kept)."""
    return comparison(fold_digits(text))


def printed_date(text):
    """B24 Read a printed DD.MM.YYYY or DD/MM/YYYY date in any digit script; returns an ISO date string."""
    match = re.fullmatch(r"(\d{1,2})[./-](\d{1,2})[./-](\d{4})", fold_digits(text).strip())
    if not match:
        raise Rejected("printed-date-unreadable", text=text)
    d, m, y = (int(part) for part in match.groups())
    return date(y, m, d).isoformat()


def fy_quarter(when):
    """B24 Indian financial-year quarter label, e.g. 2026-12-09 -> FY2026-27-Q3."""
    start = when.year if when.month >= 4 else when.year - 1
    return "FY%d-%02d-Q%d" % (start, (start + 1) % 100, (when.month - 4) % 12 // 3 + 1)


def diff(before, after):
    """B24 Private diff of two control outputs: the top-level keys whose values changed."""
    keys = sorted(set(before) | set(after))
    return {k: {"before": before.get(k), "after": after.get(k)} for k in keys if before.get(k) != after.get(k)}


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
