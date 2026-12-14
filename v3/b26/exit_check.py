"""B26 exit (offline): state and UT issuers, island supply, separated UT districts and a regional-language cross-check."""
from rights import evaluate  # reuse the dated, per-action permission engine for route rights
from values import normalize  # reuse the milestone reader for the English posting

from v3.b26 import kerala, lakshadweep, puducherry, regional, tamilnadu
from v3.b26.common import ref_key

JURISDICTIONS = ("KL", "LD", "PY", "TN")
TN_ENTERPRISE = "SYN-TN-WATER-BOARD"


def route_rights(routes, terms, at):
    """B26-exit A route counts only with current link and metadata grants."""
    asks = [{"id": "%s--%s" % (r["resource"]["id"], a), "resource": r["resource"]["id"], "action": a, "at": at}
            for r in routes for a in ("link", "metadata")]
    report = evaluate({"snapshots": terms, "resources": [r["resource"] for r in routes], "requests": asks})
    decided = {d["id"]: d["status"] for d in report["decisions"]}
    return {r["jurisdiction"]: {a: decided["%s--%s" % (r["resource"]["id"], a)] for a in ("link", "metadata")}
            for r in routes}


def issuers(fx):
    """B26-exit Resolve one issuer per jurisdiction with the group controls."""
    cov = tamilnadu.coverage(fx["tn"]["observations"], fx["tn"]["roster"])
    works = kerala.read_local_works(fx["kl"]["notice"], fx["kl"]["register"])
    inv = puducherry.read_invitation(fx["py"]["invitation"], fx["py"]["directory"])
    post = lakshadweep.read_posting(fx["ld"]["posting"], fx["ld"]["offices"], fx["ld"]["mandates"])
    return {"TN": {"issuer": TN_ENTERPRISE, "kind": "state-enterprise",
                   "resolved": cov["entities"][TN_ENTERPRISE]["status"] == "covered"},
            "KL": {"issuer": works["contracting"]["id"], "kind": "local-government", "resolved": True},
            "PY": {"issuer": inv["issuer"]["department"], "kind": "ut-department", "resolved": inv["issuer"]["ut"] == "PY"},
            "LD": {"issuer": post["publisher"]["id"], "kind": "ut-administration", "resolved": True,
                   "agent": post["agent"]["name"] if post["agent"] else None}}


def language_cross_check(lang):
    """B26-exit Compare the Malayalam submission history's current deadline with the English posting."""
    history = kerala.submission_history(lang["ml_original"], lang["ml_revisions"])
    reading = normalize(lang["en_posting"]["closing"], "submission_end", "en-IN")
    english = None if reading["state"] != "local" else reading["date"] + "T" + reading["time"]
    return {"ref": ref_key(lang["en_posting"]["ref"]), "malayalam": history["current"],
            "malayalam_original": history["original"], "english": english,
            "status": "consistent" if english == history["current"] else "mismatch-review"}


def run(fx):
    """B26-exit Combine issuer routes, island supply, separated UT districts and the language cross-check."""
    rights = route_rights(fx["routes"], fx["terms"], fx["at"])
    found = issuers(fx)
    table = {}
    for area in JURISDICTIONS:
        ok = all(v == "allow" for v in rights[area].values()) and found[area]["resolved"]
        table[area] = dict(found[area], rights=rights[area], status="verified" if ok else "unverified")
    gaps = [a for a in JURISDICTIONS if table[a]["status"] != "verified"]
    dest = lakshadweep.delivery_destination(fx["ld"]["delivery"], fx["ld"]["islands"])
    roles = regional.consignment_locations(fx["ld"]["consignment"])
    offices = puducherry.affiliate_offices(fx["py"]["offices"], fx["py"]["directory"])
    mahe = regional.locate_worksite(fx["py"]["mahe_site"], fx["py"]["districts"])
    language = language_cross_check(fx["language"])
    separated = {o["district"]: o["ut"] for o in offices["offices"] if o["district"] != "Puducherry"}
    rollback = []
    if mahe["jurisdiction"] is None:
        rollback.append({"label": mahe["site"], "jurisdiction": None, "inference": "suppressed"})
    problems = list(gaps)
    if dest["destination_island"] != roles["delivery_island"]:
        problems.append("island-supply-disagrees")
    if sorted(separated) != ["Karaikal", "Mahe", "Yanam"] or set(separated.values()) != {"PY"}:
        problems.append("separated-districts")
    if mahe["jurisdiction"] != "PY":
        problems.append("mahe-site-unmapped")
    if language["status"] != "consistent":
        problems.append("language-cross-check")
    return {"issuers": table, "gaps": gaps,
            "island_supply": {"destination": dest["destination_island"], "origin": dest["origin"],
                              "legs": len(dest["legs"]), "roles": {k: v["region"] for k, v in roles["locations"].items()}},
            "separated_districts": separated, "mahe_site": {"jurisdiction": mahe["jurisdiction"],
                                                            "route": [s["stop"] for s in mahe["route"]]},
            "language": language, "rollback": rollback, "problems": problems,
            "status": "offline-verified" if not problems else "incomplete"}
