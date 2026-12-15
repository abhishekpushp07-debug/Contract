"""B05 group 1 controls: central ministry directory, offices, bodies, dated chains and renamed buyers."""
import re

from v3.b05.common import Rejected, host

MINISTRY_ID = re.compile(r"MIN-[A-Z]{2,5}")


def norm(label):
    """Fold case, '&' and spacing so two spellings of one office label compare equal."""
    return " ".join(label.replace("&", " and ").casefold().split())


def _active(row, day):
    return row["from"] <= day and (row["to"] is None or day < row["to"])


def enumerate_ministries(directories, platforms):
    """B05.01 Group dated directory entries by verified ministry ID; hosting-platform links stay metadata."""
    labels = set(platforms.values())
    ministries, platform_rows, unverified, pending, by_host = {}, {}, [], [], {}
    for d in sorted(directories, key=lambda d: (d["edition"], d["id"])):
        for e in d["entries"]:
            cite = "%s#%d@%s" % (d["id"], e["entry"], d["edition"])
            own = sorted({host(u) for u in e.get("links", []) if host(u) not in platforms})
            hosted = sorted({platforms[host(u)] for u in e.get("links", []) if host(u) in platforms})
            for label in hosted:
                platform_rows.setdefault(label, []).append(cite)
            mid = e.get("ministry_id")
            if mid is not None and (mid in labels or not MINISTRY_ID.fullmatch(mid)):
                raise Rejected("platform-as-ministry" if mid in labels else "unverified-ministry-id", entry=cite, id=mid)
            if mid is None:
                pending.append((cite, e["name"], own))
                continue
            row = ministries.setdefault(mid, {"names": [], "citations": [], "own_hosts": [], "hosted_on": []})
            row["names"] = sorted(set(row["names"]) | {e["name"]})
            row["citations"].append(cite)
            row["own_hosts"] = sorted(set(row["own_hosts"]) | set(own))
            row["hosted_on"] = sorted(set(row["hosted_on"]) | set(hosted))
            for h in own:
                by_host.setdefault(h, set()).add(mid)
    for cite, name, own in pending:
        matches = sorted(set().union(*[by_host.get(h, set()) for h in own])) if own else []
        if len(matches) == 1:
            ministries[matches[0]]["citations"].append(cite)
            ministries[matches[0]]["names"] = sorted(set(ministries[matches[0]]["names"]) | {name})
        elif own:
            unverified.append({"entry": cite, "name": name,
                               "reason": "ambiguous-host" if matches else "no-verified-ministry-id"})
    return {"ministries": ministries, "count": len(ministries), "platforms": platform_rows,
            "unverified": unverified}


def identify_offices(annex, filter_names):
    """B05.02 Keep every annex office with its cited parent, whether or not the portal filter lists it."""
    shown = {norm(n) for n in filter_names}
    offices, known = {}, set()
    for o in annex["offices"]:
        if not o.get("parent") or not o.get("parent_citation"):
            raise Rejected("uncited-parent", office=o["office_id"])
        known.add(norm(o["name"]))
        offices[o["office_id"]] = {"name": o["name"], "parent": o["parent"], "kind": o["kind"],
                                   "parent_citation": o["parent_citation"], "board": o["board"],
                                   "in_filter": norm(o["name"]) in shown}
    return {"ministry": annex["ministry"], "offices": offices,
            "missing_from_filter": sorted(k for k, v in offices.items() if not v["in_filter"]),
            "filter_only": sorted(n for n in filter_names if norm(n) not in known)}


def map_bodies(bodies, orders, notices):
    """B05.03 Buyer identity comes from the contracting party; ministry oversight is a separate dated link."""
    table, by_party = {}, {}
    for b in bodies:
        basis = b.get("basis") or {}
        if not basis.get("cite") or not b.get("contracting_party"):
            raise Rejected("no-constituting-basis", body=b["body_id"])
        periods = sorted(({"ministry": o["ministry"], "from": o["from"], "to": o["to"], "order": o["order"]}
                          for o in orders if o["body_id"] == b["body_id"]), key=lambda p: p["from"])
        table[b["body_id"]] = {"kind": b["kind"], "basis": basis, "oversight": periods}
        by_party[norm(b["contracting_party"])] = b["body_id"]
    out = {}
    for n in notices:
        buyer = by_party.get(norm(n["contracting_party"]))
        if buyer is None:
            raise Rejected("unknown-contracting-party", ref=n["ref"])
        active = [p["ministry"] for p in table[buyer]["oversight"] if _active(p, n["date"])]
        if len(active) != 1:
            raise Rejected("oversight-not-single", ref=n["ref"], ministries=active)
        out[n["ref"]] = {"buyer": buyer, "ministry": active[0]}
    return {"bodies": table, "notices": out}


def resolve_chain(links, office, as_of, levels):
    """B05.04 Walk dated office-to-parent links as of the issue date; flag missing levels, refuse cycles and overlaps."""
    chain, seen, current = [office], {office}, office
    while True:
        up = [l for l in links if l["child"] == current and _active(l, as_of)]
        if not up:
            break
        if len(up) > 1:
            raise Rejected("overlapping-parent", office=current, parents=sorted(l["parent"] for l in up), as_of=as_of)
        current = up[0]["parent"]
        if current in seen:
            raise Rejected("cycle", office=current)
        seen.add(current)
        chain.append(current)
    depth = {lvl: i for i, lvl in enumerate(levels)}
    found = [next((l["level"] for l in links if l["child"] == c and _active(l, as_of)), None) for c in chain]
    # The top office has no parent link, so its level is one above the office below it (or its own children).
    below = found[-2] if len(chain) > 1 else next(
        (l["level"] for l in links if l["parent"] == office and _active(l, as_of)), None)
    found[-1] = levels[depth[below] - 1] if below is not None and depth[below] > 0 else None
    if found[0] is None:
        missing = ["unknown-level"]
    else:
        missing = [lvl for lvl in levels[: depth[found[0]] + 1][::-1] if lvl not in found]
    return {"office": office, "as_of": as_of, "chain": chain, "ministry": chain[-1] if found[-1] == levels[0] else None,
            "missing_levels": missing}


def resolve_notices(links, notices, levels):
    """B05.04 Resolve each notice's issuing office through the chain in force on its own date."""
    return {n["ref"]: resolve_chain(links, n["office"], n["date"], levels) for n in notices}


def resolve_issuers(labels, orders, notices):
    """B05.05 Dated orders separate a rename alias from a merger; pre-merger references keep their issuer."""
    names = {norm(l["label"]): l["id"] for l in labels}
    merged = {}
    for o in orders:
        if o["kind"] == "rename":
            names[norm(o["new"])] = o["id"]
        elif o["kind"] == "merger":
            for old in o["from"]:
                merged[old] = o
        else:
            raise Rejected("unknown-order", order=o["order"])
    out = {}
    for n in notices:
        issuer = names.get(norm(n["label"]))
        if issuer is None:
            out[n["ref"]] = {"issuer": None, "flag": "unknown-label"}
            continue
        flag = None
        succession = [o for o in orders if o["kind"] == "merger" and o["successor"] == issuer]
        if succession and n["date"] < succession[0]["effective"]:
            raise Rejected("successor-before-merger", ref=n["ref"], order=succession[0]["order"])
        if issuer in merged and n["date"] >= merged[issuer]["effective"]:
            issuer, flag = merged[issuer]["successor"], "old-label-after-merger"
        out[n["ref"]] = {"issuer": issuer, "flag": flag}
    return out


def assign_ministries(notices, directory, links, levels, bodies, orders, platforms):
    """B05-1 Give each hosted notice the ministry of its issuer; the hosting portal is metadata, never the ministry."""
    labels = set(platforms.values())
    party = {norm(b["contracting_party"]) for b in bodies}
    out = {}
    for n in notices:
        hosted = platforms.get(host(n["url"]))
        if n.get("office"):
            ministry = resolve_chain(links, n["office"], n["date"], levels)["ministry"]
        elif n.get("contracting_party") and norm(n["contracting_party"]) in party:
            ministry = map_bodies(bodies, orders, [n])["notices"][n["ref"]]["ministry"]
        else:
            ministry = None
        if ministry in labels or (ministry is not None and ministry not in directory["ministries"]):
            raise Rejected("ministry-not-in-directory", ref=n["ref"], ministry=ministry)
        out[n["ref"]] = {"ministry": ministry, "hosted_on": hosted,
                         "status": "assigned" if ministry else "unresolved-issuer"}
    return out
