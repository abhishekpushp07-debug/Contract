"""B12 exit (offline): direct AP invitation and event, a non-energy second route, a local comparison, full accounting."""
from v3.b12 import eproc as P
from v3.b12 import files as Fi
from v3.b12 import fixtures as F
from v3.b12 import holdout as H
from v3.b12 import offices as O
from v3.b12 import packages as K


def exit_register(resolved, central, local, route, export, listing, revision, matrix, rechecks, archive, plan):
    """B12-exit Build one register over departments, consignees, offices and routes; each exception appears once."""
    register = [{"kind": "department", "id": d, "status": "covered"} for d in resolved["covered"]]
    register += [{"kind": "budget-row", "id": u["row"], "status": u["reason"]} for u in resolved["unmatched"]]
    register += [{"kind": "delegated-unit", "id": c, "status": "consignee:" + rc["agent"]}
                 for rc in central["contracts"].values() for c in rc["consignees"]]
    register += [{"kind": "local-office", "id": n["buyer"], "status": n["jurisdiction"]} for n in local.values()]
    exceptions = [{"kind": "budget-row", "id": u["row"], "reason": u["reason"]} for u in resolved["unmatched"]]
    for check in (route, export):
        if check["state"] != "verified-listing":
            exceptions.append({"kind": "route", "id": check["route"], "reason": check["access"]})
        elif check["usage"]["status"] != "allow":
            exceptions.append({"kind": "route", "id": check["route"], "reason": "usage-" + check["usage"]["reason"]})
    exceptions += [{"kind": "listing-row", "id": pid, "reason": "station-unresolved"} for pid in listing["unresolved"]]
    exceptions += [{"kind": "tender", "id": pid, "reason": "revision-unresolved"}
                   for pid, row in sorted(revision.items()) if row["state"] == "unresolved"]
    exceptions += [{"kind": "buyer", "id": b, "reason": "credit-" + r["credit"]}
                   for b, r in sorted(matrix["rows"].items()) if r["credit"] != "direct"]
    exceptions += [{"kind": "non-energy", "id": n, "reason": r["state"]}
                   for n, r in sorted(rechecks["rechecks"].items()) if r["state"] != "confirmed-second-route"]
    exceptions += [{"kind": "holdout", "id": p, "reason": "quarantined-development-id"} for p in plan["quarantined"]]
    direct_ok = route["state"] == "verified-listing" and matrix["portal_qualified"] and any(
        row["state"] == "revised" for row in revision.values())
    local_ok = any(m["state"] == "matched" for m in archive["matches"].values()) and bool(local)
    verdict = "direct-chain-and-cross-checks" if direct_ok and rechecks["confirmed"] and local_ok else "limited"
    return {"direct": {"buyers": matrix["direct"], "events": sorted(e for b in matrix["direct"]
                                                                    for e in matrix["rows"][b]["events"]),
                       "route": route["state"], "ok": direct_ok},
            "non_energy": rechecks["confirmed"], "local": {"archive_matches": sorted(
                k for k, m in archive["matches"].items() if m["state"] == "matched"), "offices": len(local), "ok": local_ok},
            "accounted": {"departments": len(resolved["covered"]), "budget_rows": len(resolved["unmatched"]),
                          "delegated_units": central["consignees"], "local_offices": len(local)},
            "register": register, "exceptions": exceptions, "verdict": verdict}


def run(drop_direct=False, login=False, confirmations=None, copies=None):
    """B12-exit Wire the synthetic fixtures through every group control and build the exit register."""
    confirmations = F.CONFIRMATIONS if confirmations is None else confirmations
    copies = F.KRISHNA_COPIES if copies is None else copies
    volume = O.expand_headings(F.volume())
    resolved = O.resolve_departments(volume["rows"], F.allocation(), F.EXPORT, F.ON)
    central = O.central_purchases(F.rate_contracts(), F.DELEGATIONS)
    local = O.jurisdictions(F.local_notices(), F.JUR_ORDERS, F.PLACES)
    route = P.route_check(F.listing_response(login), F.eproc_terms(), F.AT_UTC)
    export = P.route_check(F.EXPORT_RESPONSE, F.eproc_terms(), F.AT_UTC)
    listing = P.parse_listing(F.listing_rows(), F.LINKED)
    revision = K.match_revision(F.tender_register(), F.ORIGINAL_993206, F.revision_993206())
    matrix = H.evidence_matrix(F.MATRIX_BUYERS, F.portal_evidence(drop_direct), F.PORTAL_EVENTS, F.LOCAL_CHECKS,
                               F.MANIFESTS)
    plan = H.accept_draw(H.draw_holdout(F.REGISTERS, F.DEVELOPMENT, F.SEED), F.REGISTERS, F.DEVELOPMENT)
    rechecks = H.recheck(plan["accepted"], F.REGISTERS, F.state_entries(), F.PROJECT_ENTRIES, confirmations)
    archive = Fi.reconcile_archive(F.KNOWN_KRISHNA, F.krishna_current(), F.krishna_pages(), copies)
    return exit_register(resolved, central, local, route, export, listing, revision, matrix, rechecks, archive, plan)
