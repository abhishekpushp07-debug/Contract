"""R30 group 5: sample statement, official-field comparison, pinned paging, latency and pilot assessment."""
from datetime import datetime
from math import ceil
from zoneinfo import ZoneInfo

from v3.r30.core import Rejected, digest
from v3.r30.relevance import replay_sample


def sample_statement(manifest, executions, executed_on):
    """R30.21 Distinct selected query IDs and the selection date, stated apart from the execution date."""
    selected = sorted({qid for qid, _, _ in replay_sample(manifest)})
    ran = [e["qid"] for e in executions]
    unknown = sorted(set(ran) - set(selected))
    if unknown:
        raise Rejected("unsampled_query", qids=unknown)
    duplicates = sorted(q for q in set(ran) if ran.count(q) > 1)
    return {"selected": len(selected), "selected_on": manifest["selected_on"], "executed_on": executed_on,
            "executions": len(ran), "duplicate_executions": duplicates, "sample_digest": manifest["digest"],
            "statement": f"{len(selected)} queries selected on {manifest['selected_on']}; run on {executed_on}"}


def _instant(value, zone):
    return datetime.fromisoformat(value).replace(tzinfo=ZoneInfo(zone))


def compare_fields(official, card, api):
    """R30.22 Card and API are each checked against the dated official clause for the same lot and revision."""
    rows = {}
    for name, shown in (("card", card), ("api", api)):
        if (shown["lot_key"], shown["revision"]) != (official["lot_key"], official["revision"]):
            rows[name] = {"ok": False, "reason": "not_comparable"}
        elif _instant(shown["closing"], shown["tz"]) != _instant(official["closing"], official["tz"]):
            rows[name] = {"ok": False, "reason": "deadline_differs_from_official", "shown": shown["closing"],
                          "official": official["closing"]}
        else:
            rows[name] = {"ok": True, "reason": "matches_official"}
    return {"lot_key": official["lot_key"], "clause": official["clause"], "card": rows["card"], "api": rows["api"],
            "card_api_agree": _instant(card["closing"], card["tz"]) == _instant(api["closing"], api["tz"]),
            "passed": rows["card"]["ok"] and rows["api"]["ok"]}


def start_walk(ranked_ids, page_size):
    """R30.23 First page plus a cursor that pins the ordered starting snapshot."""
    ids = list(ranked_ids)
    if len(set(ids)) != len(ids):
        raise Rejected("duplicate_result_id")
    cursor = {"snapshot": digest(ids), "ids": ids, "offset": page_size, "page_size": page_size}
    return ids[:page_size], cursor


def next_page(cursor, serving_ids):
    """R30.23 Serve the next page from the pinned snapshot; report (never splice) results added since."""
    if digest(cursor["ids"]) != cursor["snapshot"]:
        raise Rejected("cursor_tampered")
    start, end = cursor["offset"], cursor["offset"] + cursor["page_size"]
    added = [i for i in serving_ids if i not in cursor["ids"]]
    return cursor["ids"][start:end], dict(cursor, offset=end), added


def walk_report(pages, snapshot_ids):
    """R30.23 Concatenated pages must equal the starting snapshot, complete and duplicate-free."""
    joined = [i for page in pages for i in page]
    return {"complete": joined == list(snapshot_ids), "duplicates": sorted({i for i in joined if joined.count(i) > 1}),
            "missing": [i for i in snapshot_ids if i not in joined]}


def latency(trials):
    """R30.24 Submit-to-first-usable-result per trial; median and nearest-rank p95 of the sorted durations."""
    durations = []
    for t in trials:
        if t.get("usable_ms") is None:
            raise Rejected("no_usable_mark", trial=t["trial"])
        durations.append(t["usable_ms"] - t["submit_ms"])
    durations.sort()
    n = len(durations)
    if not n:
        raise Rejected("empty_sample")
    median = durations[n // 2] if n % 2 else (durations[n // 2 - 1] + durations[n // 2]) / 2
    return {"n": n, "median": median, "p95": durations[ceil(0.95 * n) - 1], "max": durations[-1],
            "durations": durations}


def _contractor(trial):
    if trial["kind"] != "contractor":
        return False
    if trial.get("participant") != "contractor" or trial.get("setting") != "field":
        raise Rejected("desktop_sample_not_contractor_trial", trial=trial["trial"])
    return True


def pilot_assessment(statement, issues, trials, timing, target_ms=1000):
    """R30.25/R30-5 Private pilot summary: limited preview while defects, trials or targets remain open."""
    unresolved = [i["issue"] for i in issues if i["status"] != "resolved"]
    contractor = [t for t in trials if _contractor(t)]
    by_status = {}
    for t in contractor:
        by_status.setdefault(t["status"], []).append(t["trial"])
    outstanding = sorted(t["trial"] for t in contractor if t["status"] != "passed")
    desktop = [t for t in trials if t["kind"] == "desktop_sample"]
    missed = [f"p95 {timing['p95']} ms > {target_ms} ms"] if timing["p95"] > target_ms else []
    open_items = bool(unresolved or outstanding or not contractor or missed)
    return {"status": "limited_preview" if open_items else "ready_for_owner_decision",
            "sample": statement["statement"], "unresolved_defects": unresolved,
            "contractor_trials": {k: sorted(v) for k, v in sorted(by_status.items())},
            "outstanding_contractor_trials": outstanding, "contractor_trials_recorded": len(contractor),
            "desktop_sample": {"trials": len(desktop), "passed": sum(t["status"] == "passed" for t in desktop)},
            "latency": {"median": timing["median"], "p95": timing["p95"], "n": timing["n"]},
            "missed_targets": missed}
