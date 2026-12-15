"""B03 group 5 (coverage sample): frozen audit sets, AAI March check, miss stages, recovery runs and counts."""
from collections import Counter

from v3.b03.common import Rejected, digest

SET_KINDS = ("official-ledger", "buyer-first")
STATEWIDE_FRAME = "statewide-roster"
FRAMES = ("first-page", "ledger-export", "district-board", STATEWIDE_FRAME)


def freeze_set(kind, items, cutoff, frozen_at, selector, frame):
    """B03.21 Freeze one audit list with its cutoff, selector, sampling frame and hash before any output is viewed."""
    if kind not in SET_KINDS:
        raise Rejected("unknown-set-kind", kind=kind)
    if frame not in FRAMES:
        raise Rejected("unknown-frame", frame=frame)
    late = sorted(i["id"] for i in items if i["seen_at"] > cutoff)
    if late:
        raise Rejected("after-cutoff", ids=late, cutoff=cutoff)
    body = {"kind": kind, "cutoff": cutoff, "frozen_at": frozen_at, "selector": selector, "frame": frame,
            "items": sorted(items, key=lambda i: i["id"])}
    return dict(body, digest=digest(body))


def _intact(frozen):
    return digest({k: v for k, v in frozen.items() if k != "digest"}) == frozen["digest"]


def audit(ledger_set, buyer_set, output_ids, viewed_at, later=()):
    """B03.21 Score the two frozen sets separately; post-cutoff notices are listed, never scored."""
    for s in (ledger_set, buyer_set):
        if not _intact(s):
            raise Rejected("set-altered", kind=s["kind"])
        if s["frozen_at"] >= viewed_at:
            raise Rejected("frozen-after-viewing", kind=s["kind"])
    if ledger_set["selector"] == buyer_set["selector"]:
        raise Rejected("sets-not-independent", selector=ledger_set["selector"])
    seen = set(output_ids)

    def score(s, ref):
        rows = [{"id": i["id"], "found": ref(i) in seen, "on_portal": ref(i) is not None} for i in s["items"]]
        return {"digest": s["digest"], "size": len(rows), "found": sum(r["found"] for r in rows),
                "missing": [r["id"] for r in rows if not r["found"]],
                "not_on_portal": [r["id"] for r in rows if not r["on_portal"]]}

    return {"ledger": score(ledger_set, lambda i: i["id"]), "buyer_first": score(buyer_set, lambda i: i["portal_ref"]),
            "post_cutoff": sorted(i["id"] for i in later if i["seen_at"] > buyer_set["cutoff"])}


AAI_MONTH = "2026-03"
AAI_SIZE = 145


def validate_aai(rows, frozen=None):
    """B03.22 The March 2026 AAI set must hold exactly 145 distinct March IDs (and match a frozen list if given)."""
    ids = [r["id"] for r in rows]
    dups = sorted(i for i, c in Counter(ids).items() if c > 1)
    outside = sorted(r["id"] for r in rows if not r["published"].startswith(AAI_MONTH))
    dropped = sorted(set(frozen["ids"]) - set(ids)) if frozen else []
    if dups or outside or dropped or len(set(ids)) != AAI_SIZE:
        raise Rejected("aai-set-invalid", rows=len(ids), distinct=len(set(ids)), duplicates=dups, outside=outside,
                       dropped=dropped)
    ordered = sorted(ids)
    return {"month": AAI_MONTH, "count": len(ordered), "ids": ordered, "digest": digest(ordered)}


def compare_aai(aai, history):
    """B03.22 Compare all 145 IDs with dated independent history or mark the comparison unavailable."""
    if history is None:
        return {"status": "unavailable", "reason": "independent-history-absent", "of": aai["count"], "compared": 0,
                "match_rate": None}
    if not history.get("as_of"):
        return {"status": "unavailable", "reason": "independent-history-undated", "of": aai["count"], "compared": 0,
                "match_rate": None}
    if history.get("source") in ("aai-ledger", "same-as-ledger"):
        return {"status": "unavailable", "reason": "history-not-independent", "of": aai["count"], "compared": 0,
                "match_rate": None}
    known = set(history["ids"])
    matched = [i for i in aai["ids"] if i in known]
    return {"status": "compared", "of": aai["count"], "compared": aai["count"], "matched": len(matched),
            "absent_in_history": [i for i in aai["ids"] if i not in known], "as_of": history["as_of"],
            "match_rate": f"{len(matched)}/{aai['count']}"}


STAGES = ("rights", "parsing", "matching", "index")


def classify_misses(audit_ids, traces, search_ids, cutoff):
    """B03.23 Assign each missed audit ID its first failed stage; late publications are kept apart."""
    hits, misses, late = [], {}, []
    found = set(search_ids)
    for i in sorted(audit_ids):
        t = traces.get(i, {})
        if t.get("published_at", "") > cutoff:
            late.append(i)
            continue
        if i in found:
            hits.append(i)
            continue
        disc = t.get("discovery")
        if not disc or not disc["ok"]:
            misses[i] = "discovery"
            continue
        if disc["at"] > cutoff:
            misses[i] = "timing"
            continue
        misses[i] = next((s for s in STAGES if not t.get(s) or not t[s]["ok"] or t[s]["at"] > cutoff), "index")
    by_stage = Counter(misses.values())
    return {"hits": hits, "misses": misses, "by_stage": dict(sorted(by_stage.items())), "late_arrivals": late}


def score_window(window):
    """B03.24 Freeze one window's original score; later repairs never rewrite it."""
    eligible = sorted(window["eligible"])
    found = sorted(set(window["found"]) & set(eligible))
    body = {"window": window["window"], "start": window["start"], "end": window["end"], "eligible": eligible,
            "found": found, "missed": sorted(set(eligible) - set(found)), "recall": f"{len(found)}/{len(eligible)}"}
    return dict(body, digest=digest(body))


def recovery_run(scored, rescan, run_id):
    """B03.24 Save backfill detections in a recovery run linked to the original window ID."""
    if digest({k: v for k, v in scored.items() if k != "digest"}) != scored["digest"]:
        raise Rejected("window-altered", window=scored["window"])
    detections = []
    for item in sorted(rescan, key=lambda x: x["id"]):
        if not scored["start"] <= item["published"] < scored["end"] or item["id"] in scored["found"]:
            continue
        kind = "recovered-miss" if item["id"] in scored["missed"] else "late-insertion"
        detections.append({"id": item["id"], "kind": kind, "first_visible": item["first_visible"]})
    totals = Counter(d["kind"] for d in detections)
    return {"run": run_id, "window": scored["window"], "window_digest": scored["digest"],
            "original_recall": scored["recall"], "detections": detections,
            "totals": {k: totals.get(k, 0) for k in ("recovered-miss", "late-insertion")}}


MATERIAL = ("lots", "deadline", "value", "documents")


def report(records, original_misses):
    """B03.25 Count opportunities, material revisions, lots and recovered misses separately."""
    last, material, lots, per_invitation = {}, [], set(), {}
    for r in sorted(records, key=lambda x: x["observed"]):
        inv = r["invitation"]
        mark = digest({k: r[k] for k in MATERIAL})
        if inv in last and last[inv] != mark and (inv, mark) not in material:
            material.append((inv, mark))
        last[inv] = mark
        lots.update((inv, lot) for lot in r["lots"])
        per_invitation.setdefault(inv, {"opportunities": 1, "lots": set()})["lots"].update(r["lots"])
    for inv, entry in per_invitation.items():
        entry["lots"] = len(entry["lots"])
        entry["material_revisions"] = sum(1 for m in material if m[0] == inv)
    return {"unique_opportunities": len(last), "material_revisions": len(material), "lots": len(lots),
            "recovered_misses": sorted(i for i in original_misses if i in last),
            "open_misses": sorted(i for i in original_misses if i not in last),
            "per_invitation": dict(sorted(per_invitation.items()))}


def describe_claim(frozen, score, requested_scope):
    """B03-5 Word a recall figure by the frame sealed into its frozen set; only a frozen roster frame reads statewide."""
    if not _intact(frozen):
        raise Rejected("set-altered", kind=frozen["kind"])
    if score["digest"] != frozen["digest"] or score["size"] != len(frozen["items"]):
        raise Rejected("score-not-from-set", kind=frozen["kind"])
    frame = frozen["frame"]
    label = f"{frame} of {frozen['selector']}: {score['found']}/{score['size']}"
    if requested_scope == "statewide" and frame != STATEWIDE_FRAME:
        raise Rejected("scope-overclaim", frame=frame, allowed=label)
    return {"label": label, "scope": "statewide" if requested_scope == "statewide" else frame,
            "rate": f"{score['found']}/{score['size']}" if score["size"] else None}
