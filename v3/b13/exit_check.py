"""B13 exit (offline): direct UP tender and change, ad-first audit, physical bid control and unresolved roster register."""
from v3.b13 import allocations as A
from v3.b13 import chains as C
from v3.b13 import fixtures as F
from v3.b13 import omissions as O
from v3.b13 import publicity as P
from v3.b13.common import ref


def ad_first_audit(ad, logos, records):
    """B13-exit Start from the advertisement: issuer authority, its parent and the eTender record it cites."""
    authority = next((r for r in logos["logos"].values() if r["authority"] == ad["issuer_code"]), None)
    hits = [r for r in records if ref(r["reference"]) == ref(ad["reference"])]
    record = hits[0] if len(hits) == 1 else None
    close = {"ad": ad["bid_close"], "etender": record.get("close") if record else None}
    return {"ad": ad["id"], "authority": authority["authority"] if authority else None,
            "department": authority["parent"] if authority else None,
            "etender": record["tender_id"] if record else None, "close": close,
            "close_state": ("consistent" if close["ad"] and close["ad"] == close["etender"] else
                            "differs" if close["ad"] and close["etender"] else "incomplete"),
            "state": "matched" if record and authority else "ad-only"}


def exit_register(inventory, logos, lots, audit, physical, channels, index, local, coverage, report):
    """B13-exit Account for every department, delegated unit and unresolved route; each exception is listed once."""
    changed = sorted(k for k, lot in lots["lots"].items() if any(r["kind"] == "corrigendum" for r in lot["revisions"]))
    register = [{"kind": "department", "id": d, "status": "reconciled" if d in inventory["departments"] else "open"}
                for d in F.DEPARTMENTS]
    register += [{"kind": "authority", "id": r["authority"], "status": r["state"]}
                 for _, r in sorted(logos["logos"].items())]
    register += [{"kind": "local-body", "id": b["id"], "status": "sampled" if any(
        s["body"] == b["id"] for s in local["sample"].values()) else "listed"} for b in F.LOCAL_REGISTER["bodies"]]
    exceptions = [{"kind": "channel", "id": "%s:%s" % (g["authority"], g["channel"]), "reason": g["reason"]}
                  for g in channels["gaps"]]
    exceptions += [{"kind": "index", "id": q["ref"], "reason": q["reason"]} for q in index["queue"]]
    exceptions += [{"kind": "sector-office", "id": o, "reason": "dated-exception"}
                   for s in coverage["sectors"].values() for o in s["exception"]]
    exceptions += [{"kind": "sector-office", "id": v["office"], "reason": v["reason"]} for v in coverage["violations"]]
    exceptions += [{"kind": "local-tier", "id": t, "reason": s["state"]}
                   for t, s in local["sample"].items() if s["state"] != "verified"]
    exceptions += [{"kind": src, "id": row["row"], "reason": row["reason"]}
                   for src, rows in sorted(report["unmatched"].items()) for row in rows]
    direct = bool(changed)
    verdict = "chain-audit-and-physical" if direct and audit["state"] == "matched" and physical["queue"] == "sealed" \
        else "limited"
    return {"direct": {"tender": F.TENDER, "changed_lots": changed, "alerts": [a["lot"] for a in lots["alerts"]]},
            "ad_first": audit, "physical": {"ad": physical["id"], "mode": physical["submission_mode"],
                                            "queue": physical["queue"], "bid_close": physical["bid_close"]},
            "roster_differences": {k: len(v) for k, v in report["unmatched"].items()},
            "department_count": report["department_count"],
            "accounted": {"departments": len(F.DEPARTMENTS), "authorities": len(logos["logos"]),
                          "local_bodies": len(F.LOCAL_REGISTER["bodies"]),
                          "routes": 3 * len(channels["authorities"]) + 1 + len(F.SECTOR_CHECKLIST["offices"])},
            "register": register, "exceptions": exceptions, "verdict": verdict}


def run(drop_change=False, physical_online=False):
    """B13-exit Wire the synthetic fixtures through the group controls and build the exit register."""
    inventory = A.portfolio_inventory(F.portfolios(), F.ORDERS, F.DEPARTMENTS, F.AS_OF)
    captured = A.capture_filters(F.options())
    classes = A.classify_filters(captured, F.roster(), F.GENERIC)
    crosswalk = A.grant_crosswalk(F.grants(), F.grant_mappings(), F.ORDERS, F.AS_OF)
    logos = A.trace_logos(F.logos(), F.MASTHEADS, F.AUTHORITY_DIRECTORY)
    lots = C.lot_states(F.lot_events(drop_change=drop_change), F.NOW)
    ads = F.ads()
    if physical_online:
        ads[1]["text"] = "Bids shall be submitted online only. Last date of submission 08-12-2026 03:00 PM."
    audit = ad_first_audit(P.ad_metadata(ads[0]), logos, F.ETENDER_RECORDS)
    physical = P.ad_metadata(ads[1])
    channels = P.authority_channels(F.authority_sites())
    index = O.reconcile_index(F.CURRENT_INDEX, F.ARCHIVE_INDEX, F.homepage_links(insert_eoi=True))
    local = P.sample_local_bodies(F.LOCAL_REGISTER, F.local_notices(), F.LOCAL_TIERS)
    coverage = O.sector_coverage(F.SECTOR_CHECKLIST, F.sector_channels(), F.SECTOR_EXCEPTIONS)
    report = O.unmatched_report(inventory, classes, crosswalk, F.PORTAL_ORGS, F.AS_OF)
    return exit_register(inventory, logos, lots, audit, physical, channels, index, local, coverage, report)
