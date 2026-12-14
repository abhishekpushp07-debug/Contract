"""B12 group 2 controls: AP eProcurement route access, listing bounds, station index, schedule labels, listing rows."""
import re
from copy import deepcopy
from datetime import datetime

from rights import evaluate  # reuse the dated, per-action permission engine for the usage terms

from v3.b12.common import IST, Rejected, at as clock, minutes, stamp

ROW = re.compile(r'<tr data-tender="([^"]+)" data-station="([^"]*)">')
PASSWORD = re.compile(r'<input[^>]*type="password"', re.I)


def _usage(response, terms, when):
    resource = [{"id": response["id"], "url": response["url"], "owner": "AP-EPROC", "class": "notice", "public": True}]
    ask = [{"id": response["id"], "resource": response["id"], "action": "extract", "at": when}]
    d = evaluate(dict(terms, resources=resource, requests=ask))["decisions"][0]
    return {"status": d["status"], "reason": d["reason"], "snapshot": d["snapshot"], "rules": d["rules"]}


def route_check(response, terms, when):
    """B12.06 Record what the route returned and, separately, what the usage terms allow; a login form is unverified."""
    body = response["body"]
    rows = [{"portal_id": i, "station": s} for i, s in ROW.findall(body)]
    if PASSWORD.search(body):
        access, state, rows = "login-handoff", "unverified", []
    elif response["status"] != 200:
        access, state, rows = "http-%d" % response["status"], "unverified", []
    elif rows:
        access, state = "public-listing", "verified-listing"
    else:
        access, state = "empty-listing", "unverified"
    return {"route": response["url"], "observed_at": response["observed_at"], "access": access, "state": state,
            "rows": rows, "usage": _usage(response, terms, when)}


def compare_bounds(captures, independent, window=60):
    """B12.07 Compare first and last listed IDs per category with an independent list from the same window."""
    out = {}
    for cap in captures:
        ref = independent.get(cap["category"])
        if ref is None:
            raise Rejected("no-independent-list", category=cap["category"])
        gap = abs(minutes(clock(cap["observed_at"]), clock(ref["observed_at"])))
        if gap > window:
            raise Rejected("outside-window", category=cap["category"], gap=gap)
        first, last = cap["ids"][0], cap["ids"][-1]
        differs = [end for end, mine, theirs in (("first", first, ref["first"]), ("last", last, ref["last"]))
                   if mine != theirs]
        state = "bounds-agree" if not differs else ("both-differ" if len(differs) == 2 else differs[0] + "-differs")
        out[cap["category"]] = {"controls": dict(cap["controls"]), "enabled": sorted(cap["enabled"]),
                                "first": first, "last": last, "listed": len(cap["ids"]),
                                "independent": {"first": ref["first"], "last": ref["last"], "source": ref["source"]},
                                "gap_minutes": gap, "state": state,
                                "absent_bounds": sorted(ref[e] for e in differs if ref[e] not in cap["ids"])}
    return {"categories": out, "complete": sorted(k for k, v in out.items() if v["state"] == "bounds-agree"),
            "incomplete": sorted(k for k, v in out.items() if v["state"] != "bounds-agree")}


def index_notices(rows, sources):
    """B12.08 Index each portal ID with its station, work reference and fiscal year; a shared label never merges IDs."""
    index = {}
    for row in rows:
        pid = row["portal_id"]
        identity = "|".join((row["label"].split("/")[0], row["station"], row["work_ref"], row["fy"], pid))
        if pid in index:
            if index[pid]["identity"] != identity:
                raise Rejected("portal-id-conflict", portal_id=pid)
            continue
        src = sources.get(pid)
        diff = sorted(f for f in ("station", "work_ref", "fy") if src and src[f] != row[f])
        index[pid] = {"parent": row["label"].split("/")[0], "label": row["label"], "station": row["station"],
                      "work_ref": row["work_ref"], "fy": row["fy"], "title": row["title"], "identity": identity,
                      "source_check": "no-source" if src is None else ("agrees" if not diff else "differs:" + ",".join(diff))}
    parents = {}
    for pid, entry in sorted(index.items()):
        parents.setdefault(entry["parent"], []).append(pid)
    return {"index": index, "parents": parents}


LABELS = {"document download start date": "download_start", "document download end date": "download_end",
          "bid submission closing date": "bid_close", "physical submission last date": "physical_receipt",
          "technical bid opening date": "technical_open", "price bid opening date": "price_open"}


def _local(value):
    try:
        return stamp(datetime.strptime(value.strip(), "%d/%m/%Y %I:%M %p").replace(tzinfo=IST))
    except ValueError:
        return None


def read_schedule(rows):
    """B12.09 Map each schedule label to its own local timestamp; the bid close comes only from its labelled row."""
    fields, unmapped = {}, []
    for label, value in rows:
        name = LABELS.get(" ".join(label.casefold().split()))
        if name is None:
            unmapped.append(label)
            continue
        entry = {"label": label, "raw": value, "at": _local(value)}
        if name in fields and fields[name]["raw"] != value:
            raise Rejected("conflicting-label", field=name)
        fields[name] = entry
    close = fields.get("bid_close", {}).get("at")
    return {"fields": fields, "bid_close": close, "close_state": "labelled" if close else "close-unknown",
            "unmapped": unmapped}


def parse_listing(rows, linked):
    """B12.10 Parse each listing row on its own; a blank station cell is filled only from that row's linked evidence."""
    out, unresolved = {}, []
    for row in rows:
        cell = row["station"].strip()
        doc = linked.get(row["portal_id"])
        if cell:
            station, basis = cell, "cell"
        elif doc and doc.get("station"):
            station, basis = doc["station"], "linked:" + doc["doc"]
        else:
            station, basis = None, "unresolved"
            unresolved.append(row["portal_id"])
        out[row["portal_id"]] = {"station": station, "basis": basis, "detail": row["detail"],
                                 "amendment": row["amendment"]}
    return {"rows": out, "unresolved": unresolved,
            "links": sum(bool(r["detail"]) + bool(r["amendment"]) for r in out.values())}


def collect(index, response, terms, when):
    """B12-2 Merge listing rows only from a verified public listing; a login handoff adds a gap and no fresh rows."""
    check = route_check(response, terms, when)
    out = deepcopy(index)
    fresh, gaps = [], list(out.get("_gaps", []))
    if check["state"] == "verified-listing" and check["usage"]["status"] == "allow":
        for row in check["rows"]:
            if row["portal_id"] not in out["rows"]:
                out["rows"][row["portal_id"]] = {"station": row["station"] or None, "first_seen": check["observed_at"]}
                fresh.append(row["portal_id"])
    else:
        gap = {"route": check["route"], "at": check["observed_at"], "reason": check["access"]
               if check["state"] != "verified-listing" else "usage-" + check["usage"]["reason"]}
        if gap not in gaps:
            gaps.append(gap)
    out["_gaps"] = gaps
    return {"index": out, "fresh": fresh, "check": check}
