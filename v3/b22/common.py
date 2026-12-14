"""B22 shared helpers: digests, rejections, name folding, organisation chains and a receipt ledger."""
import hashlib
import json
import re
from pathlib import Path

from buyers.organization import lineage, validate_hierarchy  # reuse the hierarchy cycle check and root path
from identity.model import comparison  # reuse the printed-reference spacing rule

SYNTHETIC = True
__all__ = ["SYNTHETIC", "Ledger", "Rejected", "canon", "chain", "comparison", "diff_paths", "digest", "find", "fold",
           "government", "in_window", "names_table", "review_record"]


def canon(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def digest(obj):
    return hashlib.sha256(canon(obj)).hexdigest()


def fold(text):
    """B22 Compare names after case, punctuation and whitespace folding."""
    return " ".join(re.sub(r"[,.;:()\-–/&']", " ", (text or "").casefold()).split())


class Rejected(ValueError):
    """A control refused its input; `reason` is a stable code and `detail` names the affected IDs."""

    def __init__(self, reason, **detail):
        super().__init__(reason)
        self.reason = reason
        self.detail = detail


def chain(registry, entity_id):
    """B22 Root-first organisation path for an entity; unknown IDs and cycles are refused."""
    if entity_id not in registry:
        raise Rejected("unknown-entity", entity=entity_id)
    try:
        validate_hierarchy(registry, {})
    except ValueError as exc:
        raise Rejected("bad-hierarchy", error=str(exc)) from None
    return lineage(registry, entity_id)


def government(registry, entity_id):
    """B22 The controlling government (root of the chain) and the buyer directly below it."""
    path = chain(registry, entity_id)
    root = registry[path[0]]
    if root.get("kind") != "government":
        raise Rejected("root-not-government", entity=entity_id, root=path[0])
    return {"government": path[0], "level": root["level"], "buyer": path[1] if len(path) > 1 else path[0],
            "path": path}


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
    """B22 List the JSON paths where two outputs differ (empty for an identical replay)."""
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
    """B22 A private diff and review record for a group replay; the independent review itself stays pending."""
    return {"check": check_id, "digest_a": digest(original), "digest_a2": digest(replay),
            "diff": diff_paths(original, replay), "review": "pending-private-review"}


def names_table(registry, kinds=None):
    """B22 Folded entity names (and listed aliases) mapped to registry IDs; a name shared by two IDs is refused."""
    table = {}
    for eid, row in registry.items():
        if kinds and row.get("kind") not in kinds:
            continue
        for name in [row["name"]] + list(row.get("aliases", ())):
            key = fold(name)
            if table.get(key, eid) != eid:
                raise Rejected("name-not-unique", name=name, ids=sorted([table[key], eid]))
            table[key] = eid
    return table


def find(text, registry, kinds=None):
    """B22 Registry IDs whose full name occurs in the text (longest names first, no overlaps)."""
    folded = f" {fold(text)} "
    hits = []
    for name, eid in sorted(names_table(registry, kinds).items(), key=lambda kv: (-len(kv[0]), kv[0])):
        if f" {name} " in folded:
            hits.append(eid)
            folded = folded.replace(f" {name} ", " | ")
    return sorted(set(hits))


def in_window(day, window):
    return window["start"] <= day <= window["end"]
