"""B03 group 2 (row accounting): row observations, accepted totals, exclusions, duplicates and ledger reconciliation."""
import re
import unicodedata
from collections import Counter
from itertools import combinations

from identity.model import key as scoped_key
from v3.b03.common import Rejected, digest

DISPOSITIONS = ("accepted", "excluded", "duplicate", "unresolved")
EXCLUSION_CODES = {"AWARD", "AMENDMENT", "CANCELLATION", "DISPOSAL", "NON_PROCUREMENT"}
AMENDMENT_KINDS = {"corrigendum", "extension", "addendum", "amendment"}


def observe_pages(attempts):
    """B03.06 Key each row by window, page snapshot and offset so a retried page adds nothing."""
    seen, added = {}, []
    for window, page_no, rows in attempts:
        snapshot = digest(rows)
        count = 0
        for offset, row in enumerate(rows):
            k = f"{window}|p{page_no}|{snapshot[:16]}|{offset}"
            if k not in seen:
                seen[k] = {"window": window, "page": page_no, "snapshot": snapshot, "offset": offset, "ref": row["ref"]}
                count += 1
        added.append(count)
    pages = {}
    for obs in seen.values():
        entry = pages.setdefault(f"{obs['window']}|p{obs['page']}", {"snapshots": set(), "rows": 0})
        entry["snapshots"].add(obs["snapshot"])
        entry["rows"] += 1
    counts = {p: (e["rows"] if len(e["snapshots"]) == 1 else None) for p, e in sorted(pages.items())}
    moved = sorted(p for p, e in pages.items() if len(e["snapshots"]) > 1)
    return {"observations": sorted(seen), "added": added, "counts": counts, "snapshot_changed": moved}


def _group(kind):
    if kind == "invitation":
        return "invitation"
    if kind in AMENDMENT_KINDS:
        return "amendment"
    return kind


def accept(rows):
    """B03.07 Accept only rows whose final disposition is an invitation; awards and amendments stay out."""
    groups = Counter(_group(r["kind"]) for r in rows)
    accepted = sorted(r["id"] for r in rows if r["kind"] == "invitation")
    return {"accepted": accepted, "accepted_total": len(accepted), "groups": dict(sorted(groups.items()))}


def reconcile_accepted(rows, accepted_ids):
    """B03.07 Compare a stored accepted-ID list with rows currently classified as invitations."""
    invitations = {r["id"] for r in rows if r["kind"] == "invitation"}
    stored = set(accepted_ids)
    return {"stale": sorted(stored - invitations), "unaccepted": sorted(invitations - stored),
            "matches": stored == invitations}


def exclude(rows):
    """B03.08 Record an exclusion code and source row before filtering; uncoded rows block reconciliation."""
    excluded, unreconciled = [], []
    for r in rows:
        if r["kind"] == "invitation":
            continue
        code = r.get("exclusion_code")
        if code in EXCLUSION_CODES:
            excluded.append({"row": r["id"], "code": code, "kind": r["kind"]})
        else:
            unreconciled.append(r["id"])
    reasons = Counter(e["code"] for e in excluded)
    invitations = sum(1 for r in rows if r["kind"] == "invitation")
    balanced = invitations + len(excluded) + len(unreconciled) == len(rows)
    return {"excluded": excluded, "reasons": dict(sorted(reasons.items())), "invitation_total": invitations,
            "unreconciled": unreconciled, "reconciled": balanced and not unreconciled
            and sum(reasons.values()) == len(excluded)}


def _fold(text):
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def dispositions(records):
    """B03.09 Confirmed copies point to a canonical ID; uncertain matches stay unresolved with candidates."""
    canonical, out = {}, {}
    for r in records:
        k = scoped_key("inv", r["issuer"], r["ref"], r["event"])
        if k in canonical:
            out[r["id"]] = {"disposition": "duplicate", "canonical": canonical[k]}
        else:
            canonical[k] = r["id"]
            out[r["id"]] = {"disposition": "accepted"}
    firsts = [r for r in records if out[r["id"]]["disposition"] == "accepted"]
    for a, b in combinations(firsts, 2):
        signals = []
        if set(a["refs"]) & set(b["refs"]):
            signals.append("shared-reference")
        if _fold(a["title"]) == _fold(b["title"]) and a["closing"] == b["closing"]:
            signals.append("title-closing")
        if signals:
            entry = out[b["id"]]
            if entry["disposition"] != "unresolved":
                out[b["id"]] = entry = {"disposition": "unresolved", "candidates": [], "signals": []}
            entry["candidates"].append(a["id"])
            entry["signals"] = sorted(set(entry["signals"]) | set(signals))
    counts = Counter(v["disposition"] for v in out.values())
    return {"records": out, "counts": {d: counts.get(d, 0) for d in DISPOSITIONS if d != "excluded"}}


def reconcile(rows, disposition_of, ledger_ids):
    """B03.10 One disposition per row; accepted references compared both ways with an independent ledger."""
    unclassified = [r["id"] for r in rows if disposition_of.get(r["id"]) not in DISPOSITIONS]
    counts = Counter(disposition_of[r["id"]] for r in rows if r["id"] not in unclassified)
    accepted = {r["ref"] for r in rows if disposition_of.get(r["id"]) == "accepted"}
    ledger = set(ledger_ids)
    if len(ledger) != len(ledger_ids):
        raise Rejected("ledger-duplicate-ids", ids=sorted(i for i, c in Counter(ledger_ids).items() if c > 1))
    return {"rows": len(rows), "counts": {d: counts.get(d, 0) for d in DISPOSITIONS},
            "unclassified": unclassified, "rows_reconciled": not unclassified and sum(counts.values()) == len(rows),
            "totals_equal": len(accepted) == len(ledger),
            "ledger_omissions": sorted(accepted - ledger), "product_misses": sorted(ledger - accepted),
            "ledger_match": accepted == ledger}


def page_claim(page_id, rows, disposition_of):
    """B03-2 A page is claimed complete only when every row carries a disposition."""
    unclassified = [r["id"] for r in rows if disposition_of.get(r["id"]) not in DISPOSITIONS]
    return {"page": page_id, "rows": len(rows), "claim": "incomplete" if unclassified else "complete",
            "unclassified": unclassified}


_EXCLUDED_KIND = re.compile(r"^(award|corrigendum|extension|addendum|amendment|cancellation|disposal)$")


def window_dispositions(rows, records):
    """Exit helper: combine exclusions and duplicate decisions into one disposition per row."""
    out = {}
    decided = dispositions(records)["records"]
    for r in rows:
        if r["kind"] == "invitation":
            out[r["id"]] = decided[r["id"]]["disposition"] if r["id"] in decided else None
        elif _EXCLUDED_KIND.match(r["kind"]) and r.get("exclusion_code") in EXCLUSION_CODES:
            out[r["id"]] = "excluded"
        else:
            out[r["id"]] = None
    return out
