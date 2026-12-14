"""B05 group 4 controls: CPWD office tree, route evidence, lead resolution, works coverage and recall rounds."""
import re

from v3.b05.common import Rejected, comparison, scoped_key

REF = re.compile(r"(?P<serial>\d+)/(?P<post>[A-Z]+)/(?P<office>[A-Z0-9.-]+)/(?P<fy>(?P<y1>\d{4})-(?P<y2>\d{2}))")


def _active(edge, day):
    return edge["from"] <= day and (edge["to"] is None or day < edge["to"])


def financial_year(day):
    year = int(day[:4]) - (1 if day[5:7] < "04" else 0)
    return "%d-%02d" % (year, (year + 1) % 100)


def parent_on(tree, node, day):
    up = [e["parent"] for e in tree["edges"] if e["child"] == node and _active(e, day)]
    if len(up) != 1:
        raise Rejected("parent-not-single", office=node, parents=up, as_of=day)
    return up[0]


def scope_reference(tree, text, issued):
    """B05.16 Split a CPWD reference and scope its serial by office ID and financial year, circle as of issue."""
    m = REF.fullmatch(comparison(text))
    if m is None:
        raise Rejected("unparsed-reference", reference=text)
    alias = {a.upper(): n["id"] for n in tree["nodes"] for a in n["aliases"]}
    office = alias.get(m.group("office").upper())
    if office is None:
        raise Rejected("unknown-office-alias", reference=text, alias=m.group("office"))
    if m.group("fy") != financial_year(issued):
        raise Rejected("year-mismatch", reference=text, issued=issued, fy=financial_year(issued))
    circle = parent_on(tree, office, issued)
    return {"key": scoped_key("cpwd-ref", office, m.group("fy"), int(m.group("serial"))),
            "serial": int(m.group("serial")), "post": m.group("post"), "office": office, "alias": m.group("office"),
            "fy": m.group("fy"), "circle": circle, "zone": parent_on(tree, circle, issued)}


VERIFY = {"register": lambda f: bool(f.get("heading")) and f.get("rows", 0) > 0,
          "nit": lambda f: f.get("content_type") == "application/pdf" and bool(f.get("sha256")),
          "corrigendum": lambda f: bool(f.get("heading")) and f.get("rows", 0) > 0}


def verify_routes(observations, required=("register", "nit", "corrigendum")):
    """B05.17 Verify listing, NIT and correction routes on their own evidence rows; the homepage verifies none."""
    by_route = {}
    for o in observations:
        by_route.setdefault(o["route"], []).append(o)
    home = {o["url"] for o in by_route.get("home", [])}
    out = {}
    for route in required:
        rows = by_route.get(route, [])
        if not rows:
            out[route] = {"verified": False, "reason": "not-observed"}
            continue
        o = rows[-1]
        if o["url"] in home or any(o["url"] == other["url"] for r in required if r != route
                                   for other in by_route.get(r, [])):
            reason = "borrowed-evidence"
        elif o["status"] != 200:
            reason = "http-%d" % o["status"]
        elif not VERIFY[route](o["facts"]):
            reason = "empty-shell"
        else:
            reason = None
        out[route] = {"verified": reason is None, "reason": reason, "url": o["url"], "checked_at": o["checked_at"]}
    times = [v["checked_at"] for v in out.values() if v.get("checked_at")]
    if len(times) != len(set(times)):
        raise Rejected("shared-check-time", times=sorted(times))
    return {"routes": out, "home_reachable": bool(home), "verified": sorted(r for r, v in out.items() if v["verified"])}


def resolve_lead(tree, lead, nits):
    """B05.18 Link a lead to an official NIT lot only when division, NIT date and package all match."""
    want = scope_reference(tree, lead["reference"], lead["date"])
    alias = {a.upper(): n["id"] for n in tree["nodes"] for a in n["aliases"]}
    for nit in nits:
        got = scope_reference(tree, nit["reference"], nit["nit_date"])
        if got["key"] != want["key"]:
            continue
        mismatch = [f for f, ok in (("division", alias.get(lead["division"].upper()) == got["office"]),
                                    ("date", lead["date"] == nit["nit_date"]),
                                    ("package", lead["package"] in nit["lots"])) if not ok]
        if mismatch:
            return {"reference": lead["reference"], "status": "unverified", "mismatch": mismatch, "nit": nit["url"]}
        return {"reference": lead["reference"], "status": "verified", "office": got["office"], "circle": got["circle"],
                "nit": nit["url"], "lot": lead["package"], "work": nit["work"]}
    return {"reference": lead["reference"], "status": "unverified", "mismatch": ["no-official-nit"], "nit": None}


def group_copies(records):
    """B05.19 Group copies by issuing office, reference, package and works scope; a shared site never joins them."""
    groups, rejected = {}, []
    for r in records:
        if r["kind"] != "works" or not r["package"]:
            rejected.append(r)
            continue
        key = (r["office"], comparison(r["reference"]), r["package"])
        groups.setdefault(key, []).append(r)
    coverage = {}
    for (office, ref, package), rows in sorted(groups.items()):
        sources = sorted({r["source"] for r in rows})
        coverage["%s#%s" % (ref, package)] = {"office": office, "sources": sources,
                                             "status": "verified" if "cpwd" in sources else "copy-only"}
    keys = {(r["office"], r["site"]): "%s#%s" % (comparison(r["reference"]), r["package"])
            for rows in groups.values() for r in rows}
    non_qualifying = []
    for r in rejected:
        reasons = (["goods-scope"] if r["kind"] != "works" else []) + (["no-package"] if not r["package"] else [])
        non_qualifying.append({"source": r["source"], "office": r["office"], "reference": r["reference"],
                               "reasons": reasons, "same_site_as": keys.get((r["office"], r["site"]))})
    return {"coverage": coverage, "non_qualifying": non_qualifying}


def apply_recall(history, recall, reissue=None):
    """B05.20 Append a recall to the original round; a cited fresh call becomes a separate round by call date."""
    def key(r):
        return scoped_key("cpwd-round", history["work"], comparison(r["nit"]), r["call_date"])
    rounds = [dict(r, events=list(r["events"]), key=key(r)) for r in history["rounds"]]
    out = {"work": history["work"], "title": history["title"], "rounds": rounds, "unlinked": []}
    target = [r for r in rounds if comparison(r["nit"]) == comparison(recall["cites"])]
    if not target:
        raise Rejected("recall-unknown-nit", cites=recall["cites"])
    original = target[-1]
    original["events"].append({"kind": recall["kind"], "order": recall["order"], "date": recall["date"],
                               "source": recall["source"]})
    original["status"] = "recalled"
    if reissue is None:
        return out
    if reissue["call_date"] <= recall["date"]:
        raise Rejected("reissue-before-recall", call_date=reissue["call_date"], recall=recall["date"])
    cited = reissue.get("cites_earlier")
    if not cited or comparison(cited["reference"]) != comparison(original["nit"]) \
            or cited["call_date"] != original["call_date"]:
        out["unlinked"].append({"nit": reissue["nit"], "call_date": reissue["call_date"], "reason": "no-cited-earlier"})
        return out
    fresh = {"round": len(rounds) + 1, "nit": reissue["nit"], "call_date": reissue["call_date"],
             "notice_sha256": reissue["notice_sha256"], "events": [], "status": "open", "follows": original["key"]}
    fresh["key"] = key(fresh)
    rounds.append(fresh)
    return out


def works_coverage(tree, observations, leads, nits, records):
    """B05-4 Works coverage needs an official NIT from a verified route; leads and GeM orders alone verify nothing."""
    routes = verify_routes(observations)
    usable = nits if "nit" in routes["verified"] else []
    copies = group_copies(records)
    alias = {a.upper(): n["id"] for n in tree["nodes"] for a in n["aliases"]}
    out = {}
    for item in leads:
        office = alias.get(item["division"].upper())
        resolved = resolve_lead(tree, item, usable)
        key = "%s#%s" % (comparison(item["reference"]), item["package"])
        group = copies["coverage"].get(key, {"sources": []})
        covered = resolved["status"] == "verified"
        out[key] = {"lead": resolved["status"], "mismatch": resolved.get("mismatch", []),
                    "basis": [resolved["nit"]] if covered else [], "copies": group["sources"], "covered": covered,
                    "ignored": sorted(n["source"] for n in copies["non_qualifying"]
                                      if n["same_site_as"] == key or n["office"] == office)}
    return {"routes": routes["verified"], "packages": out}
