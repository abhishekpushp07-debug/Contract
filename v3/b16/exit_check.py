"""B16 exit (offline): one direct change, a utility recall, a local comparison and full accounting with owned gaps."""
from v3.b16 import civic as C
from v3.b16 import mahatenders as M
from v3.b16 import offices as OF
from v3.b16 import omissions as O
from v3.b16 import revisions as R
from v3.b16.common import Rejected, after_days


def rollback(channels, today, days=14):
    """Rollback rule: disable only failed channels, keep confirmed history, and log each gap with a retest date."""
    failed = sorted(c for c, ok in channels.items() if not ok)
    return {"disabled": failed, "kept": sorted(c for c, ok in channels.items() if ok),
            "gaps": [{"channel": c, "retest": after_days(today, days)} for c in failed]}


def _direct(part):
    trace = M.trace_reference(part["reference"], part["route"])
    try:
        applied = R.apply_corrigendum(part["tender"], part["corrigendum"])
        changed = applied["changed"]
    except Rejected as err:
        applied, changed = None, err.reason
    ok = (trace["destination"] == "verified" and applied is not None
          and {"submission_close", "opening"} <= set(changed))
    return ok, {"tender_id": trace["log"]["list"]["tender_id"], "destination": trace["destination"],
                "changed": changed, "fields": applied["fields"] if applied else None}


def _utility(part):
    calls = R.index_calls(part["calls"])["calls"]
    captured = sorted({c["rfx"] for c in calls.values()})
    sample = sorted(set(part["sample"]))
    missed = [r for r in sample if r not in captured]
    channel = C.utility_channels(part["transco"], part["rfx"], part["notice"], part["channels"])
    recall = round((len(sample) - len(missed)) / len(sample), 4) if sample else None
    ok = bool(sample) and not missed and channel["distribution"]["state"] == "known-destination"
    return ok, {"sample": len(sample), "recall": recall, "missed": missed, "grid": channel["grid"],
                "distribution_state": channel["distribution"]["state"]}


def exit_check(parts, today, owner="data-owner role"):
    """B16-exit Each part is checked by its own control; departments, units and unresolved routes all reconcile."""
    direct_ok, direct = _direct(parts["direct"])
    utility_ok, utility = _utility(parts["utility"])
    local = parts["local"]
    registers = OF.compare_registers(local["registers"], local["overview"])
    pages = O.reconcile_pages(local["pages"])
    rural = O.check_rural_links(local["rural_links"], local["registers"]["districts"]["rows"], local["lower_tier"])
    local_ok = pages["state"] == "reconciled" and not registers["district_without_zp"]["unexplained"]
    roster = parts["roster"]
    versions = OF.compare_versions(roster["old"], roster["new"], roster["selector"], roster["labels"])
    chains = M.map_chains(roster["portal_orgs"], roster["departments"], roster["units"])
    org_list = M.read_org_list(roster["org_pages"])
    civic = C.register_routes(parts["civic"]["offices"], parts["civic"]["responses"])
    heads = OF.read_headings(roster["new"]["html"], roster["labels"])
    cover = O.coverage([h["mr"] for h in heads["headings"]], parts["coverage"], parts["routes"], parts["events"])
    items = []
    if org_list["state"] != "listed":
        items.append({"id": "EX-PORTAL-ORGLIST", "kind": "portal-register", "owner": owner, "evidence": "MH08",
                      "detail": org_list["reason"]})
    route_items = {}
    for name, route in sorted(civic["routes"].items()):
        if route["state"] != "usable":
            route_items[name] = "EX-ROUTE-%s" % name.upper().replace(" ", "-").replace("/", "-")
            items.append({"id": route_items[name],
                          "kind": "blocked-route" if route["state"] == "iview-failure" else "unproven-route",
                          "owner": owner, "evidence": "MH09", "detail": route["state"]})
    items += O.local_count_items(registers, pages, rural, owner, "MH03-MH06")
    register = O.exceptions(items, today)
    claim = O.completeness_claim(register)
    mapped_units = {u for m in chains["mapped"].values() for u in m["units"] if u}
    unit_ids = [u["unit_id"] for u in roster["units"]]
    portal_ids = [o["org_id"] for o in roster["portal_orgs"]]
    queued = {o["org_id"] for o in chains["unmatched_portal"]}
    unresolved_routes = [name for name, r in civic["routes"].items() if r["state"] != "usable"]
    gap_ids = {i["id"] for i in register["items"]}
    checks = {
        "direct_change": direct_ok,
        "utility_recall": utility_ok,
        "local_comparison": local_ok,
        "roster_differences_shown": (len(versions["explained"]) + len(versions["unexplained"])
                                     == len(versions["removed"]) + len(versions["added"])
                                     and all(o in chains["mapped"] or o in queued for o in portal_ids)),
        "departments_accounted": cover["count"] == heads["count"] and
        [r["heading"] for r in cover["rows"]] == [h["mr"] for h in heads["headings"]],
        "units_accounted": all(u in mapped_units or u in chains["units_without_portal"] for u in unit_ids),
        "routes_accounted": all(route_items.get(n) in gap_ids for n in unresolved_routes)
        and all(i["owner"] and i["retest"] for i in register["items"]),
    }
    channels = {"mahatenders-direct": direct_ok, "utility-mahatransco": utility_ok, "local-registers": local_ok}
    return {"direct": direct, "utility": utility,
            "local": {"flags": registers["flags"], "pages": [pages["rows"], pages["pages"], pages["state"]],
                      "shared_names": pages["shared_names"], "lower_tier_unresolved": rural["unresolved_lower_tier"]},
            "unexplained": {"versions": versions["unexplained"], "portal_only": sorted(queued),
                            "departments_without_portal": len(chains["departments_without_portal"]),
                            "units_without_portal": chains["units_without_portal"]},
            "accounting": {"departments": cover["count"], "units": len(unit_ids), "portal_orgs": len(portal_ids),
                           "unresolved_routes": sorted(unresolved_routes),
                           "exceptions": sorted(i["id"] for i in register["items"])},
            "claim": claim, "checks": checks, "offline_pass": all(checks.values()),
            "rollback": rollback(channels, today)}
