"""B21 group 5 (regional): script names, multi-district packages, office directories, supply samples, exceptions."""
import re
from decimal import Decimal

from taxonomy.rules import path as category_path  # reuse the repository's works/goods/services category chain

from v3.b21.common import Rejected, at, script_of

STATES = ("PB", "HR", "HP", "UK")


def script_names(records, orders):
    """B21.21 Names stay by script; a record joins a buyer only through an office code or a confirming order."""
    buyers, held, labels = {}, [], {}
    for r in records:
        script = script_of(r["name"])
        office = r.get("office_code") or orders.get(r.get("order") or "")
        if not office:
            held.append({"record": r["rec"], "name": r["name"], "script": script, "reason": "no-common-office-evidence"})
            continue
        row = buyers.setdefault(office, {"names": {}, "records": []})
        names = row["names"].setdefault(script, [])
        if r["name"] not in names:
            names.append(r["name"])
        row["records"].append(r["rec"])
        if r.get("transliteration"):
            labels.setdefault(r["transliteration"], set()).add(office)
    collisions = [{"text": t, "buyers": sorted(o)} for t, o in sorted(labels.items()) if len(o) > 1]
    return {"buyers": {k: {"names": {s: sorted(v) for s, v in sorted(b["names"].items())},
                           "records": sorted(b["records"])} for k, b in sorted(buyers.items())},
            "count": len(buyers), "held": held, "transliteration_collisions": collisions}


def _km(value):
    return Decimal(str(value))


def road_packages(segments):
    """B21.22 One record per package; a district link per cited segment; counts use distinct package IDs."""
    packages, links = {}, []
    for s in segments:
        if not s.get("citation"):
            raise Rejected("uncited-segment", package=s["package"], segment=s["segment"])
        span = (_km(s["from_km"]), _km(s["to_km"]))
        row = packages.setdefault(s["package"], {"package": s["package"], "road": s["road"], "spans": []})
        if row["road"] != s["road"]:
            raise Rejected("package-road-conflict", package=s["package"], segment=s["segment"])
        if any(lo < span[1] and span[0] < hi for lo, hi in row["spans"]):
            raise Rejected("segment-overlap", package=s["package"], segment=s["segment"])
        row["spans"].append(span)
        links.append({"package": s["package"], "segment": s["segment"], "district": s["district"],
                      "from_km": s["from_km"], "to_km": s["to_km"], "citation": s["citation"]})
    rows = []
    for k in sorted(packages):
        mine = [l for l in links if l["package"] == k]
        rows.append({"package": k, "road": packages[k]["road"], "segments": len(mine),
                     "districts": sorted({l["district"] for l in mine})})
    per_district = {}
    for l in links:
        per_district[l["district"]] = sorted(set(per_district.get(l["district"], [])) | {l["package"]})
    return {"packages": rows, "count": len(rows), "links": links, "per_district": dict(sorted(per_district.items()))}


def _name(text):
    return " ".join(text.casefold().split())


def directory_reconcile(expected, observed):
    """B21.23 Within each state match parent and office IDs first, then same-parent aliases; never across states."""
    out = {}
    for state in STATES:
        seen = observed.get(state, [])
        by_id = {(o.get("parent"), o.get("office_id")) for o in seen if o.get("office_id")}
        unnumbered = [o for o in seen if not o.get("office_id")]
        matched, alias, missing, used = [], [], [], set()
        for e in expected[state]:
            if (e["parent"], e["office_id"]) in by_id:
                matched.append(e["office_id"])
                continue
            names = {_name(n) for n in [e["name"]] + list(e.get("aliases", ()))}
            hit = [i for i, o in enumerate(unnumbered) if o.get("parent") == e["parent"] and _name(o["name"]) in names]
            if len(hit) == 1 and hit[0] not in used:
                used.add(hit[0])
                alias.append(e["office_id"])
            else:
                missing.append(e["office_id"])
        known = {(e["parent"], e["office_id"]) for e in expected[state]}
        unexpected = sorted([o["office_id"] for o in seen if o.get("office_id") and (o.get("parent"), o["office_id"])
                             not in known] + [o["name"] for i, o in enumerate(unnumbered) if i not in used])
        out[state] = {"expected": len(expected[state]), "matched": matched, "alias_matched": alias,
                      "missing": missing, "unexpected": unexpected}
    return out


PRINCIPAL = (
    (re.compile(r"^supply(?:,? installation)? of\b", re.I), "supply", "goods"),
    (re.compile(r"^(?:providing|hiring of|engagement of|operation and maintenance services)\b", re.I), "service",
     "services"),
    (re.compile(r"^(?:construction|widening|strengthening|repair|lining|improvement)\b", re.I), "works", "road"),
)


def principal(scope):
    """B21 The contract type read from the first clause of the scope; line items never change it."""
    for pattern, kind, label in PRINCIPAL:
        if pattern.match(scope.strip()):
            return kind, category_path(label, "T2")
    raise Rejected("unreadable-scope", scope=scope[:60])


def non_works_sample(invitations, available):
    """B21.24 One distinct supply or service invitation per available state; works contracts never qualify."""
    picks, excluded, taken = {}, [], set()
    kinds = {i["id"]: principal(i["scope"])[0] for i in invitations if not i.get("part_of")}
    for inv in sorted(invitations, key=lambda i: i["id"]):
        if inv.get("part_of"):
            if inv["part_of"] not in kinds:
                raise Rejected("unknown-parent-contract", item=inv["id"], parent=inv["part_of"])
            reason = "incidental-material-in-works" if kinds[inv["part_of"]] == "works" else "line-item-not-invitation"
            excluded.append({"id": inv["id"], "state": inv["state"], "reason": reason, "parent": inv["part_of"]})
            continue
        kind, category = principal(inv["scope"])
        if kind == "works":
            excluded.append({"id": inv["id"], "state": inv["state"], "reason": "works-contract",
                             "incidental_items": sorted(inv.get("items", ()))})
            continue
        if inv["state"] in picks or inv["id"] in taken:
            continue
        picks[inv["state"]] = {"id": inv["id"], "type": kind, "category": category}
        taken.add(inv["id"])
    sample = {s: picks.get(s) for s in available}
    gaps = [s for s in available if sample[s] is None]
    return {"sample": sample, "excluded": excluded, "gaps": gaps, "complete": not gaps,
            "distinct": len({p["id"] for p in picks.values()}) == len(picks)}


FAILURES = ("timeout", "http-error", "paused-notice", "login-handoff")


def utility_exceptions(routes, attempts):
    """B21.25 A failed latest attempt makes an access exception that keeps district and last verified date."""
    out = {}
    for rid, route in sorted(routes.items()):
        mine = sorted((a for a in attempts if a["route"] == rid), key=lambda a: at(a["at"]))
        ok = [a for a in mine if a["outcome"] == "ok"]
        failures = [{"at": a["at"], "outcome": a["outcome"]} for a in mine if a["outcome"] in FAILURES]
        unknown = [a["outcome"] for a in mine if a["outcome"] != "ok" and a["outcome"] not in FAILURES]
        if unknown:
            raise Rejected("unknown-outcome", route=rid, outcomes=unknown)
        latest = mine[-1] if mine else None
        if latest is None:
            status = "never-attempted"
        elif latest["outcome"] != "ok":
            status = "access-exception"
        elif latest["rows"] > 0:
            status = "listing"
        else:
            status = "verified-empty" if latest.get("empty_indicator") else "unconfirmed-zero"
        out[rid] = {"utility": route["utility"], "district": route["district"], "status": status,
                    "last_verified": ok[-1]["at"] if ok else None, "failures": failures,
                    "reported_empty": status == "verified-empty"}
    return out
