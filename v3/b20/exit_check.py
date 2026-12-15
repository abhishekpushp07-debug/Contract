"""B20 exit (offline): 38 Bihar district starts, a direct eProc2 notice and change, BSPTCL and Muzaffarpur cases,
and state/local register audits for UP, MP and Chhattisgarh, with failed channels withheld."""
from datetime import date

from v3.b20 import bihar, chhattisgarh, madhya, regional, uttar

REQUIRED_EPROC2 = ("list", "detail", "amendments")
UNCHECKED = ("not-observed", "outside-window")
CG_REPOST_HOSTS = {"municipal-site", "district-site"}


def _dated(text):
    try:
        return date.fromisoformat(text).isoformat() == text
    except (TypeError, ValueError):
        return False


def _eproc2_chain(q, chain):
    ops = q["operations"]
    detail_items = {i["item"] for i in ops["detail"]["items"] if i["outcome"] == "ok"}
    amend_items = {i["item"] for i in ops["amendments"]["items"] if i["outcome"] == "ok"}
    return (all(ops[o]["status"] == "verified" for o in REQUIRED_EPROC2)
            and chain["notice"]["id"] in detail_items and chain["change"]["id"] in amend_items
            and chain["change"]["tender"] == chain["notice"]["id"])


def exit_check(parts, ledger):
    """B20-exit Run every regional audit on supplied captures; withhold failed channels, keep verified districts."""
    br = parts["bihar"]
    districts = bihar.resolve_districts(br["roster"], br["observations"], br["window"])
    q = bihar.qualify_eproc2(br["probes"], br["window"])
    idx = bihar.index_bsptcl(br["invitations"], br["gem_bids"], br["events"], br["candidates"])
    coverage = bihar.change_coverage(q, idx)
    local = regional.omission_sample(br["local_sample"], br["local_feed"])
    chain_ok = _eproc2_chain(q, br["chain"])

    withheld, available = [], []
    for name, row in districts["outcomes"].items():
        if row["current"]["outcome"] == "board":
            available.append(name)
        for kind in ("current", "archive"):
            if row[kind]["outcome"] != "board":
                withheld.append(f"district:{name}:{kind}:{row[kind]['outcome']}")
    for op in bihar.OPERATIONS:
        if q["operations"][op]["status"] == "denied":
            withheld.append(f"eproc2:{op}:denied")
    if not chain_ok:
        withheld.append("eproc2:direct-chain")

    muz = districts["outcomes"]["Muzaffarpur"]
    nit46 = idx["index"]["BSPTCL|2026-27|NIT|46"]
    up = uttar.compare_registers(parts["up"]["registers"])
    mp_inv = madhya.mp_inventory(**parts["mp"]["inventory"])
    mp_rec = madhya.mp_records(parts["mp"]["notices"])
    cg_route = chhattisgarh.amendment_route(**parts["cg"]["route"])
    cg_copies = chhattisgarh.link_copies(**parts["cg"]["copies"])
    cg_reposts = {t["ref"]: t["buyer"] for t in cg_copies.values()
                  if {p["host"] for p in t["publications"]} >= CG_REPOST_HOSTS}
    cg_start, cg_end = parts["cg"]["route"]["start"], parts["cg"]["route"]["end"]
    no_site = bihar.change_coverage(q, {"index": {}})

    checks = {
        "bihar_38_districts": districts["districts"] == 38 and all(
            r[k]["outcome"] not in UNCHECKED for r in districts["outcomes"].values() for k in ("current", "archive")),
        "direct_eproc2_chain": chain_ok,
        "buyer_site_not_eproc2_coverage": bool(nit46["events"]) and all(
            coverage[k] == no_site[k] for k in ("eproc2_change_coverage", "complete_claim_allowed")),
        "bsptcl_case": (nit46["deadline"] == br["chain"]["change"]["new_deadline"]
                        and idx["index"]["BSPTCL|2026-27|NIT|35"]["status"] == "cancelled"
                        and [k for k, v in idx["index"].items() if k.startswith("GEM|") and v["status"] == "cancelled"]
                        == ["GEM|GEM/2026/B/7987573"]),
        "muzaffarpur_case": muz["current"]["outcome"] == "board" and muz["archive"]["outcome"] == "board"
        and not any(o.startswith("DRDA Muzaffarpur|") for o in local["omitted"]),
        "up_registers_audited": "state" in up["dated"] and bool(up["outside"]["state"]),
        "mp_registers_audited": not mp_inv["undated"] and mp_rec["count"] == parts["mp"]["expected_records"],
        "cg_registers_audited": bool(cg_reposts) and _dated(cg_start) and _dated(cg_end) and cg_start <= cg_end,
    }
    result = {
        "checks": checks, "offline_pass": all(checks.values()),
        "districts": {"count": districts["districts"], "checks": districts["checks"],
                      "counts": districts["counts"], "available": len(available)},
        "eproc2": {"verified": q["verified"], "not_verified": q["not_verified"],
                   "change_coverage": coverage["eproc2_change_coverage"]},
        "bsptcl": {"nit46_deadline": nit46["deadline"], "controls": idx["controls"],
                   "unseen_sample": idx["unseen_sample"]},
        "local_omissions": local["omitted"],
        "up_outside_state": up["outside"].get("state", []), "mp_records": mp_rec["count"],
        "cg_route_gaps": [g["amendment"] for g in cg_route["gaps"]], "cg_repost_buyers": cg_reposts,
        "withheld": sorted(withheld), "available_districts": sorted(available),
    }
    return result, ledger.put("b20-exit", result)
