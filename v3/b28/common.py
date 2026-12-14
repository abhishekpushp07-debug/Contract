"""B28 shared helpers: canonical digests, rejections, folding, dates, reference keys and a receipt ledger."""
import hashlib
import json
from datetime import date, datetime
from pathlib import Path

from identity.model import comparison  # reuse the printed-reference spacing rule

SYNTHETIC = True
__all__ = ["SYNTHETIC", "Ledger", "Rejected", "canon", "day", "diff", "digest", "fold", "moment", "ref_key"]


def canon(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str).encode("utf-8")


def digest(obj):
    return hashlib.sha256(canon(obj)).hexdigest()


def day(text):
    """B28 Parse an ISO calendar date (YYYY-MM-DD); anything else is refused."""
    return date.fromisoformat(text)


def moment(text):
    """B28 Parse an ISO local timestamp (YYYY-MM-DDTHH:MM); zone is the issuer's local time throughout."""
    return datetime.fromisoformat(text)


def fold(text):
    """B28 Case- and space-folded comparison text; the source string itself is never replaced."""
    return " ".join(text.casefold().split())


def ref_key(text):
    """B28 Comparable reference using the identity spacing rule (case, years and suffixes kept)."""
    return comparison(text)


def diff(before, after):
    """B28 Private diff of two control outputs: the top-level keys whose values changed."""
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
