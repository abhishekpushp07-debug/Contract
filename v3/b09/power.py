"""B09 group 3 controls: power-company routes, renewable procurers, substation notices, asset class and extensions."""
import re

from v3.b09.common import Rejected, decide, scoped_key

ROUTES = ("invitation", "amendment")


def power_checklist(companies, terms, observations, at):
    """B09.11 Each company needs its own permitted, dated invitation and amendment route evidence."""
    urls, used = {}, {}
    for c in companies:
        for route in ROUTES:
            url = c["routes"][route]["url"]
            if url in urls:
                raise Rejected("route-shared", url=url, companies=[urls[url], c["id"]])
            urls[url] = c["id"]
    seen = {}
    for o in observations:
        if o["id"] in used and used[o["id"]] != (o["company"], o["route"]):
            raise Rejected("evidence-reused", observation=o["id"], companies=sorted({used[o["id"]][0], o["company"]}))
        used[o["id"]] = (o["company"], o["route"])
        if o.get("date"):
            prior = seen.get((o["company"], o["route"]))
            if not prior or o["date"] > prior["date"]:
                seen[(o["company"], o["route"])] = o
    items = [{"id": "%s-%s" % (c["id"], r), "url": c["routes"][r]["url"], "owner": c["id"]}
             for c in companies for r in ROUTES]
    rights = decide(terms, items, "metadata", at)
    out = {}
    for c in companies:
        rows, gaps = {}, []
        for r in ROUTES:
            permission = rights["%s-%s" % (c["id"], r)]
            obs = seen.get((c["id"], r))
            status = ("not-permitted" if permission["status"] != "allow" else
                      "unobserved" if obs is None else "evidenced")
            rows[r] = {"url": c["routes"][r]["url"], "permission": permission["reason"],
                       "last_check": obs["date"] if obs else None, "observation": obs["id"] if obs else None,
                       "status": status}
            if status != "evidenced":
                gaps.append("%s-%s" % (r, status))
        out[c["id"]] = {"routes": rows, "status": "evidenced" if not gaps else "gap", "gaps": gaps}
    return out


PARTY = {"procurer": re.compile(r"Inviting authority:\s*([^|]+?)\s*(?:\||$)"),
         "signatory": re.compile(r"Award signatory:\s*([^|]+?)\s*(?:\||$)"),
         "developer": re.compile(r"Project developer:\s*([^|]+?)\s*(?:\||$)")}


def solicitation_parties(solicitations):
    """B09.12 The inviting authority that signs the award is the procurer; a named developer is a separate party."""
    out = {}
    for s in solicitations:
        got = {k: (m.group(1) if (m := rx.search(s["text"])) else None) for k, rx in PARTY.items()}
        if not got["procurer"]:
            raise Rejected("inviting-authority-unstated", solicitation=s["id"])
        if got["signatory"] and got["signatory"] != got["procurer"]:
            raise Rejected("signatory-mismatch", solicitation=s["id"], procurer=got["procurer"],
                           signatory=got["signatory"])
        out[s["id"]] = {"procurer": got["procurer"], "signatory": got["signatory"],
                        "project_parties": [{"role": "developer", "name": got["developer"]}] if got["developer"] else [],
                        "procurer_key": scoped_key("b09-procurer", got["procurer"])}
    return out


def power_notice(notices, terms, at):
    """B09.13 Link the signed notice to its utility and reference; the substation comes only from the work schedule."""
    rights = decide(terms, notices, "extract", at)
    out = {}
    for n in notices:
        if rights[n["id"]]["status"] != "allow":
            raise Rejected("not-permitted", notice=n["id"], rights=rights[n["id"]]["reason"])
        if not n.get("signed_by"):
            raise Rejected("unsigned-notice", notice=n["id"])
        row = next((r for r in n["schedule"] if r.get("substation")), None)
        out[n["id"]] = {"utility": n["signed_by"], "reference": n["reference"],
                        "substation": row["substation"] if row else None,
                        "district": row.get("district") if row else None,
                        "location_basis": row["citation"] if row else None,
                        "location_status": "stated" if row else "unstated",
                        "hq": dict(n["hq"])}
    return out


GRID = re.compile(r"\b(?:transmission line|substation|bay extension|transformer)\b", re.I)
GENERATION = re.compile(r"\b(?:turbine|boiler|generator unit|solar modules?)\b", re.I)


def asset_class(projects):
    """B09.14 Classify the asset from its line items; a connected generating station is only an endpoint."""
    out = {}
    for p in projects:
        grid = [i for i in p["items"] if GRID.search(i)]
        gen = [i for i in p["items"] if GENERATION.search(i)]
        if grid and gen:
            raise Rejected("mixed-assets", project=p["id"])
        if not grid and not gen:
            raise Rejected("asset-unstated", project=p["id"])
        out[p["id"]] = {"class": "grid" if grid else "generation", "basis": (grid or gen)[0],
                        "endpoints": sorted(p.get("connects", []))}
    return out


def plant_extension(packages, extensions):
    """B09.15 Join an extension by issuing unit, plant and package before versioning that one close date."""
    table = {}
    for p in packages:
        key = "%s/%s/%s" % (p["unit"], p["plant"], p["package"])
        table[key] = {"close": p["close"], "versions": [{"close": p["close"], "source": "original"}]}
    for e in extensions:
        if not e.get("plant"):
            raise Rejected("extension-without-plant", extension=e["ref"])
        key = "%s/%s/%s" % (e["unit"], e["plant"], e["package"])
        if key not in table:
            raise Rejected("no-matching-package", extension=e["ref"], key=key)
        table[key]["versions"].append({"close": e["new_close"], "source": e["ref"]})
        table[key]["close"] = e["new_close"]
    return table


def substation_view(checklist, notices, projects, packages):
    """B09-3 Substation location and district come from the schedule; the operator's HQ never fills them."""
    companies, terms, observations, at = checklist
    routes = power_checklist(companies, terms, observations, at)
    read = power_notice(notices, terms, at)
    assets = asset_class(projects)
    versions = plant_extension(*packages)
    rows = {}
    for k, v in read.items():
        rows[k] = {"utility": v["utility"], "substation": v["substation"], "district": v["district"],
                   "status": v["location_status"], "hq_district_used": v["district"] == v["hq"]["district"],
                   "utility_routes": routes[v["utility"]]["status"]}
    return {"notices": rows, "assets": {k: v["class"] for k, v in assets.items()},
            "closes": {k: v["close"] for k, v in versions.items()},
            "unlocated": sorted(k for k, v in rows.items() if v["status"] != "stated")}
