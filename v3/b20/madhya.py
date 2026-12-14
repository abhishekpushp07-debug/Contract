"""B20 group 3 (Madhya Pradesh): dated inventory, chainage limits, rural water bodies, district keys, schedule changes."""
import re
from datetime import datetime

from v3.b20.common import Rejected, comparison, digits, fold


def mp_inventory(sample, queries, directory, window):
    """B20.11 Each sampled department's outcome comes only from a dated query in the audit window, never the directory."""
    listed = {d["dept"] for d in directory}
    found = {}
    for q in sorted(queries, key=lambda q: (q["dept"], q["at"])):
        if q["window"] != window["id"] or not window["start"] <= q["at"][:10] <= window["end"]:
            continue
        found.setdefault(q["dept"], q)
    out = {}
    for dept in sorted(sample):
        q = found.get(dept)
        out[dept] = {"outcome": q["outcome"] if q else "no-window-query", "at": q and q["at"],
                     "rows": q.get("rows") if q else None, "error": q.get("error") if q else None,
                     "in_historic_directory": dept in listed}
    return {"window": window["id"], "departments": out,
            "dated": sorted(d for d, v in out.items() if v["at"]),
            "undated": sorted(d for d, v in out.items() if not v["at"])}


_CH = re.compile(r"(?:Ch\.?\s*)?(\d{1,4})\+(\d{3})")


def _chainage(token):
    m = _CH.fullmatch(token.strip())
    return {"source": token.strip(), "metres": int(m[1]) * 1000 + int(m[2])}


def road_limits(packages):
    """B20.12 Take both chainage limits from the package schedule, keeping source notation beside metre offsets."""
    out = {}
    for p in sorted(packages, key=lambda p: p["package"]):
        parts = [s for s in re.split(r"\s+to\s+", p["schedule_chainage"]) if s.strip()]
        if len(parts) != 2 or not all(_CH.fullmatch(s.strip()) for s in parts):
            raise Rejected("missing-end-chainage", package=p["package"], schedule=p["schedule_chainage"])
        start, end = (_chainage(s) for s in parts)
        if end["metres"] <= start["metres"]:
            raise Rejected("reversed-chainage", package=p["package"])
        in_title = [m[0] for m in _CH.finditer(p["title"])]
        out[p["package"]] = {"start": start, "end": end, "length_m": end["metres"] - start["metres"],
                             "title_limits": in_title, "title_partial": len(in_title) < 2}
    return out


_COMMITTEE = re.compile(r"(Village Water and Sanitation Committee|Gram Jal (?:evam|and) Swachhata Samiti),?\s+([A-Z]\w+)")


def rural_bodies(notices, bodies):
    """B20.13 The contracting body comes from the signing clause; a village committee is mapped to the beneficiary."""
    out = {}
    for n in sorted(notices, key=lambda n: n["id"]):
        f = " " + fold(n["signing_clause"]) + " "
        signers = sorted(b for b, pats in bodies.items() if any(f" {p} " in f for p in pats))
        committee = _COMMITTEE.search(n["heading"])
        out[n["id"]] = {"contracting_body": signers[0] if len(signers) == 1 else None,
                        "beneficiary": f"{committee[1]}, {committee[2]}" if committee else None,
                        "heading_first": n["heading"].split(" - ")[0]}
    return out


def notice_key(n):
    return "|".join(("MP", n["district"], n["body"], comparison(n["serial"])))


def mp_records(notices):
    """B20.14 Key MP notices by district, issuing body and the printed serial string; equal keys are copies."""
    records = {}
    for n in sorted(notices, key=lambda n: (n["district"], n["body"], n["serial"], n["host"])):
        k = notice_key(n)
        r = records.setdefault(k, {"district": n["district"], "body": n["body"], "department": n["department"],
                                   "serial": n["serial"], "title": n["title"], "hosts": []})
        if fold(r["title"]) != fold(n["title"]):
            raise Rejected("same-key-different-work", key=k)
        if n["host"] not in r["hosts"]:
            r["hosts"].append(n["host"])
    return {"records": records, "count": len(records)}


def _when(text):
    m = re.fullmatch(r"\s*(\d{1,2})-(\d{1,2})-(\d{4})\s+(\d{1,2}):(\d{2})\s*", digits(text))
    if not m:
        raise Rejected("unreadable-schedule-cell", text=text)
    d, mo, y, h, mi = (int(g) for g in m.groups())
    return datetime(y, mo, d, h, mi).strftime("%Y-%m-%dT%H:%M")


def apply_schedule(original, amendment):
    """B20.15 Compare cells by milestone label; change only amended milestones and carry every other one forward."""
    labels = {fold(k): k for k in original}
    schedule = {k: _when(v) for k, v in original.items()}
    changed, history = [], []
    for label, value in sorted(amendment["cells"].items()):
        k = labels.get(fold(label))
        if k is None:
            raise Rejected("unknown-milestone", label=label)
        new = _when(value)
        if new != schedule[k]:
            history.append({"milestone": k, "old": schedule[k], "new": new, "amendment": amendment["id"]})
            schedule[k] = new
            changed.append(k)
    return {"schedule": dict(sorted(schedule.items())), "changed": changed,
            "carried": sorted(k for k in schedule if k not in changed), "history": history}


def district_scope(notices, schedules, amendments):
    """B20-3 Apply each amendment only to the record whose district-scoped key it names; same names never merge."""
    recs = mp_records(notices)
    out = {}
    for k in sorted(recs["records"]):
        amend = amendments.get(k, {"id": None, "cells": {}})
        out[k] = apply_schedule(schedules[k], amend)
    unknown = sorted(set(amendments) - set(recs["records"]))
    if unknown:
        raise Rejected("amendment-without-record", keys=unknown)
    return {"count": recs["count"], "schedules": out,
            "departments": sorted({r["department"] for r in recs["records"].values()})}
