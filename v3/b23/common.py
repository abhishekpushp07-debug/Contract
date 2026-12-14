"""B23 shared helpers: digests, rejections, Indic digit folding, reference keys and a receipt ledger."""
import hashlib
import json
import unicodedata
from pathlib import Path

from identity.model import comparison, key as scoped_key  # reuse the reference spacing rule and scoped-key hash

SYNTHETIC = True
__all__ = ["SYNTHETIC", "Ledger", "Rejected", "canon", "comparison", "digest", "fold_digits", "ref_key",
           "scoped_key"]


def canon(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def digest(obj):
    return hashlib.sha256(canon(obj)).hexdigest()


def fold_digits(text):
    """B23 Replace every Unicode decimal digit (Devanagari, Gujarati, ...) by its ASCII digit; keep all else."""
    return "".join(str(unicodedata.decimal(ch)) if unicodedata.decimal(ch, None) is not None else ch
                   for ch in text)


def ref_key(text):
    """B23 Comparable reference: folded digits plus the identity spacing rule (case, years and suffixes kept)."""
    return comparison(fold_digits(text))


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
