"""B09 exit (offline): one mining buyer and one utility buyer, subsidiaries and site changes traced separately."""
from v3.b09 import mining as M
from v3.b09 import ownership as O
from v3.b09 import power as P
from v3.b09.common import Rejected, decide


def exit_check(mining, energy, group, terms, at):
    """B09-exit Each buyer is checked from its own permitted notice; the live tally lists only verified entities."""
    notice, contract, site_change, registers = mining
    power_notice, packages, extensions = energy
    parent, ownership, checks = group
    rights = decide(terms, [notice, power_notice], "extract", at)
    if rights[notice["id"]]["status"] != "allow":
        raise Rejected("not-permitted", notice=notice["id"], rights=rights[notice["id"]]["reason"])
    read = M.classify_mining_notice(notice)
    sites = M.site_rows(contract)
    changed_sites = M.site_rows(site_change)
    group_reg, sub_regs = registers
    compared = M.compare_registers(group_reg, sub_regs)
    utility = P.power_notice([power_notice], terms, at)[power_notice["id"]]
    before = P.plant_extension(packages, [])
    after = P.plant_extension(packages, extensions)
    moved = sorted(k for k in after if after[k]["close"] != before[k]["close"])
    subs = O.subsidiary_routes(parent, ownership, checks)
    issuer = notice["issuer"]
    traced = subs["entities"].get(issuer, {}).get("route_check", {}).get("status") == "verified"
    checks_ = {
        "mining_notice": read["kind"] == "works" and read["procurement"] and bool(sites["worksite_districts"]),
        "utility_notice": utility["location_status"] == "stated" and utility["utility"] == power_notice["signed_by"],
        "subsidiary_traced": traced and issuer in compared["subsidiary_dates"],
        "site_changes_separate": len(moved) == 1 and changed_sites["hq"] == sites["hq"] and
        changed_sites["sites"][:len(sites["sites"])] == sites["sites"],
        "no_substitution": issuer != utility["utility"] and notice["url"].split("/")[2] != power_notice["url"].split("/")[2],
    }
    live = sorted([parent["id"]] + subs["verified"])
    return {"checks": checks_, "offline_pass": all(checks_.values()),
            "mining": {"notice": read["id"], "issuer": issuer, "kind": read["kind"],
                       "districts": sites["worksite_districts"], "after_change": changed_sites["worksite_districts"],
                       "subsidiary_only": compared["subsidiary_only"]},
            "utility": {"notice": power_notice["id"], "utility": utility["utility"], "substation": utility["substation"],
                        "district": utility["district"], "moved_close": moved},
            "rollback": {"live": live, "live_count": len(live), "withheld": subs["unverified"]}}
