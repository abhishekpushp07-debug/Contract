"""B26 shared helpers: canonical digests, rejections, digit folding, dates, reference keys and a receipt ledger."""
import hashlib
import json
import re
import unicodedata
from datetime import date
from decimal import Decimal
from pathlib import Path

from identity.model import comparison, key as scoped_key  # reuse the printed-reference spacing rule and scoped key

SYNTHETIC = True
__all__ = ["SYNTHETIC", "Ledger", "Rejected", "canon", "crore", "day", "diff", "digest", "fold", "fold_digits",
           "ref_key", "scoped_key", "scripts"]


def canon(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str).encode("utf-8")


def digest(obj):
    return hashlib.sha256(canon(obj)).hexdigest()


def day(text):
    """B26 Parse an ISO calendar date (YYYY-MM-DD); anything else is refused."""
    return date.fromisoformat(text)


def fold_digits(text):
    """B26 Map every Unicode decimal digit (Tamil, Malayalam, ...) to ASCII; other characters are kept."""
    return "".join(str(unicodedata.decimal(ch)) if unicodedata.decimal(ch, None) is not None else ch
                   for ch in text)


def fold(text):
    """B26 Case- and space-folded comparison text; the source string itself is never replaced."""
    return " ".join(fold_digits(text).casefold().split())


def scripts(text):
    """B26 Name the letter scripts in `text` (LATIN, TAMIL, MALAYALAM, ...)."""
    return sorted({unicodedata.name(ch).split(" ")[0] for ch in text if ch.isalpha()})


def ref_key(text):
    """B26 Comparable reference: folded digits plus the identity spacing rule (case and suffixes kept)."""
    return comparison(fold_digits(text))


def crore(text, marker):
    """B26 Read `<marker> 1.50 <crore word>` style amounts into whole rupees; None when absent."""
    match = re.search(marker + r"\s*([0-9]+(?:\.[0-9]+)?)\s*(?:crore|கோடி|കോടി)", fold_digits(text))
    return None if match is None else int(Decimal(match.group(1)) * 10_000_000)


def diff(before, after):
    """B26 Private diff of two control outputs: the top-level keys whose values changed."""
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
