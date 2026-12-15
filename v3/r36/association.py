"""R36 group 3: composite-key links, scoped short references, lot targets, multi-package links, review."""
import re
import sqlite3

from v3.r36.core import Queue, Rejected, key

ROMAN = {"i": 1, "ii": 2, "iii": 3, "iv": 4, "v": 5, "vi": 6, "vii": 7, "viii": 8, "ix": 9, "x": 10}
PACKAGE = re.compile(r"\b(?:package|pkg|lot)\s*(?:no\.?\s*)?[-.]?\s*([0-9]+|[ivx]+)\b", re.I)
ALL = {"all lots", "all packages", "all"}


class Registry:
    """R36 Synthetic tender register; corrections attach only through a control in this module."""

    def __init__(self, tenders):
        self.tenders = {t["id"]: t for t in tenders}

    def attach(self, tender_id, correction_id):
        links = self.tenders[tender_id]["corrections"]
        if correction_id not in links:
            links.append(correction_id)
        return tender_id


def link_by_key(correction, registry):
    """R36.11 Resolve a correction by verified issuing authority and tender number together."""
    if correction.get("authority_verified") is not True:
        raise Rejected("authority_unverified", correction=correction["id"])
    wanted = key("tender", correction["authority"], correction["tender_no"])
    hits = [t["id"] for t in registry.tenders.values() if key("tender", t["authority"], t["tender_no"]) == wanted]
    if len(hits) != 1:
        raise Rejected("no_composite_match" if not hits else "composite_not_unique", correction=correction["id"])
    return registry.attach(hits[0], correction["id"])


class ScopedIndex:
    """R36.12 Short references indexed within issuer and procurement year; unknown scope links nothing."""

    def __init__(self, tenders):
        self.index = {}
        for t in tenders:
            self.index.setdefault((t["authority"], t["year"], t["short"]), []).append(t["id"])

    def resolve(self, correction):
        if not correction.get("authority") or not correction.get("year"):
            raise Rejected("scope_unknown", correction=correction["id"])
        hits = self.index.get((correction["authority"], correction["year"], correction["short"]), [])
        if len(hits) != 1:
            raise Rejected("no_scoped_match" if not hits else "scoped_not_unique", correction=correction["id"])
        return hits[0]


def lot_targets(scope, tender):
    """R36.13 Map package names in a scope to this tender's lot IDs; unknown packages are refused."""
    text = " ".join(scope.casefold().split())
    if text in ALL:
        return sorted(tender["lots"])
    found = []
    for token in PACKAGE.findall(text):
        number = int(token) if token.isdigit() else ROMAN.get(token)
        if number is None:
            raise Rejected("scope_unparsed", scope=scope)
        lot = f"P{number}"
        if lot not in tender["lots"]:
            raise Rejected("lot_not_in_tender", lot=lot, tender=tender["id"])
        found.append(lot)
    if not found:
        raise Rejected("scope_unparsed", scope=scope)
    return sorted(set(found))


def apply_lot_change(tender, correction):
    """R36.13 Write the corrected field only into the lots the correction names."""
    targets = lot_targets(correction["scope"], tender)
    for lot in targets:
        tender["lots"][lot][correction["field"]] = correction["value"]
    return targets


class CorrectionLinks:
    """R36.14 One correction row and a unique (correction, package) pair per affected package."""

    def __init__(self):
        self.db = sqlite3.connect(":memory:")
        self.db.executescript(
            "CREATE TABLE corrections (id TEXT PRIMARY KEY, tender TEXT NOT NULL);"
            "CREATE TABLE links (correction TEXT NOT NULL REFERENCES corrections(id), package TEXT NOT NULL,"
            " UNIQUE (correction, package));")

    def record(self, correction_id, tender, packages):
        with self.db:
            row = self.db.execute("SELECT tender FROM corrections WHERE id = ?", (correction_id,)).fetchone()
            if row and row[0] != tender:
                raise Rejected("correction_tender_conflict", correction=correction_id)
            self.db.execute("INSERT OR IGNORE INTO corrections VALUES (?, ?)", (correction_id, tender))
            self.db.executemany("INSERT OR IGNORE INTO links VALUES (?, ?)", [(correction_id, p) for p in packages])
        return self.view(correction_id)

    def view(self, correction_id):
        rows = self.db.execute("SELECT COUNT(*) FROM corrections WHERE id = ?", (correction_id,)).fetchone()[0]
        links = [p for (p,) in self.db.execute(
            "SELECT package FROM links WHERE correction = ? ORDER BY package", (correction_id,))]
        return {"correction": correction_id, "rows": rows, "packages": links}


def associate(correction, registry, queue=None):
    """R36.15 Link only a unique candidate; otherwise keep every candidate and its evidence for review."""
    queue = queue if queue is not None else Queue()
    candidates = []
    for t in sorted(registry.tenders.values(), key=lambda t: t["id"]):
        if (t["short"], t["year"]) != (correction["short"], correction["year"]):
            continue
        matched = ["short", "year"]
        if correction.get("authority_verified") is True:
            if t["authority"] != correction["authority"]:
                continue
            matched.append("authority")
        candidates.append({"tender": t["id"], "authority": t["authority"], "division": t["division"],
                           "matched": matched})
    if not candidates:
        raise Rejected("no_candidate", correction=correction["id"])
    if len(candidates) == 1 and correction.get("authority_verified") is True:
        return {"linked": registry.attach(candidates[0]["tender"], correction["id"]), "review": None}
    identity = [correction["id"], [c["tender"] for c in candidates]]
    queue.add("association_review", identity, correction=correction["id"], candidates=candidates, status="paused")
    return {"linked": None, "review": key("association_review", identity)}
