"""B23 group 5 (regional): language variants, state-owned corporations, local samples, overlaps, missing buyers."""
import re
from decimal import Decimal

from v3.b23 import parties
from v3.b23.common import Rejected, fold_digits, ref_key
from v3.b23.dnhdd import place

JURISDICTIONS = ("RJ", "GJ", "MH", "DNHDD")
GAP_REASONS = ("no-local-body-publishes", "host-unreachable-in-window", "rights-not-granted")


def reference_variants(entries):
    """B23.21 Keep raw Gujarati/Marathi strings; link only on equal buyer, digit-folded reference and package."""
    variants, groups = [], {}
    for e in entries:
        package = "".join(re.findall(r"\d", fold_digits(e["package_raw"])))
        row = {"id": e["id"], "lang": e["lang"], "buyer": e["buyer"], "raw_ref": e["raw_ref"],
               "ref_key": ref_key(e["raw_ref"]), "raw_package": e["package_raw"], "package_key": package}
        variants.append(row)
        groups.setdefault((row["buyer"], row["ref_key"]), {}).setdefault(package, []).append(row["id"])
    links, held = [], []
    for (buyer, ref), packages in sorted(groups.items()):
        if len(packages) > 1:
            held.append({"buyer": buyer, "ref": ref, "reason": "package-differs",
                         "ids": sorted(i for ids in packages.values() for i in ids)})
            continue
        ids = sorted(next(iter(packages.values())))
        if len(ids) > 1:
            links.append({"buyer": buyer, "ref": ref, "package": next(iter(packages)), "ids": ids})
    return {"variants": variants, "links": links, "held": held}


def contracting_buyer(terms, registry):
    """B23.22 Corporation from the signed purchase terms; state ownership is a parent link, not the buyer."""
    found = parties.resolve(terms, registry, "purchase_terms")
    return {"doc": terms["id"], "buyer": found["buyer"], "buyer_kind": found["buyer_kind"], "owners": found["owners"],
            "letterhead_mentions": found["mentions"].get("letterhead", [])}


def jurisdiction(name, aliases):
    """B23 Jurisdiction code for a name; legacy territory names fold into the merged UT so it counts once."""
    code = aliases.get(place(name))
    if code is None:
        raise Rejected("unknown-jurisdiction", name=name)
    return code


def local_samples(samples, gaps, aliases):
    """B23.23 Each jurisdiction needs a dated local sample or a coded, evidenced reason for its absence."""
    rows = {j: {"samples": [], "gap": None} for j in JURISDICTIONS}
    for s in samples:
        if not s.get("dated"):
            raise Rejected("undated-sample", sample=s["sample_id"])
        rows[jurisdiction(s["jurisdiction"], aliases)]["samples"].append("%s@%s" % (s["sample_id"], s["dated"]))
    for g in gaps:
        rows[jurisdiction(g["jurisdiction"], aliases)]["gap"] = {"reason": g.get("reason") or None,
                                                                 "evidence": g.get("evidence") or None}
    violations = []
    for code, row in rows.items():
        row["samples"].sort()
        gap = row["gap"]
        if row["samples"]:
            row["status"] = "sampled"
        elif gap and gap["reason"] in GAP_REASONS and gap["evidence"]:
            row["status"] = "explained-absence"
        else:
            row["status"] = "absent-without-reason"
            violations.append(code)
    return {"jurisdictions": rows, "count": len(rows), "violations": violations, "complete": not violations}


def _km(value):
    return Decimal(str(value))


def package_overlaps(packages):
    """B23.24 Same package and endpoints are duplicates; distinct packages sharing chainage are overlaps."""
    procurements = {}
    for p in packages:
        key = (p["road"], p["package_id"])
        span = (_km(p["start_km"]), _km(p["end_km"]))
        row = procurements.setdefault(key, {"road": p["road"], "package": p["package_id"], "span": span,
                                            "sources": []})
        if row["span"] != span:
            raise Rejected("package-boundary-conflict", road=p["road"], package=p["package_id"])
        row["sources"] = sorted(set(row["sources"]) | {p["source"]})
    keys = sorted(procurements)
    overlaps = []
    for i, a in enumerate(keys):
        for b in keys[i + 1:]:
            pa, pb = procurements[a], procurements[b]
            if pa["road"] != pb["road"]:
                continue
            low, high = max(pa["span"][0], pb["span"][0]), min(pa["span"][1], pb["span"][1])
            if low < high:
                overlaps.append({"road": pa["road"], "packages": [pa["package"], pb["package"]],
                                 "from_km": str(low), "to_km": str(high), "km": str(high - low)})
    rows = [{"road": r["road"], "package": r["package"], "from_km": str(r["span"][0]), "to_km": str(r["span"][1]),
             "sources": r["sources"]} for r in (procurements[k] for k in keys)]
    return {"procurements": rows, "count": len(rows), "overlaps": overlaps,
            "duplicates": [{"package": r["package"], "sources": r["sources"]} for r in rows if len(r["sources"]) > 1]}


def resolve_name(name, on, code, names):
    """B23 Buyer IDs for a name within one jurisdiction: a name in use on the date wins, else its past holder."""
    matches = [n for n in names.get(code, ()) if place(n["name"]) == place(name) and n["from"] <= on]
    current = {n["buyer"] for n in matches if n["to"] is None or on <= n["to"]}
    return sorted(current or {n["buyer"] for n in matches})


def missing_authorities(rosters, names, verified, listed, on):
    """B23.25 Map old authority names to today's buyer IDs inside one jurisdiction, then count each roster gap once."""
    out = {}
    for code in JURISDICTIONS:
        roster = sorted(set(rosters[code]["ids"]))
        missing = [i for i in roster if i not in verified]
        resolved, unresolved, names_for = set(), [], {}
        for item in (x for x in listed if x["jurisdiction"] == code):
            hits = resolve_name(item["name"], on, code, names)
            if len(hits) != 1:
                unresolved.append(item["name"])
                continue
            resolved.add(hits[0])
            names_for.setdefault(hits[0], []).append(item["name"])
        listed_ids = sorted(resolved)
        out[code] = {"roster": len(roster), "roster_dated": rosters[code]["dated"],
                     "verified": len([i for i in roster if i in verified]), "missing": missing,
                     "listed": listed_ids, "unresolved_names": unresolved,
                     "collapsed": {k: sorted(v) for k, v in sorted(names_for.items()) if len(v) > 1},
                     "reconciled": listed_ids == missing and not unresolved}
    return out
