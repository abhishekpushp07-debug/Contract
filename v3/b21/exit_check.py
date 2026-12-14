"""B21 exit (offline): state routes under dated rights, three worksite comparisons and the site-assignment rollback."""
from rights import evaluate  # reuse the dated, per-action permission engine for route rights

from v3.b21 import haryana as H
from v3.b21 import himachal as P
from v3.b21 import regional as X
from v3.b21.common import digest

READABLE = ("listing", "verified-empty")
SUPPORTED_BASES = ("chainage", "site-clause", "canal-reach")


def route_status(routes, observations, terms, when):
    """B21-exit A route counts only with a current metadata grant and a readable dated observation."""
    resources = [{"id": r["id"], "url": r["url"], "owner": r["owner"], "class": "notice"} for r in routes]
    asks = [{"id": r["id"], "at": when, "resource": r["id"], "action": "metadata"} for r in routes]
    decided = {d["id"]: d for d in evaluate({"snapshots": terms, "resources": resources, "requests": asks})["decisions"]}
    out = {}
    for r in routes:
        d, obs = decided[r["id"]], observations[r["id"]]
        if d["status"] != "allow":
            status = "held-rights-" + d["reason"]
        elif obs["outcome"] not in READABLE:
            status = "access-exception"
        else:
            status = "verified"
        out.setdefault(r["state"], {})[r["kind"]] = status
    return out


def rollback(assignments, hill):
    """B21-exit Drop site assignments without a supported basis or against the chainage result; hold their sources."""
    kept, removed = [], []
    for a in assignments:
        contradicts = a["record"] == hill["package"] and a["district"] not in hill["districts"]
        if a["basis"] in SUPPORTED_BASES and not contradicts:
            kept.append(a)
        else:
            removed.append(dict(a, reason="unsupported-basis" if a["basis"] not in SUPPORTED_BASES
                                else "contradicts-chainage"))
    return {"kept": kept, "removed": removed, "held_sources": sorted({a["source"] for a in removed}),
            "input_rows": len(assignments), "input_digest": digest(assignments)}


def exit_check(fx):
    """B21-exit Verify each state's routes and compare a hill worksite, an urban work and a supply invitation."""
    routes = route_status(fx["routes"], fx["observations"], fx["terms"], fx["at"])
    hill = P.hill_section(fx["hill_package"], fx["road_districts"], fx["towns"])
    urban = H.urban_notice(fx["urban_notice"], fx["registry"], fx["cities"])
    kind, category = X.principal(fx["supply"]["scope"])
    ev_h, ev_u, ev_s = fx["hill_evidence"], fx["urban_evidence"], fx["supply_evidence"]
    sec = hill["section"]
    comparisons = {
        "hill_worksite": [sec["road"], sec["from_km"], sec["to_km"], hill["districts"]]
        == [ev_h["road"], ev_h["from_km"], ev_h["to_km"], ev_h["districts"]],
        "urban_work": [urban["authority"], urban["location"]["city"]] == [ev_u["authority"], ev_u["city"]],
        "public_supply": [fx["supply"]["id"], fx["supply"]["state"], kind] == [ev_s["id"], ev_s["state"], ev_s["type"]],
    }
    undo = rollback(fx["assignments"], hill)
    checks = {"routes_verified": all(v.get(k) == "verified" for v in routes.values() for k in ("procurement", "local"))
              and sorted(routes) == sorted(fx["states"]), **comparisons,
              "site_assignments_supported": not undo["removed"]}
    return {"checks": checks, "offline_pass": all(checks.values()), "routes": routes,
            "hill": {"section": sec["key"], "districts": hill["districts"], "town": hill["nearby_town"]},
            "urban": {"authority": urban["authority"], "city": urban["location"]["city"]},
            "supply": {"id": fx["supply"]["id"], "type": kind, "category": category}, "rollback": undo}
