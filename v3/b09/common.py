"""B09 shared helpers: canonical digests, stable rejections, a receipt ledger, dated rights lookups and diffs."""
import hashlib
import json
from datetime import date, timedelta
from pathlib import Path

from identity.model import comparison, key as scoped_key  # reuse the printed-reference spacing rule and scoped key
from rights import evaluate  # reuse the dated, per-action permission engine

SYNTHETIC = True
__all__ = ["SYNTHETIC", "Ledger", "Rejected", "add_days", "canon", "comparison", "decide", "diff", "digest",
           "review_record", "scoped_key"]


def canon(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def digest(obj):
    return hashlib.sha256(canon(obj)).hexdigest()


def add_days(day, days):
    return (date.fromisoformat(day) + timedelta(days=days)).isoformat()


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


def decide(terms, items, action, at):
    """Ask the rights engine one dated question per item; returns {id: {status, reason, snapshot}}."""
    resources = [{"id": i["id"], "url": i["url"], "owner": i["owner"], "class": i.get("class", "notice")}
                 for i in items]
    asks = [{"id": i["id"], "resource": i["id"], "action": action, "at": at} for i in items]
    out = evaluate(dict(terms, resources=resources, requests=asks))
    return {d["id"]: {"status": d["status"], "reason": d["reason"], "snapshot": d["snapshot"]}
            for d in out["decisions"]}


def diff(before, after, path=""):
    """List the dotted paths whose values differ between two JSON-like trees."""
    if isinstance(before, dict) and isinstance(after, dict):
        out = []
        for k in sorted(set(before) | set(after), key=str):
            sub = "%s.%s" % (path, k) if path else str(k)
            if k not in before or k not in after:
                out.append(sub)
            else:
                out += diff(before[k], after[k], sub)
        return out
    return [] if before == after else [path or "."]


def review_record(check, original, changed, replay):
    """A private group-check review record: digests of the three runs and the changed paths."""
    return {"check": check, "original": digest(original), "changed": digest(changed), "replay": digest(replay),
            "replay_equal": digest(original) == digest(replay), "diff": diff(original, changed)}
