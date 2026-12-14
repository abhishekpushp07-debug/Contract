"""B29 group 5 controls: weekly office diff, recovery edition, regional recovery, revalidation, register reconciliation."""
from rights import evaluate  # reuse the dated, per-action permission engine for regional copies
from v3.b01.local import load_jurisdictions  # reuse the B01 28-state and eight-UT edition check
from v3.b29.capture import event_support
from v3.b29.common import Rejected, digest

MIN_UNSEEN = 3


# B29.21 -----------------------------------------------------------------------------------------------
def weekly_diff(prev, curr):
    """B29.21 Compare weeks by stable office ID; route, retirement and delegation changes are flagged apart."""
    before, after = prev["offices"], curr["offices"]
    routes, retired, delegation = [], [], []
    for oid in sorted(set(before) & set(after)):
        a, b = before[oid], after[oid]
        if a["route"] != b["route"]:
            routes.append({"office": oid, "from": a["route"], "to": b["route"], "investigation": "open"})
        if b["retired"] and not a["retired"]:
            retired.append({"office": oid, "on": b["retired"]})
        if a["delegated_to"] != b["delegated_to"]:
            delegation.append({"office": oid, "from": a["delegated_to"], "to": b["delegated_to"]})
    return {"weeks": [prev["week"], curr["week"]], "buyers": len(set(before) | set(after)),
            "first_seen": sorted(set(after) - set(before)), "missing_unexplained": sorted(set(before) - set(after)),
            "retired": retired, "delegation_changes": delegation, "route_investigations": routes}


# B29.22 -----------------------------------------------------------------------------------------------
def recovery_edition(audit, recovered, edition):
    """B29.22 Recovered notices go to a separate dated edition, keep actual first-seen times and stay late."""
    base = digest(audit)
    rows, already = [], []
    for rec in sorted(recovered, key=lambda r: r["bid"]):
        if rec["bid"] in audit["found"]:
            already.append(rec["bid"])
            continue
        if rec["first_seen"] <= audit["frozen_at"]:
            raise Rejected("first-seen-before-freeze", bid=rec["bid"], audit=audit["audit"])
        rows.append({"bid": rec["bid"], "first_seen": rec["first_seen"], "deadline": rec["deadline"],
                     "route": rec["route"], "status": "late",
                     "deadline_status": "after-deadline" if rec["first_seen"] >= rec["deadline"] else "before-deadline"})
    return {"edition": edition, "base_audit": audit["audit"], "base_digest": base, "audit_found": len(audit["found"]),
            "rows": rows, "incremental": len(rows),
            "timely_gain": sum(r["deadline_status"] == "before-deadline" for r in rows),
            "after_deadline": [r["bid"] for r in rows if r["deadline_status"] == "after-deadline"],
            "already_in_audit": already}


# B29.23 -----------------------------------------------------------------------------------------------
def regional_recovery(publisher, outage, copies, terms, at):
    """B29.23 Replay permitted regional copies offline per district; provenance stays and the gap stays open."""
    affected = sorted(outage["districts"]) if outage else []
    report = evaluate({"snapshots": terms, "resources": [dict(c["resource"]) for c in copies],
                       "requests": [{"id": "%s-%s" % (c["copy"], a), "resource": c["resource"]["id"], "action": a,
                                     "at": at} for c in copies for a in ("link", "metadata")]})
    decided = {d["id"]: d["status"] for d in report["decisions"]}
    districts = {}
    for d in publisher["districts"]:
        if d not in affected:
            districts[d] = {"primary": "available"}
            continue
        mine = [c for c in copies if c["district"] == d]
        ok = [c for c in mine if all(decided["%s-%s" % (c["copy"], a)] == "allow" for a in ("link", "metadata"))]
        row = {"primary": "unavailable", "outage": outage["id"], "since": outage["since"], "gap": "open"}
        if ok:
            c = ok[0]
            row["equivalent"] = {"copy": c["copy"], "origin": c["origin"], "provenance": "regional-copy",
                                 "captured_at": c["captured_at"]}
        else:
            row["equivalent"] = None
            row["reason"] = "no-permitted-equivalent" if mine else "no-regional-copy"
        districts[d] = row
    return {"publisher": publisher["id"], "districts": districts, "open_gaps": affected,
            "traffic": {"publisher_requests": 0, "copies_replayed": sum(1 for d in affected
                                                                        if districts[d].get("equivalent"))}}


# B29.24 -----------------------------------------------------------------------------------------------
def revalidate(defects, windows, samples):
    """B29.24 A repair closes only on enough unseen identifiers from a fresh, independently chosen window."""
    out = {}
    for defect in defects:
        win = windows[defect["id"]]
        rows = samples.get(defect["id"], [])
        known = [r["bid"] for r in rows if r["bid"] in defect["known_ids"]]
        eligible = [r for r in rows if r["bid"] not in defect["known_ids"] and win["start"] <= r["published"] <= win["end"]]
        missed = [r["bid"] for r in eligible if not r["captured"]]
        if win["start"] <= defect["repaired_at"]:
            status, reason = "open", "window-not-fresh"
        elif win["selected_by"] == defect["repaired_by"]:
            status, reason = "open", "window-not-independent"
        elif len(eligible) < MIN_UNSEEN:
            status, reason = "open", "no-unseen-identifiers" if not eligible else "too-few-unseen-identifiers"
        elif missed:
            status, reason = "open", "unseen-miss"
        else:
            status, reason = "closed", "fresh-window-clean"
        out[defect["id"]] = {"status": status, "reason": reason, "eligible": [r["bid"] for r in eligible],
                             "excluded_known": known, "missed": missed}
    return dict(sorted(out.items()))


# B29.25 -----------------------------------------------------------------------------------------------
def reconcile_registers(edition, registers, central, as_of, next_check, signer_role):
    """B29.25 Every jurisdiction keeps a row; unknown denominators withhold any all-departments percentage."""
    checked = load_jurisdictions(edition)
    codes = sorted(r["code"] for r in edition["rows"]) + [central]
    names = dict((r["code"], r["name"]) for r in edition["rows"])
    names[central] = "Central institutions"
    rows, gaps, unknown = [], [], []
    for code in codes:
        reg = registers.get(code)
        confirmed = reg["confirmed_buyers"] if reg else None
        verified = reg["verified_routes"] if reg else 0
        row = {"code": code, "name": names[code], "confirmed_buyers": confirmed, "verified_routes": verified,
               "rate": None if confirmed is None else "%d of %d" % (verified, confirmed)}
        rows.append(row)
        if confirmed is None:
            unknown.append(code)
            gaps.append({"code": code, "gap": "unknown-denominator" if reg else "missing-register",
                         "next_check": next_check})
        elif verified < confirmed:
            gaps.append({"code": code, "gap": "unverified-routes:%d" % (confirmed - verified), "next_check": next_check})
    if unknown:
        overall = {"percentage": None, "reason": "unknown-denominator", "codes": unknown,
                   "verified_routes": sum(r["verified_routes"] for r in rows),
                   "known_procurers_at_least": sum(r["confirmed_buyers"] or 0 for r in rows)}
    else:
        total = sum(r["confirmed_buyers"] for r in rows)
        done = sum(r["verified_routes"] for r in rows)
        overall = {"percentage": "%.1f" % (100.0 * done / total), "reason": None, "codes": [],
                   "verified_routes": done, "known_procurers_at_least": total}
    log = {"as_of": as_of, "entries": gaps}
    return {"rows": rows, "row_count": len(rows), "counts": checked["counts"], "overall": overall,
            "gap_log": dict(log, signature={"role": signer_role, "digest": digest(log)})}


# B29-5 ------------------------------------------------------------------------------------------------
def group_check(fx, publisher, at, as_of, next_check):
    """B29-5 Coverage stays limited while any active body lacks a verified route or a route gap is open."""
    support = event_support(fx["buyers"], fx["routes"], fx["evidence"])
    week = weekly_diff(fx["prev"], fx["curr"])
    edition = recovery_edition(fx["audit"], fx["recovered"], "SYN-REC-2026-11")
    regional = regional_recovery(publisher, fx["outage"], fx["copies"], fx["terms"], at)
    defects = revalidate(fx["defects"], fx["windows"], fx["samples"])
    rec = reconcile_registers(fx["edition"], fx["registers"], "CENTRAL", as_of, next_check, "SYN reviewer role")
    reasons = {"no_verified_route": sorted(b for b, v in support.items() if v["status"] == "red"),
               "revision_unverified": sorted(b for b, v in support.items() if v["status"] == "amber"),
               "route_investigation": [r["office"] for r in week["route_investigations"]],
               "publisher_gap": regional["open_gaps"],
               "defect_open": sorted(k for k, v in defects.items() if v["status"] == "open"),
               "register_unverified": [e["code"] for e in rec["gap_log"]["entries"] if e["gap"].startswith("unverified")],
               "unknown_denominator": rec["overall"]["codes"]}
    open_reasons = {k: v for k, v in reasons.items() if v}
    return {"coverage": "limited" if open_reasons else "full-offline", "reasons": open_reasons,
            "percentage": rec["overall"]["percentage"], "recovered_late": [r["bid"] for r in edition["rows"]],
            "rows": rec["row_count"]}
