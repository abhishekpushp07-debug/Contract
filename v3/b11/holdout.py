"""B11 group 5 controls: a frozen district holdout, channel credit, correction elapsed time, interrupted scans, the table."""
from copy import deepcopy
from datetime import date, datetime, time, timedelta
from random import Random

from v3.b11.common import IST, Rejected, at, digest, minutes

KINDS = ("urban", "rural")


def freeze_holdout(divisions, candidates, seed, start):
    """B11.21 Draw dated urban and rural offices per division in turn; an empty group becomes a missing-evidence item."""
    first = date.fromisoformat(start)
    draws, missing = [], []
    for index, division in enumerate(sorted(divisions)):
        for offset, kind in enumerate(KINDS):
            when = (first + timedelta(days=2 * index + offset)).isoformat()
            pool = sorted(c["office"] for c in candidates if c["division"] == division and c["kind"] == kind)
            if not pool:
                missing.append({"division": division, "kind": kind, "date": when, "reason": "no-candidates"})
                continue
            office = Random("%s|%s|%s" % (seed, division, kind)).choice(pool)
            draws.append({"division": division, "kind": kind, "office": office, "date": when})
    plan = {"seed": seed, "draws": draws, "missing": missing}
    accounted = {(r["division"], r["kind"]) for r in draws + missing}
    if accounted != {(d, k) for d in divisions for k in KINDS}:
        raise Rejected("division-unaccounted")
    plan["digest"] = digest({"draws": draws, "missing": missing})
    return plan


def credit_channels(frozen, press, repairs, compared_at):
    """B11.22 Credit each official PR ID only to channels whose frozen results held it; later repairs are never credited."""
    for channel, result in sorted(frozen.items()):
        if result["frozen_at"] > compared_at:
            raise Rejected("not-frozen-before-review", channel=channel)
    held = {ch: {(r["pr"], r["package"]) for r in result["rows"]} for ch, result in frozen.items()}
    found = {}
    for item in press:
        key = (item["pr"], item["package"])
        found["%s|%s" % key] = sorted(ch for ch in held if key in held[ch])
    recall = {ch: "%d/%d" % (sum(ch in v for v in found.values()), len(press)) for ch in sorted(held)}
    logged = [dict(r, credited=False, after_comparison=r["at"] > compared_at) for r in repairs]
    return {"found_by": found, "recall": recall, "missed": sorted(k for k, v in found.items() if not v),
            "repairs": logged}


def _bounds(day, detected):
    start = datetime.combine(date.fromisoformat(day), time(0, 0), tzinfo=IST)
    end = start + timedelta(days=1)
    return [max(0, minutes(end, detected)), minutes(start, detected)]


def correction_elapsed(corrections):
    """B11.23 Detection minus publication per channel; a date-only publication yields local-day bounds, not minutes."""
    channels = {}
    for item in corrections:
        detected = at(item["detected"])
        if "T" in item["published"]:
            row = {"id": item["id"], "precision": "minute", "minutes": minutes(at(item["published"]), detected),
                   "bounds": None}
        else:
            row = {"id": item["id"], "precision": "date", "minutes": None, "bounds": _bounds(item["published"], detected)}
        channels.setdefault(item["channel"], []).append(row)
    return {ch: {"rows": rows, "minute_level": [r["minutes"] for r in rows if r["precision"] == "minute"],
                 "bounded": [r["id"] for r in rows if r["precision"] == "date"]} for ch, rows in sorted(channels.items())}


def scan_window(state, window, pages, total, resume=False):
    """B11.24 Record page edges, keep a partial window open, resume with overlap and never infer cancellation."""
    out = deepcopy(state)
    row = out["windows"].get(window)
    if resume:
        if row is None or row["state"] != "partial":
            raise Rejected("nothing-to-resume", window=window)
        if min(p["page"] for p in pages) > row["resume_from"]:
            raise Rejected("resume-without-overlap", window=window, resume_from=row["resume_from"])
    elif row is not None:
        raise Rejected("window-exists", window=window)
    else:
        row = out["windows"][window] = {"state": "open", "edges": {}, "resume_from": None, "absent": [],
                                        "pages": [], "ids": []}
    for page in sorted(pages, key=lambda p: p["page"]):
        row["edges"][str(page["page"])] = [page["ids"][0], page["ids"][-1]] if page["ids"] else []
        row["pages"] = sorted(set(row["pages"]) | {page["page"]})
        for notice in page["ids"]:
            row["ids"] = row["ids"] if notice in row["ids"] else row["ids"] + [notice]
            if notice not in out["known"]:
                out["known"].append(notice)
                out["alerts"].append(notice)
    done = 0
    while done + 1 in row["pages"]:
        done += 1
    if done == total:
        row.update(state="complete", resume_from=None,
                   absent=sorted(i for i in state["known"] if i not in row["ids"]))
    else:
        row.update(state="partial", resume_from=max(done, 1))
    return out


def compare_full(state, full_ids):
    """B11.24 Compare the reconciled state with the next full scan: lost IDs, duplicate alerts and cancellations."""
    return {"lost": sorted(i for i in full_ids if i not in state["known"]),
            "duplicate_alerts": len(state["alerts"]) - len(set(state["alerts"])), "cancelled": list(state["cancelled"])}


def department_table(departments, calls, revisions, local_checks, missed):
    """B11.25 Join direct calls, revisions, local checks and missed files per department; district-only stays limited."""
    rows = {}
    for dept in sorted(departments):
        direct = sorted(c["id"] for c in calls if c["dept"] == dept and c["channel"] == "eproc2")
        revised = sorted(r["id"] for r in revisions if r["dept"] == dept and r["channel"] == "eproc2"
                         and r["call"] in direct)
        copies = sorted(r["id"] for r in revisions if r["dept"] == dept and r["channel"] != "eproc2")
        local = sorted(c["id"] for c in local_checks if c["dept"] == dept)
        files = sorted(m["file"] for m in missed if m["dept"] == dept)
        flags = [f for f, gap in (("missing-eproc2-call", not direct), ("missing-eproc2-revision", not revised),
                                  ("missing-local-check", not local)) if gap]
        status = "full" if direct and revised and local else "limited" if direct or copies or local else "no-evidence"
        rows[dept] = {"calls": direct, "revisions": revised, "district_copies": copies, "local_checks": local,
                      "missed_files": files, "flags": flags, "status": status}
    group = {s: sorted(d for d, r in rows.items() if r["status"] == s) for s in ("full", "limited", "no-evidence")}
    return {"rows": rows, **group, "phase_chain": bool(group["full"])}


def holdout_verify(plan, first_sample, records, credit):
    """B11-5 Verify one rural and one city record from drawn offices outside the first sample against frozen results."""
    drawn = {d["office"]: d["date"] for d in plan["draws"]}
    found = credit["found_by"]
    picks, missing = {}, []
    for kind in ("rural", "urban"):
        pool = sorted((drawn[r["office"]], r["id"], r) for r in records
                      if r["kind"] == kind and r["office"] in drawn and r["office"] not in first_sample)
        if not pool:
            missing.append({"kind": kind, "reason": "no-record-outside-first-sample"})
            continue
        day, _, record = pool[0]
        channels = found.get("%s|%s" % (record["pr"], record["package"]), [])
        picks[kind] = {"record": record["id"], "office": record["office"], "date": day, "found_by": channels,
                       "verified": bool(channels)}
    return {"picks": picks, "missing": missing}
