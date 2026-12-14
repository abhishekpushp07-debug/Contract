"""B14 exit (offline): a direct chain, a separately traced term change, a reconciled health case and full accounting."""
from v3.b14 import health as H
from v3.b14 import mptenders as M
from v3.b14 import omissions as O
from v3.b14 import sectors as S
from v3.b14 import terms as T
from v3.b14.common import Rejected, after_days


def rollback(channels, today, days=14):
    """Rollback rule: disable only failed channels, keep confirmed history, and log each gap with a retest date."""
    failed = sorted(c for c, ok in channels.items() if not ok)
    return {"disabled": failed, "kept": sorted(c for c, ok in channels.items() if ok),
            "gaps": [{"channel": c, "retest": after_days(today, days)} for c in failed]}


def exit_check(chain, term, health, account, today):
    """B14-exit Each part is checked by its own control; departments, delegated units and route gaps all reconcile."""
    view = M.read_org_table(chain["org_page"])
    traced = M.trace_rfp(chain["notices"], chain["listing"])[chain["notice"]]
    locations = {r["tender_id"] for r in chain["loc_view"]["rows"]}
    direct = (view["state"] == "listed" and chain["organisation"] in view["roster"] and traced["state"] == "traced"
              and traced["tender_id"] in locations)
    try:
        applied = T.apply_event({"terms": {}, "events": []}, term["eoi"], term["correction"], term["fields"],
                                term["probe"])
        changed = applied["events"][0]["fields"]
        term_ok = "closing" in changed and "clause 19(i)" in changed and len(applied["events"]) == 1
    except Rejected as err:
        applied, changed, term_ok = None, err.reason, False
    catalogue = H.catalogue(health["sections"])
    status = O.active_status(health["dates"], health["signed"], health["now"])
    health_ok = all(t in status and status[t]["state"] != "unknown" for t in catalogue["tenders"])
    departments = account["departments"]
    audit = O.audit_links(departments, account["observations"])
    local = S.local_roster(account["registers"], account["local_orders"], account["as_of"])
    register = O.exceptions(departments, account["routes"], account["portal_orgs"], account["aliases"], audit,
                            account["attachments"], account["owners"], today, local=local)
    flagged = {e["id"] for e in register["exceptions"]}
    clean = {c for c in departments if audit["links"][c]["verdict"] == "ok" and account["routes"].get(c)}
    units = {code: entry for block in local.values() for code, entry in block["entries"].items()}
    gaps = [e for e in register["exceptions"] if e["kind"] == "route-gap"]
    checks = {"direct_chain": direct, "term_change": term_ok, "health_reconciled": health_ok,
              "departments_accounted": not (clean & flagged) and all(c in clean or c in flagged for c in departments),
              "units_accounted": all(u["parent"] or c in flagged for c, u in units.items()),
              "routes_owned": all(g["owner"] and g["retest"] for g in gaps)}
    channels = {"mp-tenders-org": direct, "mp07-correction": term_ok, "mp05-health": health_ok}
    return {"chain": {"tender_id": traced["tender_id"], "roster_state": view["state"]},
            "term": {"fields": changed, "probe": applied["probe"] if applied else None},
            "health": {t: status[t]["state"] for t in catalogue["tenders"] if t in status},
            "accounting": {"departments": len(departments), "flagged_departments": len(flagged & set(departments)),
                           "units": len(units), "units_missing_parent": sorted(c for c, u in units.items()
                                                                               if not u["parent"]),
                           "route_gaps": [g["id"] for g in gaps], "exceptions": register["counts"]},
            "checks": checks, "offline_pass": all(checks.values()), "rollback": rollback(channels, today)}
