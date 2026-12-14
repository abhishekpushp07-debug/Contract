"""B20 shared helpers: canonical digests, stable rejections, Devanagari digit folding and a receipt ledger."""
import hashlib
import json
import re
from pathlib import Path

from identity.model import comparison  # reuse the printed-reference slash-spacing rule
from values.fields import _DIGITS  # reuse the repository's Devanagari digit table

SYNTHETIC = True
__all__ = ["SYNTHETIC", "Ledger", "Rejected", "canon", "comparison", "diff_paths", "digest", "digits", "fold",
           "review_record", "sha"]


def canon(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def digest(obj):
    return hashlib.sha256(canon(obj)).hexdigest()


def sha(data):
    return hashlib.sha256(data if isinstance(data, bytes) else data.encode("utf-8")).hexdigest()


def digits(text):
    """B20 Read each Devanagari digit as its ASCII digit, one character at a time (zeros kept)."""
    return (text or "").translate(_DIGITS)


def fold(text):
    """B20 Compare names after digit, case, punctuation and whitespace folding."""
    return " ".join(re.sub(r"[,.;:()\-–/&]", " ", digits(text).casefold()).split())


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


def diff_paths(left, right, path=""):
    """B20 List the JSON paths where two outputs differ (empty for an identical replay)."""
    if isinstance(left, dict) and isinstance(right, dict):
        out = []
        for k in sorted(set(left) | set(right), key=str):
            out += diff_paths(left.get(k), right.get(k), f"{path}/{k}")
        return out
    if isinstance(left, list) and isinstance(right, list) and len(left) == len(right):
        out = []
        for i, (a, b) in enumerate(zip(left, right)):
            out += diff_paths(a, b, f"{path}/{i}")
        return out
    return [] if left == right else [path or "/"]


def review_record(check_id, original, replay):
    """B20 A private diff and review record for a group replay; the review itself stays pending."""
    return {"check": check_id, "digest_a": digest(original), "digest_a2": digest(replay),
            "diff": diff_paths(original, replay), "review": "pending-private-review"}
