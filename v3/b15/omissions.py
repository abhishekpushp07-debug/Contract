"""B15 group 5 controls: hospital and agency sample, education strata, infrastructure buyers, districts and coverage."""
import re

from v3.b15.common import Rejected, day, fold, norm_host


def health_sample(units, evidence, board_links, rows):
    """B15.21 Each unit needs its own dated tender evidence; a parent board link is logged as a gap, not a route."""
    hrefs = {r["office"]: norm_host(r["href"]) for r in rows}
    sample, gaps = {}, []
    for unit in units:
        own = [e for e in evidence.get(unit, []) if e["issuer"] == unit and e.get("date")]
        if own:
            best = max(own, key=lambda e: (e["date"], e["ref"]))
            sample[unit] = {"state": "verified", "route": "own-tender", "ref": best["ref"], "date": best["date"]}
        else:
            reason = "parent-link-only" if unit in board_links else "no-own-tender-evidence"
            sample[unit] = {"state": "gap", "route": None, "reason": reason, "parent_link": board_links.get(unit)}
            gaps.append(unit)
    shared = {}
    for unit in units:
        peers = sorted(o for o, h in hrefs.items() if h == hrefs.get(unit))
        if len(peers) > 1:
            shared.setdefault(hrefs[unit], peers)
    return {"sample": sample, "gaps": gaps, "shared_domains": dict(sorted(shared.items()))}


def education_sample(strata, observations):
    """B15.22 One check row per sampled unit; only the unit's own publication verifies it, by stratum."""
    checks, by_stratum = [], {}
    for stratum, units in strata.items():
        for unit in units:
            own = [o for o in observations if o["unit"] == unit and fold(o["publisher"]) == fold(unit)]
            row = {"stratum": stratum, "unit": unit, "state": "verified" if own else "gap",
                   "ref": own[0]["ref"] if own else None, "date": own[0]["date"] if own else None}
            checks.append(row)
            by_stratum.setdefault(stratum, []).append(row["state"])
    summary = {s: "verified" if all(v == "verified" for v in states) else "gap" for s, states in by_stratum.items()}
    return {"checks": checks, "strata": summary, "complete": all(v == "verified" for v in summary.values())}


def infra_checks(required, checks, prefixes):
    """B15.23 Each infrastructure buyer needs its own dated, office-specific notice; borrowed evidence is a gap."""
    by_buyer = {c["buyer"]: c for c in checks}
    owner = {c["notice"]: c["issuer"] for c in checks if c["issuer"] == c["buyer"]}
    out = {}
    for buyer in required:
        c = by_buyer.get(buyer)
        if c is None:
            out[buyer] = {"state": "gap", "reasons": ["no-check"]}
            continue
        reasons = []
        if c["issuer"] != buyer:
            reasons.append("issuer-mismatch")
        if not c["notice"].startswith(prefixes[buyer]):
            reasons.append("reference-not-office-specific")
        if not c.get("date"):
            reasons.append("undated")
        if owner.get(c["notice"], buyer) != buyer:
            reasons.append("evidence-belongs-to:" + owner[c["notice"]])
        out[buyer] = ({"state": "verified", "notice": c["notice"], "date": c["date"]} if not reasons else
                      {"state": "gap", "reasons": reasons, "notice": c["notice"]})
    return {"buyers": out, "verified": sorted(b for b, v in out.items() if v["state"] == "verified"),
            "gaps": sorted(b for b, v in out.items() if v["state"] == "gap")}


_DISTRICT = (re.compile(r"^district magistrate \((.+)\)$"), re.compile(r"^(.+) district$"))


def _district_name(label):
    for rx in _DISTRICT:
        found = rx.match(fold(label))
        if found:
            return found.group(1)
    return None


def district_coverage(rows, offices, editions, as_of, first=("Central", "West")):
    """B15.24 Match directory district offices to the current Revenue list, Central and West first, then list absences."""
    valid = [e for e in editions if day(e["edition"]) <= day(as_of)]
    if not valid:
        raise Rejected("no-current-revenue-edition", as_of=as_of)
    current = max(valid, key=lambda e: e["edition"])
    revenue = {fold(d["name"]): d for d in current["districts"]}
    labels = {r["office"]: r["label"] for r in rows}
    matched, unmatched = {}, []
    for oid in offices:
        name = _district_name(labels[oid])
        hit = revenue.get(name) if name else None
        if hit:
            matched[hit["code"]] = {"office": oid, "label": labels[oid], "district": hit["name"]}
        else:
            unmatched.append(oid)
    priority = {}
    for name in first:
        d = revenue.get(fold(name))
        priority[name] = ({"code": d["code"], "office": matched[d["code"]]["office"], "state": "matched"}
                          if d and d["code"] in matched else {"code": d["code"] if d else None, "office": None,
                                                              "state": "absent" if d else "not-in-revenue"})
    absent = [{"code": d["code"], "name": d["name"], "coverage": "unresolved"}
              for d in current["districts"] if d["code"] not in matched]
    return {"edition": current["edition"], "districts": len(current["districts"]), "priority": priority,
            "matched": matched, "absent": absent, "unmatched_offices": unmatched}


def _classify(check):
    if check is None:
        return "unmapped", None
    if check.get("status") != 200:
        return "inaccessible", "http-%s" % check.get("status")
    if check["rows"] > 0:
        return "live", None
    if check.get("empty_notice"):
        return "verified-empty", None
    return "inaccessible", "unconfirmed-empty"


def coverage_report(roster, checks, juris):
    """B15.25 Group dated route checks by jurisdiction and buyer; exhaustive coverage needs a dated roster and no gaps."""
    by_buyer = {}
    for c in checks:
        by_buyer.setdefault(c["buyer"], []).append(c)
    groups, counts = {}, {"live": 0, "verified-empty": 0, "inaccessible": 0, "unmapped": 0}
    for b in roster["buyers"]:
        group = juris["buyers"].get(b["id"], {}).get("group", "unresolved")
        rows = by_buyer.get(b["id"]) or [None]
        for c in sorted(rows, key=lambda c: c["route"] if c else ""):
            state, reason = _classify(c)
            counts[state] += 1
            groups.setdefault(group, {}).setdefault(b["id"], []).append(
                {"route": c["route"] if c else None, "checked": c["checked"] if c else None, "state": state,
                 "reason": reason, "parent": b.get("parent")})
    blockers = []
    if not roster.get("portal_roster_date"):
        blockers.append("no-dated-portal-roster")
    if counts["inaccessible"]:
        blockers.append("inaccessible-sources")
    if counts["unmapped"]:
        blockers.append("unmapped-buyers")
    return {"roster_date": roster.get("portal_roster_date"), "groups": groups, "counts": counts,
            "exhaustive": not blockers, "blockers": blockers}


def parent_rollup(report):
    """B15-5 Roll children under parents without letting a live parent hide a child's omission."""
    flat = {b: rows for g in report["groups"].values() for b, rows in g.items()}
    out = {}
    for buyer, rows in sorted(flat.items()):
        parent = rows[0]["parent"]
        if parent:
            continue
        children = {c: [r["state"] for r in crow] for c, crow in sorted(flat.items()) if crow[0]["parent"] == buyer}
        own = [r["state"] for r in rows]
        bad = sorted(c for c, states in children.items() if any(s in ("unmapped", "inaccessible") for s in states))
        out[buyer] = {"own": own, "children": children, "omissions": bad,
                      "state": "partial" if bad or any(s in ("unmapped", "inaccessible") for s in own) else "covered"}
    return out
