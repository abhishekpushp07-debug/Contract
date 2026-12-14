"""B07 exit (offline): works and supply routes, a separate unit check, the Byculla event and the outage extension."""
from datetime import datetime, time, timedelta

from v3.b07 import bulletins as B
from v3.b07 import directory as D
from v3.b07 import stores as S
from v3.b07 import works as W


def rollback(failed, observed_units):
    """Rollback rule: disable only failed routes; a unit never observed is missing data, not zero tenders."""
    return {"disabled": sorted(failed),
            "missing_data": sorted(u for u, n in observed_units.items() if n is None),
            "zero_tenders": sorted(u for u, n in observed_units.items() if n == 0)}


def _extension_ok(bulletin, tenders, applied):
    """B07-exit Independent recheck: moved bids were unopened, due inside the window on its date, and keep their clock time."""
    lo, hi = time.fromisoformat(bulletin["window"]["from"]), time.fromisoformat(bulletin["window"]["to"])
    status = {t["tender"]: t["status"] for t in tenders}
    for tender, move in applied["moved"].items():
        start, end = datetime.fromisoformat(move["from"]), datetime.fromisoformat(move["to"])
        if (status[tender] != "unopened" or start.date().isoformat() != bulletin["window"]["date"]
                or not lo <= start.time() <= hi or end - start != timedelta(days=1) or end.time() != start.time()):
            return False
    for tender, kept in applied["kept"].items():
        closing = datetime.fromisoformat(kept["closing"])
        if (status[tender] == "unopened" and closing.date().isoformat() == bulletin["window"]["date"]
                and lo <= closing.time() <= hi):
            return False
    return bool(applied["moved"])


def exit_check(works_notice, works_unit, supply_notices, routes, leads, windows, index, copies, bulletin, tenders,
               observed_units):
    """B07-exit Works and supply in distinct units on working routes, one unit-first lead, one Byculla event, safe extension."""
    located = W.civil_location(works_notice)
    supply = S.stores_eligibility(supply_notices)["notices"]
    supply_units = sorted({v["unit"] for v in supply.values() if v["class"] == "stores-procurement"} - {works_unit})
    unit_leads = D.unit_leads(leads, windows, index)
    unit_first = sorted(k for k, v in unit_leads.items() if v["kind"] in ("hospital", "workshop") and v["window"])
    meeting = B.reconcile_meeting(copies)
    applied = B.apply_outage_extension(bulletin, tenders)
    checks = {"works_route": located["location"] is not None and routes["ireps-works"],
              "supply_route": bool(supply_units) and routes["ireps-stores"],
              "unit_check": bool(unit_first),
              "byculla_event": meeting["count"] == 1 and all(
                  set(e["sources"]) == {"central-railway", "ireps"} for e in meeting["events"].values()),
              "extension_eligible_only": _extension_ok(bulletin, tenders, applied)}
    failed = [r for r, ok in routes.items() if not ok]
    return {"works": {"ref": located["ref"], "location": located["location"], "unit": works_unit},
            "supply_units": supply_units, "unit_first": unit_first, "byculla": sorted(meeting["events"]),
            "moved": sorted(applied["moved"]), "kept": {t: v["reason"] for t, v in applied["kept"].items()},
            "checks": checks, "offline_pass": all(checks.values()), "rollback": rollback(failed, observed_units)}
