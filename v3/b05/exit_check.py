"""B05 exit (offline): a direct CPWD work, its office and an official change, a second division and a CPPP copy."""
from v3.b05 import central as C
from v3.b05 import field_offices as O
from v3.b05.common import comparison


def rollback(channel, passed, links):
    """Rollback rule: pause the affected publishing channel and keep the verified issuer links."""
    return {"paused": [] if passed else [channel], "preserved_links": links}


def exit_check(tree, observations, lead, nits, records, history, recall, lists, observed, issued):
    """B05-exit Verify the direct work, office and official change; reconcile a second division and CPPP separately."""
    routes = O.verify_routes(observations)
    coverage = O.works_coverage(tree, observations, [lead], nits, records)
    key = "%s#%s" % (comparison(lead["reference"]), lead["package"])
    work = coverage["packages"][key]
    resolved = O.resolve_lead(tree, lead, nits if "nit" in routes["verified"] else [])
    direct = {"reference": lead["reference"], "covered": work["covered"], "office": resolved.get("office"),
              "circle": resolved.get("circle"), "lot": resolved.get("lot"), "basis": work["basis"],
              "copies": work["copies"]}
    channel = routes["routes"]["corrigendum"]
    official = channel["verified"] and recall["source"] == channel["url"]
    rounds = O.apply_recall(history, recall)
    change = {"order": recall["order"], "official_channel": official, "status": rounds["rounds"][0].get("status")}
    divisions = C.reconcile_divisions(tree, lists, observed, issued)
    state = next(n["state"] for n in tree["nodes"] if n["id"] == direct["office"]) if direct["office"] else None
    second = sorted(d for d, v in divisions.items() if state and d != direct["office"] and v["state"] != state)
    cppp = [r for r in records if r["source"] == "cppp" and comparison(r["reference"]) == comparison(lead["reference"])
            and r["package"] == lead["package"] and r["office"] == direct["office"]]
    checks = {"direct_work": direct["covered"] and resolved["status"] == "verified",
              "official_change": official and change["status"] == "recalled",
              "second_division": bool(second), "cppp_publication": len(cppp) == 1,
              "marketplace_not_substituted": all("gem" not in b for b in work["basis"] + work["copies"])}
    passed = all(checks.values())
    links = sorted("%s>%s" % (o, O.parent_on(tree, o, d)) for o, d in
                   ([(direct["office"], lead["date"])] if direct["office"] else []) +
                   [(s, issued[s]) for s in second])
    return {"direct_work": direct, "change": change,
            "second_division": {s: divisions[s] for s in second},
            "cppp": [r["tender_id"] for r in cppp], "marketplace_ignored": work["ignored"], "checks": checks,
            "offline_pass": passed, "rollback": rollback("cpwd-works", passed, links)}
