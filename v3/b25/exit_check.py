"""B25 exit (offline): distinct state systems and institutions in four jurisdictions, numbering and ownership."""
from v3.b25 import goa as G
from v3.b25 import karnataka as K
from v3.b25 import regional as X
from v3.b25.common import Rejected, digest, party

JURISDICTIONS = ("KA", "AP", "TS", "GA")


def state_systems(routes, records, window):
    """B25-exit Credited current hosts per state; a shell or legacy archive never credits a state system."""
    out = {}
    for state in JURISDICTIONS:
        matrix = K.route_matrix(routes[state], records[state], window)
        host = {r["route"]: r["host"] for r in routes[state]}
        out[state] = {"hosts": sorted({host[r["route"]] for r in matrix["rows"] if r["credit"] == "current"}),
                      "legacy_only": matrix["legacy_only"]}
    return out


def pause_affected(adapters, observed):
    """B25-exit Rollback: pause only adapters whose own observed fingerprint changed, never a platform family."""
    paused, running, unobserved = [], [], []
    for adapter in sorted(adapters, key=lambda a: a["id"]):
        seen = observed.get(adapter["id"])
        if seen is None:
            unobserved.append(adapter["id"])
        (paused if seen is not None and seen != adapter["baseline"] else running).append(adapter["id"])
    return {"paused": paused, "running": running, "unobserved": unobserved}


def exit_check(routes, records, window, rosters, directories, packages, adapters, observed):
    """B25-exit Four jurisdictions with distinct systems and institutions; packages keep state and signing buyer."""
    systems = state_systems(routes, records, window)
    owners = {}
    for state in JURISDICTIONS:
        owners[state] = G.department_total(directories[state], rosters[state])
    held = []
    for pkg in packages:
        try:
            body = party(pkg["signatory"], rosters[pkg["state"]], "signatory")
        except Rejected as err:
            held.append({"package": pkg["id"], "reason": err.reason, "row_digest": digest(pkg)})
            continue
        if body["id"] != pkg["buyer"]:
            held.append({"package": pkg["id"], "reason": "buyer-not-signatory", "row_digest": digest(pkg)})
    lots = X.lot_schedules(packages)
    tuples = {(p["state"], p["buyer"], p["project"], p["lot"]) for p in packages}
    all_hosts = [h for s in systems.values() for h in s["hosts"]]
    checks = {"four_jurisdictions": all(systems[s]["hosts"] for s in JURISDICTIONS),
              "distinct_state_systems": len(all_hosts) == len(set(all_hosts)),
              "institutions_separated": all(o["state_total"] > 0 and all(r["control"] != "state"
                                                                          for r in o["outside_state"])
                                            for o in owners.values()),
              "package_numbering_reconciled": lots["count"] == len(tuples),
              "buyer_ownership_reconciled": not held}
    return {"checks": checks, "offline_pass": all(checks.values()),
            "systems": {s: v["hosts"] for s, v in systems.items()},
            "institutions": {s: {"state_total": o["state_total"], "outside": [r["id"] for r in o["outside_state"]]}
                             for s, o in owners.items()},
            "lot_keys": sorted(lots["lots"]), "held": held, "rollback": pause_affected(adapters, observed)}
