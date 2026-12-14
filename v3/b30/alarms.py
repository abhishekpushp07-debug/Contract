"""B30 group 3 (drift alarms): field loss, page drops, stale snapshots, correction gaps and shell or partial scans."""
from math import ceil
from statistics import median

from .common import digest, ref_key

REQUIRED = ("ref", "title", "deadline")
MAX_RATE_DROP = 0.2


def _rates(rows, fields):
    return {f: (sum(1 for r in rows if (r.get(f) or "").strip()) / len(rows) if rows else 0.0) for f in fields}


def field_loss(accepted, candidate, mapping):
    """B30.11 Compare required columns and nonblank rates with the accepted scan before any deadline is replaced."""
    reasons = [{"field": f, "reason": "column-missing", "column": mapping[f]}
               for f in REQUIRED if mapping[f] not in candidate["columns"]]
    rows = [{f: raw.get(mapping[f], "") for f in REQUIRED} for raw in candidate["rows"]]
    before, after = _rates(accepted["rows"], REQUIRED), _rates(rows, REQUIRED)
    for f in REQUIRED:
        if before[f] - after[f] > MAX_RATE_DROP:
            reasons.append({"field": f, "reason": "nonblank-drop", "accepted": before[f], "candidate": after[f]})
    kept = {r["ref"]: r["deadline"] for r in accepted["rows"]}
    if reasons:
        return {"scan": candidate["scan"], "decision": "review", "reasons": reasons, "rates": after,
                "deadlines": kept, "replaced": []}
    new = {r["ref"]: r["deadline"] for r in rows}
    return {"scan": candidate["scan"], "decision": "accept", "reasons": [], "rates": after, "deadlines": new,
            "replaced": sorted(k for k in new if kept.get(k) != new[k])}


def page_drop(candidate, history):
    """B30.12 Reconcile pages with the declared hits and earlier complete windows before accepting a drop."""
    observed_pages = len(candidate["pages"])
    observed_rows = sum(candidate["pages"])
    expected_pages = ceil(candidate["total_hits"] / candidate["page_size"])
    usual = median(h["pages"] for h in history if h["complete"]) if any(h["complete"] for h in history) else None
    reasons = []
    if observed_pages < expected_pages:
        reasons.append("pages-below-declared-total")
    if observed_rows < candidate["total_hits"]:
        reasons.append("rows-below-total-hits")
    if usual is not None and usual > 1 and observed_pages == 1 and not candidate.get("explained_by"):
        reasons.append("drop-to-one-page-vs-history")
    return {"source": candidate["source"], "decision": "hold" if reasons else "accept", "reasons": reasons,
            "pages": {"observed": observed_pages, "expected": expected_pages, "history_median": usual},
            "rows": {"observed": observed_rows, "declared": candidate["total_hits"]}}


def snapshot_hash(refs):
    return digest(sorted(ref_key(r) for r in refs))


def stale_snapshots(snapshots, board, repeats=3):
    """B30.13 Identical consecutive snapshots go to review when an independent issuer board shows newer refs."""
    hashes = [snapshot_hash(s["refs"]) for s in snapshots]
    run = 1
    while run < len(hashes) and hashes[-run - 1] == hashes[-1]:
        run += 1
    since = snapshots[-run]["at"]
    portal = {ref_key(r) for r in snapshots[-1]["refs"]}
    newer = sorted(b["ref"] for b in board["refs"] if ref_key(b["ref"]) not in portal and b["dated"] >= since[:10])
    if run < repeats:
        decision = "changing"
    else:
        decision = "review" if newer else "unchanged-confirmed"
    return {"route": board["route"], "decision": decision, "identical_run": run, "since": since,
            "snapshot": hashes[-1], "board": board["id"], "newer_on_board": newer if run >= repeats else []}


def correction_volume(route, history, current, second_board=None, active_median=3):
    """B30.14 A sudden absence of corrections on a normally active route waits for an independent check."""
    unique = sorted({ref_key(c) for c in current})
    usual = median(history)
    active = usual >= active_median
    sudden = active and (len(unique) == 0 or len(unique) < usual / 4)
    out = {"route": route, "unique": len(unique), "history_median": usual, "active": active}
    if not sudden:
        return dict(out, decision="clear", check=None)
    if second_board is None:
        return dict(out, decision="hold", check={"board": "second-official-board", "status": "required"})
    missed = sorted({ref_key(c) for c in second_board["corrections"]} - set(unique))
    return dict(out, decision="hold" if missed else "clear-after-independent-check",
                check={"board": second_board["id"], "status": "done", "missed": missed})


SHELL_MARKERS = ("password", "captcha", "session expired", "sign in")


def classify_page(page, header):
    """B30.15 A register page must carry the expected table header and a result count before zero means empty."""
    text = page.get("text", "").casefold()
    if page.get("form") == "login" or any(m in text for m in SHELL_MARKERS):
        return "session-shell"
    if page.get("table_header") != header or page.get("result_count") is None:
        return "structure-unrecognised"
    return "valid"


def interpret_register(pages, previous, header):
    """B30.15 Quarantine shells and partial scans by reason; only a validated complete scan replaces the register."""
    held = {}
    for page in pages:
        kind = classify_page(page, header)
        if kind != "valid":
            held.setdefault(kind, []).append(page["page_id"])
    valid = [p for p in pages if classify_page(p, header) == "valid"]
    if valid:
        declared = valid[0]["page_count"]
        seen = sorted(p["page_no"] for p in valid)
        if seen != list(range(1, declared + 1)) and not held:
            held["partial-scan"] = [p["page_id"] for p in valid]
    if held:
        return {"decision": "quarantine", "quarantine": [{"reason": k, "pages": v} for k, v in sorted(held.items())],
                "register": sorted(previous), "count": len(previous), "replaced": False}
    refs = sorted(r for p in valid for r in p["rows"])
    total = valid[0]["result_count"] if valid else 0
    if total != len(refs):
        return {"decision": "quarantine", "quarantine": [{"reason": "count-mismatch", "pages": [p["page_id"]
                for p in valid]}], "register": sorted(previous), "count": len(previous), "replaced": False}
    return {"decision": "accept", "quarantine": [], "register": refs, "count": len(refs), "replaced": True}


def group_check(fx):
    """B30-3 Run all five alarms on one response; any alarm keeps the previous register and every tender in it."""
    loss = field_loss(fx["accepted"], fx["candidate"], fx["mapping"])
    pages = page_drop(fx["paging"], fx["page_history"])
    stale = stale_snapshots(fx["snapshots"], fx["board"])
    volume = correction_volume(fx["route"], fx["correction_history"], fx["corrections"])
    register = interpret_register(fx["register_pages"], fx["previous"], fx["header"])
    alarms = sorted(name for name, hit in (("field-loss", loss["decision"] == "review"),
                                           ("page-drop", pages["decision"] == "hold"),
                                           ("stale-snapshot", stale["decision"] == "review"),
                                           ("correction-gap", volume["decision"] == "hold"),
                                           ("register-quarantine", register["decision"] == "quarantine")) if hit)
    keep = bool(alarms)
    return {"alarms": alarms, "decision": "review" if keep else "accept",
            "register": sorted(fx["previous"]) if keep else register["register"],
            "deadlines": loss["deadlines"], "details": {"field_loss": loss["reasons"], "page_drop": pages["reasons"],
                                                        "snapshot": stale["decision"], "corrections": volume["decision"],
                                                        "register": register["quarantine"]}}
