"""B27 shared helpers: canonical digests, rejections, reference keys, party lookup and a receipt ledger."""
import hashlib
import json
import unicodedata
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit

from identity.model import comparison, key as scoped_key  # reuse the printed-reference spacing rule and scoped key

SYNTHETIC = True
IST = timedelta(hours=5, minutes=30)
__all__ = ["IST", "SYNTHETIC", "Ledger", "Rejected", "at", "canon", "comparison", "day", "digest", "fold_digits",
           "host", "month", "party", "ref_key", "scoped_key"]


def canon(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def digest(obj):
    return hashlib.sha256(canon(obj)).hexdigest()


def fold_digits(text):
    """B27 Replace Unicode decimal digits (Assamese/Bengali, Devanagari) by ASCII digits; keep everything else."""
    return "".join(str(unicodedata.decimal(ch)) if unicodedata.decimal(ch, None) is not None else ch
                   for ch in text)


def ref_key(text):
    """B27 Comparable reference: folded digits plus the identity spacing rule (case, zeros and years kept)."""
    return comparison(fold_digits(text))


class Rejected(ValueError):
    """A control refused its input; `reason` is a stable code and `detail` names the affected IDs."""

    def __init__(self, reason, **detail):
        super().__init__(reason)
        self.reason = reason
        self.detail = detail


def at(stamp):
    """B27 Parse an ISO timestamp that must carry its own offset."""
    value = datetime.fromisoformat(stamp)
    if value.tzinfo is None:
        raise Rejected("naive-timestamp", stamp=stamp)
    return value


def day(text):
    return date.fromisoformat(text)


def month(text):
    """B27 Calendar month key (YYYY-MM) of an ISO date."""
    return day(text).isoformat()[:7]


def host(url):
    return urlsplit(url).hostname or ""


def party(text, register, field="party"):
    """B27 Resolve 'Designation, Body name' (or a bare name) to the register entry for the body."""
    if not text or not text.strip():
        raise Rejected("no-" + field, field=field)
    name = text.rsplit(",", 1)[-1].strip().casefold()
    for entry_name, entry in register.items():
        if entry_name.casefold() == name:
            return entry
    raise Rejected("unregistered-" + field, name=text.rsplit(",", 1)[-1].strip())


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
