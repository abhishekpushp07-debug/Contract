"""B25 exit (offline): distinct state systems and institutions in four jurisdictions, numbering and ownership."""
from v3.b25 import goa as G
from v3.b25 import karnataka as K
from v3.b25 import regional as X
from v3.b25.common import Rejected, digest, party, ref_key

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


def institution_conflicts(owners):
    """B25-exit A body may be a state department in one jurisdiction only, and not if any roster lists it outside."""
    seats, outside, conflicts = {}, {}, []
    for state in JURISDICTIONS:
        if owners[state]["state_total"] == 0:
            conflicts.append({"state": state, "id": None, "reason": "no-state-department"})
        for body in owners[state]["state_departments"]:
            seats.setdefault(body, []).append(state)
        for row in owners[state]["outside_state"]:
            outside.setdefault(row["id"], []).append(state)
    for body, states in sorted(seats.items()):
        if len(states) > 1:
            conflicts.append({"state": "+".join(states), "id": body, "reason": "state-department-in-two-jurisdictions"})
        if body in outside:
            conflicts.append({"state": "+".join(states), "id": body, "reason": "outside-body-counted-as-state"})
    return conflicts


def unreconciled_packages(packages, records):
    """B25-exit A package's printed project and lot must equal those on the invitation it cites in its own state."""
    out = []
    for pkg in packages:
        invitations = {r["tender_id"]: r for r in records.get(pkg["state"], []) if r["kind"] == "invitation"}
        inv = invitations.get(pkg.get("tender_id"))
        if inv is None:
            out.append({"package": pkg["id"], "reason": "no-invitation-in-own-state"})
        elif (ref_key(inv.get("project") or "") != ref_key(pkg["project"])
              or ref_key(inv.get("lot") or "") != ref_key(pkg["lot"])):
            out.append({"package": pkg["id"], "reason": "numbering-differs-from-invitation"})
    return out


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
    conflicts = institution_conflicts(owners)
    numbering = unreconciled_packages(packages, records)
    all_hosts = [h for s in systems.values() for h in s["hosts"]]
    checks = {"four_jurisdictions": all(systems[s]["hosts"] for s in JURISDICTIONS),
              "distinct_state_systems": len(all_hosts) == len(set(all_hosts)),
              "institutions_separated": not conflicts,
              "package_numbering_reconciled": not numbering,
              "buyer_ownership_reconciled": not held}
    return {"checks": checks, "offline_pass": all(checks.values()),
            "systems": {s: v["hosts"] for s, v in systems.items()},
            "institutions": {s: {"state_total": o["state_total"], "outside": [r["id"] for r in o["outside_state"]]}
                             for s, o in owners.items()},
            "institution_conflicts": conflicts, "lot_keys": sorted(lots["lots"]), "unreconciled": numbering,
            "held": held, "rollback": pause_affected(adapters, observed)}
