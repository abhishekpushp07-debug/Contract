"""B03 group 1 (scan boundaries): frozen partitions, page edges, windowed traversal, loop stop and resume."""
import json
from datetime import date, datetime, timedelta
from pathlib import Path

from identity.model import key as scoped_key
from v3.b03.common import Rejected, digest


def _active(office, start, end):
    """Half-open overlap of an office's dated roster interval with a bin."""
    return office["from"] < end and start < (office.get("to") or "9999-12-31")


def freeze_partitions(roster, bins, categories, history, period_start, low_max):
    """B03.01 Cross dated offices with fixed date/category bins; strata come only from an earlier period."""
    late = sorted({h["office_id"] for h in history if h["date"] >= period_start})
    if late:
        raise Rejected("history-not-earlier", offices=late, period_start=period_start)
    seen = {}
    for row in history:
        seen[row["office_id"]] = seen.get(row["office_id"], 0) + 1
    strata, cells = {}, []
    for office in sorted(roster, key=lambda o: o["office_id"]):
        oid = office["office_id"]
        strata[oid] = "low" if seen.get(oid, 0) <= low_max else "high"
        for b in bins:
            if not _active(office, b["start"], b["end"]):
                continue
            for category in categories:
                cells.append({"cell": f"{oid}|{b['id']}|{category}", "office_id": oid, "bin": b["id"],
                              "category": category, "stratum": strata[oid]})
    body = {"period_start": period_start, "bins": bins, "categories": list(categories),
            "low_max": low_max, "history_counts": dict(sorted(seen.items())), "strata": strata, "cells": cells}
    return dict(body, digest=digest(body))


def assign(plan, observations):
    """B03.01 Count observations into frozen cells; zero cells stay and strata never relabel."""
    body = {k: v for k, v in plan.items() if k != "digest"}
    if digest(body) != plan["digest"]:
        raise Rejected("plan-altered")
    counts = {c["cell"]: 0 for c in plan["cells"]}
    outside = []
    for obs in observations:
        hit = [b["id"] for b in plan["bins"] if b["start"] <= obs["date"] < b["end"]]
        cell = f"{obs['office_id']}|{hit[0]}|{obs['category']}" if hit else None
        if cell in counts:
            counts[cell] += 1
        else:
            outside.append(obs["id"])
    offices = {}
    for c in plan["cells"]:
        entry = offices.setdefault(c["office_id"], {"stratum": c["stratum"], "cells": 0, "observed": 0})
        entry["cells"] += 1
        entry["observed"] += counts[c["cell"]]
    return {"plan": plan["digest"], "counts": counts, "offices": offices, "outside": sorted(outside)}


def page_edges(source, page_no, sort_order, captured_at, rows):
    """B03.02 Save the first and last printed references of one listing page."""
    if not rows:
        raise Rejected("empty-page", source=source, page=page_no)
    return {"source": source, "page": page_no, "sort": sort_order, "size": len(rows),
            "first": rows[0]["ref"], "last": rows[-1]["ref"], "captured_at": captured_at}


def compare_edges(saved, revisit):
    """B03.02 Flag possible movement across a saved page boundary when an edge reference changes."""
    differs = [f for f in ("source", "page", "sort") if saved[f] != revisit[f]]
    if differs:
        raise Rejected("not-comparable", fields=differs)
    moved = {edge: [saved[edge], revisit[edge]] for edge in ("first", "last") if saved[edge] != revisit[edge]}
    return {"page": saved["page"], "flag": "possible-boundary-movement" if moved else "stable", "edges": moved,
            "size": [saved["size"], revisit["size"]], "between": [saved["captured_at"], revisit["captured_at"]]}


def date_windows(first_day, days):
    """B03.03 Fixed daily windows [day 00:00, next day 00:00) in portal-local time."""
    start = date.fromisoformat(first_day)
    return [{"id": f"W{n + 1}", "start": f"{start + timedelta(days=n)}T00:00",
             "end": f"{start + timedelta(days=n + 1)}T00:00"} for n in range(days)]


def _query(rows, q_from, q_to, page_no, size):
    """Synthetic portal date filter with strict bounds on both sides (the boundary rule is unknown)."""
    hit = sorted((r for r in rows if q_from < datetime.fromisoformat(r["at"]) < q_to), key=lambda r: (r["at"], r["ref"]))
    return hit[page_no * size:(page_no + 1) * size], len(hit) > (page_no + 1) * size


def traverse(listing, windows, overlap_minutes, budgets, page_size):
    """B03.03 Walk overlapping date windows per host within a request budget; dedupe by scoped event ID."""
    pad = timedelta(minutes=overlap_minutes)
    events, deferred, pages, spent = {}, [], [], {}
    for host in sorted(listing):
        spent[host] = 0
        for w in windows:
            q_from = datetime.fromisoformat(w["start"]) - pad
            q_to = datetime.fromisoformat(w["end"]) + pad
            page_no = 0
            while True:
                if spent[host] >= budgets[host]:
                    deferred.append({"host": host, "window": w["id"], "page": page_no + 1})
                    break
                spent[host] += 1
                rows, more = _query(listing[host], q_from, q_to, page_no, page_size)
                pages.append({"host": host, "window": w["id"], "page": page_no + 1, "rows": len(rows)})
                for r in rows:
                    k = scoped_key("evt", r["issuer"], r["ref"], r["event"])
                    entry = events.setdefault(k, {"issuer": r["issuer"], "ref": r["ref"], "event": r["event"],
                                                  "at": r["at"], "windows": []})
                    if w["id"] not in entry["windows"]:
                        entry["windows"].append(w["id"])
                if not more:
                    break
                page_no += 1
    found = sorted(events.values(), key=lambda e: (e["at"], e["issuer"], e["ref"]))
    return {"events": found, "event_count": len(found), "pages": pages, "requests": spent,
            "deferred": deferred, "complete": not deferred}


def follow(pages, start, limit=100):
    """B03.04 Follow next-page tokens; stop on a revisited token or a repeated ordered row fingerprint."""
    tokens, prints, accepted, rechecks = [], {}, [], []
    token, prior = start, None
    while token is not None and len(tokens) < limit:
        if token in tokens:
            return _stopped(accepted, tokens, rechecks, "cycle", token, prior)
        page = pages.get(token)
        if page is None:
            return _stopped(accepted, tokens, rechecks, "missing-page", token, prior)
        refs = [r["ref"] for r in page["rows"]]
        mark = digest(refs)
        if mark in prints:
            return _stopped(accepted, tokens, rechecks, "repeated-rows", token, prior, same_as=prints[mark])
        shifted = [ref for ref in refs if ref in accepted]
        if shifted:
            rechecks.append({"page": token, "prior": prior, "shifted": shifted})
        accepted.extend(ref for ref in refs if ref not in accepted)
        tokens.append(token)
        prints[mark] = token
        token, prior = page.get("next"), token
    if token is not None:
        return _stopped(accepted, tokens, rechecks, "page-limit", token, prior)
    return {"accepted": accepted, "pages": tokens, "rechecks": rechecks, "complete": not rechecks, "gap": None}


def _stopped(accepted, tokens, rechecks, reason, token, prior, same_as=None):
    gap = {"reason": reason, "token": token, "after_page": prior, "after_ref": accepted[-1] if accepted else None,
           "range": "unconfirmed"}
    if same_as:
        gap["same_as"] = same_as
    return {"accepted": accepted, "pages": tokens, "rechecks": rechecks, "complete": False, "gap": gap}


def _page(rows, number, size):
    return rows[(number - 1) * size:number * size]


def save_state(path, state):
    """B03.05 Persist the page cursor and accepted IDs so a restarted run can reopen them."""
    Path(path).write_text(json.dumps(state, sort_keys=True), encoding="utf-8")


def load_state(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def resume_scan(listing, size, state, crash_after=None):
    """B03.05 Read from the last confirmed page (re-read on restart) and upsert IDs; optionally crash."""
    cursor = state.setdefault("cursor", None)
    store = state.setdefault("store", {})
    number = cursor["page"] if cursor else 1
    log = []
    while True:
        rows = _page(listing, number, size)
        if not rows:
            break
        for r in rows:
            if r["ref"] in store:
                log.append({"page": number, "ref": r["ref"], "write": "unchanged"})
            else:
                store[r["ref"]] = {"first_page": number, "run": state.get("run", 1)}
                log.append({"page": number, "ref": r["ref"], "write": "inserted"})
        state["cursor"] = {"page": number, "last_ref": rows[-1]["ref"],
                           "accepted": [r["ref"] for r in rows]}
        if crash_after is not None and number == crash_after:
            return {"status": "crashed", "cursor": state["cursor"], "log": log}
        number += 1
    return {"status": "finished", "cursor": state["cursor"], "log": log,
            "ids": sorted(store), "count": len(store)}


def scan_windows(chains):
    """B03-1 Follow each window's page chain; any stop marks that window incomplete with an explicit gap."""
    windows, gaps = {}, []
    for wid in sorted(chains):
        pages, start = chains[wid]
        r = follow(pages, start)
        windows[wid] = {"complete": r["complete"], "accepted": len(r["accepted"]), "last_ref": r["accepted"][-1]}
        if r["gap"]:
            gaps.append(dict(r["gap"], window=wid))
    return {"windows": windows, "complete": not gaps, "gaps": gaps}
