"""B25 group 1 (Karnataka): KPPP versus legacy routes, KPPP joins, depot buyers, civic reposts, extensions."""
from v3.b25.common import IST, Rejected, at, comparison, party, ref_key

SYSTEMS = ("KPPP", "state-eproc", "department-system", "legacy-eproc")
SHELL_KINDS = ("landing-page", "app-shell")


def route_matrix(routes, records, window):
    """B25.01 Credit a current route only with a dated in-window invitation; shells and archives never count."""
    by_route = {}
    for route in routes:
        if route["system"] not in SYSTEMS:
            raise Rejected("unknown-system", route=route["route"], system=route["system"])
        if (route["system"] == "legacy-eproc") != (route["period"] == "legacy"):
            raise Rejected("period-system-mismatch", route=route["route"])
        by_route[route["route"]] = route
    found = {}
    for rec in records:
        if rec["route"] not in by_route:
            raise Rejected("unknown-route", route=rec["route"])
        found.setdefault(rec["route"], []).append(rec)
    rows = []
    for rid in sorted(by_route):
        route, recs = by_route[rid], found.get(rid, [])
        kinds = sorted({r["kind"] for r in recs})
        if route["period"] == "legacy":
            archive = [r for r in recs if r["kind"] == "archive-index"]
            credit = "legacy-only" if archive else "none"
            evidence = archive[0]["through"] if archive else None
            reason = None if archive else "no-archive-index"
        else:
            dated = sorted(r["tender_id"] for r in recs if r["kind"] == "invitation" and r.get("tender_id")
                           and r.get("published_on") and window["start"] <= r["published_on"] <= window["end"])
            credit, evidence = ("current", dated[0]) if dated else ("none", None)
            if dated:
                reason = None
            elif any(k in SHELL_KINDS for k in kinds):
                reason = "application-shell-only"
            elif "invitation" in kinds:
                reason = "no-dated-invitation-in-window"
            else:
                reason = "no-record"
        rows.append({"route": rid, "department": route["department"], "system": route["system"],
                     "period": route["period"], "credit": credit, "evidence": evidence, "reason": reason})
    current = sorted({r["department"] for r in rows if r["credit"] == "current"})
    legacy = sorted({r["department"] for r in rows if r["credit"] == "legacy-only"} - set(current))
    return {"window": dict(window), "rows": rows, "current_coverage": current, "legacy_only": legacy}


def _local_close(stamp, tender):
    value = at(stamp)
    if value.utcoffset() != IST:
        raise Rejected("non-local-close", tender=tender, stamp=stamp)
    return value


def kppp_match(extract, invitations):
    """B25.02 Join permitted KPPP rows to invitations by tender ID; buyer, literal package and local close must agree."""
    lines = {}
    for line in invitations:
        if line["tender_id"] in lines:
            raise Rejected("duplicate-invitation", tender=line["tender_id"])
        lines[line["tender_id"]] = line
    rows = []
    for row in extract:
        tid = row["tender_id"]
        if row.get("permitted") is not True:
            raise Rejected("extract-not-permitted", tender=tid)
        line = lines.get(tid)
        if line is None:
            rows.append({"tender_id": tid, "status": "no-invitation", "mismatch": []})
            continue
        mismatch = []
        if row["buyer"] != line["buyer"]:
            mismatch.append("buyer")
        if comparison(row["package"]) != comparison(line["package"]):
            mismatch.append("package")
        if _local_close(row["closes"], tid) != _local_close(line["closes"], tid):
            mismatch.append("closes")
        rows.append({"tender_id": tid, "buyer": line["buyer"], "package": row["package"],
                     "invitation_package": line["package"], "closes": line["closes"],
                     "status": "matched" if not mismatch else "mismatch", "mismatch": mismatch})
    return {"rows": rows, "matched": [r["tender_id"] for r in rows if r["status"] == "matched"]}


def depot_contract(notice, register):
    """B25.03 The depot notice's contracting party is the buyer; the utility and depot are recorded roles only."""
    buyer = party(notice.get("contracting_party"), register, "contracting-party")
    utility = party(notice["utility"], register, "utility") if notice.get("utility") else None
    return {"notice": notice["id"], "buyer": buyer["id"], "buyer_kind": buyer["kind"],
            "roles": {"depot": notice.get("depot"), "utility": utility["id"] if utility else None}}


def civic_index(entries):
    """B25.04 Key civic notices by issuer, local reference and year; verified district copies attach, never count."""
    originals, copies, held = {}, {}, []
    for e in entries:
        if e["kind"] == "original":
            k = (e["issuer"], ref_key(e["local_ref"]), e["year"])
            if k in originals:
                raise Rejected("duplicate-original", notice=e["id"])
            originals[k] = e
            copies[k] = []
    for e in entries:
        if e["kind"] != "copy":
            continue
        k = (e["issuer"], ref_key(e["local_ref"]), e["year"])
        if e.get("verified") is not True:
            held.append({"notice": e["id"], "reason": "unverified-copy"})
        elif k not in originals:
            held.append({"notice": e["id"], "reason": "no-bengaluru-original"})
        else:
            copies[k].append({"notice": e["id"], "board": e["board"], "headline": e["headline"]})
    rows = [{"issuer": k[0], "local_ref": originals[k]["local_ref"], "year": k[2], "original": originals[k]["id"],
             "copies": sorted(c["board"] for c in copies[k])} for k in sorted(originals)]
    counts = {}
    for row in rows:
        counts[row["issuer"]] = counts.get(row["issuer"], 0) + 1
    return {"notices": rows, "counts": counts, "held": held}


def extension_status(tenders, proposals, system="KPPP"):
    """B25.05 Apply an extension only from a verified issuer revision on KPPP; archive-only finds stay unconfirmed."""
    out = {t["tender_id"]: {"deadline": t["closes"], "applied": [], "pending": []} for t in tenders}
    for p in sorted(proposals, key=lambda p: p["id"]):
        slot = out.get(p["tender_id"])
        if slot is None:
            raise Rejected("not-current-tender", proposal=p["id"], tender=p["tender_id"])
        if p["found_on"] != system:
            reason = "legacy-archive-only" if p["found_on"] == "legacy-archive" else "not-issuing-system"
        elif not p.get("issuer_revision") or p.get("verified") is not True:
            reason = "unverified-revision"
        else:
            reason = None
        if reason:
            slot["pending"].append({"proposal": p["id"], "proposed": p["new_close"], "reason": reason})
        else:
            at(p["new_close"])
            slot["deadline"] = p["new_close"]
            slot["applied"].append(p["issuer_revision"])
    for slot in out.values():
        open_items = [x for x in slot["pending"] if x["proposed"] != slot["deadline"]]
        slot["status"] = "unconfirmed" if open_items else "confirmed"
    return out
