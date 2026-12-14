"""B24 group 1 (Jharkhand): query receipts, invitation sites, agency roster, archive sampling and amendment access."""
from v3.b24.common import ONE_DAY, Rejected, day, digest, fy_quarter, ref_key, scoped_key


# ---------------------------------------------------------------- B24.01
def record_query(query):
    """B24.01 Key one successful listing query by office ID and inspected dates; keep its matched references."""
    if query["outcome"] != "rows" or not query["matched"]:
        raise Rejected("query-not-successful", office=query["office_id"], outcome=query["outcome"])
    if day(query["end"]) < day(query["start"]):
        raise Rejected("query-period-inverted", office=query["office_id"])
    return {"key": scoped_key("B24-JHQ", query["office_id"], query["start"], query["end"]),
            "office_id": query["office_id"], "start": query["start"], "end": query["end"],
            "matched": sorted(ref_key(r) for r in query["matched"]), "route": query["route"],
            "window": query["window"], "observed_at": query["observed_at"]}


def verify_claim(receipts, claim):
    """B24.01 A notice is verified only for the dates and office that a matching successful query inspected."""
    ref, start, end = ref_key(claim["ref"]), day(claim["start"]), day(claim["end"])
    spans = sorted((day(r["start"]), day(r["end"]), r["key"]) for r in receipts
                   if r["office_id"] == claim["office_id"] and ref in r["matched"])
    verified, gaps, used, cursor = [], [], [], start
    for lo, hi, key in spans:
        if hi < cursor or lo > end:
            continue
        if lo > cursor:
            gaps.append([cursor.isoformat(), (lo - ONE_DAY).isoformat()])
        top = min(hi, end)
        verified.append([max(lo, cursor).isoformat(), top.isoformat()])
        used.append(key)
        cursor = top + ONE_DAY
        if cursor > end:
            break
    if cursor <= end:
        gaps.append([cursor.isoformat(), end.isoformat()])
    status = "verified" if not gaps else ("partial" if verified else "unverified")
    return {"office_id": claim["office_id"], "ref": ref, "claimed": [claim["start"], claim["end"]],
            "verified": verified, "unverified": gaps, "receipts": used, "status": status}


# ---------------------------------------------------------------- B24.02
def read_construction(doc):
    """B24.02 Sites come from the schedule's district field; the division's postal address only from the signature."""
    rows = []
    for number, row in enumerate(doc["schedule"], 1):
        district = (row.get("district") or "").strip()
        if not district:
            raise Rejected("site-district-missing", ref=doc["ref"], row=number)
        rows.append({"row": number, "item": row["item"], "district": district, "block": row.get("block", "")})
    sig = doc["signature"]
    if not sig.get("division") or not sig.get("postal_district"):
        raise Rejected("signature-incomplete", ref=doc["ref"])
    return {"ref": ref_key(doc["ref"]), "sites": sorted({r["district"] for r in rows}), "schedule": rows,
            "schedule_digest": digest(rows),
            "contracting_division": {"name": sig["division"], "postal_address": sig["postal_address"],
                                     "postal_district": sig["postal_district"]}}


# ---------------------------------------------------------------- B24.03
def controller_of(body_id, parents):
    """B24.03 Walk parent records until one states a controlling authority; None when the chain is unverified."""
    seen = set()
    current = body_id
    while current in parents and current not in seen:
        seen.add(current)
        record = parents[current]
        if record.get("controller"):
            return record["controller"]
        current = record.get("parent_id")
    return None


def build_roster(candidates, parents, state="JH", sectors=("mineral", "rural")):
    """B24.03 Admit a mineral or rural body only when its parent chain shows control by this state."""
    roster, excluded, unverified = [], [], []
    for body in sorted(candidates, key=lambda b: b["id"]):
        controller = controller_of(body.get("parent_id"), parents)
        if controller is None:
            unverified.append({"id": body["id"], "reason": "parent-record-missing"})
        elif controller != "state:" + state:
            excluded.append({"id": body["id"], "controller": controller, "address_state": body["address_state"],
                             "reason": "not-state-controlled"})
        elif body["sector"] not in sectors:
            excluded.append({"id": body["id"], "controller": controller, "address_state": body["address_state"],
                             "reason": "out-of-sector"})
        else:
            roster.append({"id": body["id"], "sector": body["sector"], "parent_id": body["parent_id"],
                           "controller": controller})
    return {"state": state, "roster": roster, "count": len(roster), "excluded": excluded, "unverified": unverified}


# ---------------------------------------------------------------- B24.04
def sample_register(entries):
    """B24.04 Group sampled district notices by original publication quarter; archive discovery is kept apart."""
    notices = {}
    for entry in entries:
        if not entry.get("published_on"):
            raise Rejected("publication-date-missing", ref=entry["ref"])
        key = (entry["district"], ref_key(entry["ref"]))
        found = notices.setdefault(key, {"ref": key[1], "district": key[0], "published_on": entry["published_on"],
                                         "sources": [], "discovered": []})
        if found["published_on"] != entry["published_on"]:
            raise Rejected("publication-date-conflict", ref=key[1])
        found["sources"] = sorted(set(found["sources"]) | {entry["source"]})
        found["discovered"] = sorted(set(found["discovered"]) | {entry["discovered_on"]})
    periods, late = {}, []
    for notice in sorted(notices.values(), key=lambda n: (n["published_on"], n["ref"])):
        quarter = fy_quarter(day(notice["published_on"]))
        periods.setdefault(quarter, []).append(notice["ref"])
        first_found = fy_quarter(day(notice["discovered"][0]))
        if notice["sources"] == ["archive"] and first_found != quarter:
            late.append({"ref": notice["ref"], "district": notice["district"], "published_in": quarter,
                         "found_in": first_found})
    return {"periods": {q: {"count": len(refs), "refs": refs} for q, refs in sorted(periods.items())},
            "late_found": late, "total": len(notices)}


# ---------------------------------------------------------------- B24.05
def list_check(listing, ref):
    """B24.05 A list check records only whether an invitation link was listed and opened; nothing about changes."""
    hit = [row for row in listing["rows"] if ref_key(row["ref"]) == ref_key(ref)]
    return {"kind": "list-check", "route": listing["route"], "ref": ref_key(ref), "observed_at": listing["observed_at"],
            "status": "listed" if hit and hit[0]["link_status"] == 200 else "not-listed"}


def trace_amendment(known, response):
    """B24.05 Follow a known change link; only a change page citing the original ID resolves availability."""
    record = {"kind": "amendment-access", "change": known["id"], "original": ref_key(known["original"]),
              "url": known["url"], "observed_at": response["observed_at"], "http": response["status"]}
    page = response.get("page") or {}
    if response["status"] != 200:
        record.update(status="unresolved", reason="change-link-failed")
    elif page.get("kind") != "change":
        record.update(status="unresolved", reason="change-link-returned-%s" % page.get("kind", "nothing"))
    elif ref_key(page["cites"]) != record["original"]:
        record.update(status="unresolved", reason="change-cites-another-original")
    else:
        record.update(status="traced", reason="change-cites-original", change_no=page["number"],
                      issued_on=page["issued_on"])
    return record


def amendment_availability(list_checks, traces):
    """B24.05 Amendment availability is decided by traces alone; list checks are reported beside it."""
    status = {}
    for trace in sorted(traces, key=lambda t: t["change"]):
        if status.get(trace["original"]) != "available":
            status[trace["original"]] = "available" if trace["status"] == "traced" else "unresolved"
    return {"invitation_links": {c["ref"]: c["status"] for c in list_checks}, "amendments": status,
            "evidence": {"list": [digest(c) for c in list_checks], "amendment": [digest(t) for t in traces]}}


# ---------------------------------------------------------------- B24-1
def group_check(queries, candidates, parents, notices, state="JH"):
    """B24-1 Count state agency notices by the parent-verified roster; an address never makes a body a state agency."""
    receipts = [record_query(q) for q in queries]
    roster = build_roster(candidates, parents, state)
    members = {b["id"] for b in roster["roster"]}
    outside = {b["id"] for b in roster["excluded"]}
    levels, state_rows = {}, []
    for notice in notices:
        invitation = read_construction(notice["document"])
        buyer = notice["buyer_id"]
        level = "state" if buyer in members else ("outside-state-roster" if buyer in outside else "unverified")
        levels[invitation["ref"]] = {"buyer": buyer, "level": level,
                                     "division_district": invitation["contracting_division"]["postal_district"],
                                     "sites": invitation["sites"]}
        if level == "state":
            state_rows.append(dict(notice["register_entry"]))
    return {"receipts": [r["key"] for r in receipts], "roster": sorted(members), "excluded": sorted(outside),
            "levels": levels, "state_sample": sample_register(state_rows)["periods"]}
