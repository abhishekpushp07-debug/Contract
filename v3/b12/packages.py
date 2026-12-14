"""B12 group 4 controls: signed revisions, item quantities, APCRDA phases, Telugu-English pairs and bidding rounds."""
from copy import deepcopy

from v3.b12.common import Rejected, comparison, scoped_key


def match_revision(register, original, revision):
    """B12.16 Apply a revised close only when station, reference, named portal and quoted prior close all agree."""
    if (revision["station"], comparison(revision["reference"])) != (original["station"],
                                                                     comparison(original["reference"])):
        raise Rejected("revision-not-matched", revision=revision["id"], original=original["id"])
    pid = original["portal_id"]
    if pid not in register:
        raise Rejected("tender-not-registered", portal_id=pid)
    out = deepcopy(register)
    row = out[pid]
    if any(h["revision"] == revision["id"] for h in row["history"]):
        return out
    reasons = []
    if revision["portal"] != original["portal"]:
        reasons.append("portal-differs")
    if revision["quoted_prior_close"] != original["close"]:
        reasons.append("prior-close-differs")
    if reasons:
        row["state"] = "unresolved"
        row["holds"].append({"revision": revision["id"], "reasons": reasons, "proposed": revision["new_close"]})
        return out
    row["history"].append({"revision": revision["id"], "from": row["close"], "to": revision["new_close"]})
    row["close"], row["state"] = revision["new_close"], "revised"
    return out


def apply_quantities(package, lines):
    """B12.17 Version each revised item quantity under its lot; shared submission terms and other items stay as they are."""
    out = deepcopy(package)
    changed = set()
    for line in lines:
        if line["package"] != package["id"]:
            raise Rejected("package-mismatch", line=line["id"], package=line["package"])
        item = out["lots"].get(line["lot"], {}).get("items", {}).get(line["item"])
        if item is None:
            raise Rejected("item-not-in-package", line=line["id"], lot=line["lot"], item=line["item"])
        if any(v["revision"] == line["revision"] for v in item["versions"]):
            continue
        item["versions"].append({"revision": line["revision"], "qty": line["qty"]})
        item["qty"] = line["qty"]
        changed.add(line["lot"])
    visible = sorted("%s/%s" % (lot, code) for lot, body in out["lots"].items() for code in body["items"])
    return {"package": out, "changed_lots": sorted(changed), "visible_items": visible}


def map_packages(listing, phase_rows):
    """B12.18 Each APCRDA ID keeps its own cited phase and package row; a shared description never merges IDs."""
    cited = {}
    for row in phase_rows:
        if row["id"] in cited and cited[row["id"]]["phase"] != row["phase"]:
            raise Rejected("phase-conflict", id=row["id"])
        cited[row["id"]] = row
    packages, by_text = {}, {}
    for item in listing:
        row = cited.get(item["id"])
        if row is None:
            raise Rejected("phase-unsourced", id=item["id"])
        packages[item["id"]] = {"phase": row["phase"], "package": row["package"], "source": row["source"],
                                "description": item["description"],
                                "identity": scoped_key("crda", row["phase"], row["package"], item["id"])}
        by_text.setdefault(" ".join(item["description"].casefold().split()), []).append(item["id"])
    return {"packages": packages,
            "shared_descriptions": {k: sorted(v) for k, v in sorted(by_text.items()) if len(v) > 1}}


def pair_variants(copies, schedules):
    """B12.19 Pair Telugu and English copies by office and reference; the worksite comes only from the works schedule."""
    works = {}
    for copy in copies:
        key = "%s|%s" % (copy["office"], comparison(copy["reference"]))
        work = works.setdefault(key, {"copies": [], "langs": [], "places": []})
        work["copies"].append(copy["id"])
        work["langs"] = sorted(set(work["langs"]) | {copy["lang"]})
        work["places"] = sorted(set(work["places"]) | {copy["place"]})
    for key, work in works.items():
        office, reference = key.split("|", 1)
        sched = schedules.get((office, reference))
        work["copies"].sort()
        work["site"] = sched["site"] if sched else None
        work["site_basis"] = "works-schedule:" + sched["schedule"] if sched else "unverified"
    hints = []
    for key, work in sorted(works.items()):
        for other, them in sorted(works.items()):
            if other != key and set(work["places"]) & set(them["places"]) and work["site"] is None:
                hints.append({"work": key, "shares_place_with": other, "action": "none"})
    return {"works": dict(sorted(works.items())), "place_only_hints": hints}


def register_rounds(documents):
    """B12.20 Store every call as its own round under its project; withdrawals and awards bind to the call they cite."""
    projects, calls = {}, {}
    for doc in sorted(documents, key=lambda d: (d["date"], d["id"])):
        if doc["kind"] == "call":
            if doc["call"] in calls:
                raise Rejected("call-number-reused", doc=doc["id"], call=doc["call"])
            rounds = projects.setdefault(doc["project"], [])
            entry = {"call": doc["call"], "round": len(rounds) + 1, "title": doc["title"], "state": "open",
                     "docs": [doc["id"]], "opened": doc["date"]}
            rounds.append(entry)
            calls[doc["call"]] = entry
            continue
        entry = calls.get(doc["cites"])
        if entry is None or doc["project"] not in projects or entry not in projects[doc["project"]]:
            raise Rejected("cited-round-unknown", doc=doc["id"], cites=doc["cites"])
        if entry["state"] != "open":
            raise Rejected("round-already-closed", doc=doc["id"], call=entry["call"], state=entry["state"])
        entry["state"] = {"award": "awarded", "withdrawal": "withdrawn"}[doc["kind"]]
        entry["docs"].append(doc["id"])
    return {"projects": dict(sorted(projects.items())),
            "open": sorted(c for c, e in calls.items() if e["state"] == "open")}


def package_identities(register, quantities, crda, variants, rounds):
    """B12-4 Package identity keys come from issuer and reference only, never from scripts, dates or descriptions."""
    keys = {}
    for pid in register:
        keys[scoped_key("ap-eproc", "APGENCO", pid)] = "eproc:" + pid
    keys[scoped_key("ap-pkg", quantities["package"]["id"])] = "package:" + quantities["package"]["id"]
    for pid, row in crda["packages"].items():
        keys[row["identity"]] = "crda:" + pid
    for key in variants["works"]:
        keys[scoped_key("ap-work", *key.split("|", 1))] = "work:" + key
    for project, rows in rounds["projects"].items():
        for row in rows:
            keys[scoped_key("ap-round", project, row["call"])] = "round:%s#%d" % (project, row["round"])
    return dict(sorted(keys.items()))
