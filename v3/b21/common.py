"""B21 shared helpers: digests, rejections, Indic digit folding, reference keys, scripts, body names and receipts."""
import hashlib
import json
import re
import unicodedata
from datetime import datetime
from pathlib import Path

from identity.model import comparison, key as scoped_key  # reuse the reference spacing rule and scoped-key hash

SYNTHETIC = True
__all__ = ["SYNTHETIC", "Ledger", "Rejected", "at", "canon", "comparison", "digest", "fold_digits", "named",
           "ref_key", "review_record", "scoped_key", "script_of"]


def canon(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def digest(obj):
    return hashlib.sha256(canon(obj)).hexdigest()


def fold_digits(text):
    """B21 Replace every Unicode decimal digit (Gurmukhi, Devanagari, ...) by its ASCII digit; keep all else."""
    return "".join(str(unicodedata.decimal(ch)) if unicodedata.decimal(ch, None) is not None else ch
                   for ch in text)


def ref_key(text):
    """B21 Comparable reference: folded digits plus the identity spacing rule (case, years and suffixes kept)."""
    return comparison(fold_digits(text))


def at(stamp):
    """B21 Parse an ISO timestamp that must carry its own offset."""
    value = datetime.fromisoformat(stamp)
    if value.tzinfo is None:
        raise Rejected("naive-timestamp", stamp=stamp)
    return value


def script_of(text):
    """B21 The single letter script of a name (GURMUKHI, DEVANAGARI or LATIN); mixed scripts are refused."""
    found = {unicodedata.name(ch).split()[0] for ch in text if ch.isalpha()}
    if len(found) != 1:
        raise Rejected("mixed-or-empty-script", name=text, scripts=sorted(found))
    return found.pop()


def _fold(text):
    return " ".join(re.sub(r"[^\w]+", " ", text.casefold()).split())


def named(text, registry):
    """B21 Registry IDs whose name or alias appears as whole words in the text."""
    hay = " %s " % _fold(text or "")
    hits = set()
    for body_id, row in registry.items():
        for name in [row["name"]] + list(row.get("aliases", ())):
            if " %s " % _fold(name) in hay:
                hits.add(body_id)
    return sorted(hits)


def review_record(check, first, again):
    """B21 Private diff of an unchanged replay: top-level keys whose canonical bytes differ, plus both digests."""
    keys = sorted(set(first) | set(again))
    return {"check": check, "first": digest(first), "again": digest(again),
            "diff": [k for k in keys if digest(first.get(k)) != digest(again.get(k))]}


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
