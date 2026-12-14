"""B06 exit (offline): separate bid and buyer comparisons, open NPL disputes, one change, one auction link, public-only limits."""
from v3.b06 import channel as C
from v3.b06 import field_audit as A
from v3.b06 import fixtures as F
from v3.b06 import lifecycle_src as L


def collection_decision(route_row, rights_status, last_metadata):
    """B06-exit rollback: stop collecting on a restricted route and keep the last verified public metadata."""
    reasons = []
    if route_row["state"] != "ok":
        reasons.append("route-" + (route_row["reason"] or route_row["state"]))
    if rights_status != "allow":
        reasons.append("rights-" + rights_status)
    if reasons:
        return {"collect": False, "state": "stopped", "reasons": reasons,
                "metadata": last_metadata, "metadata_as_of": route_row["last_success"]}
    return {"collect": True, "state": "running", "reasons": [], "metadata": last_metadata,
            "metadata_as_of": route_row["last_success"]}


def exit_check(board, rights_status, last_metadata, primary=()):
    """B06-exit Run each comparison on its own inputs and report whether every offline condition holds."""
    bid_cmp = C.compare_copies(F.copy_rows(stale=True))[F.COPY_BID]
    buyer_cmp = {"irel": C.pair_references([F.irel_entry()])["pairs"],
                 "local": A.reconcile_local(F.LOCAL_NOTICES[0], F.local_registers(neighbour=True))}
    compared = A.compare_readings(F.npl_readings())
    npl = A.resolve(compared, A.control_evidence(compared, F.NPL_CONTROLS) + list(primary))
    change = L.apply_corrigenda(F.CORR_BIDS, F.corrigendum_rows())
    held_ext = L.effective_deadline(F.EXT_BID, F.EXT_CLOSE, F.EXT_CLAUSE, [F.participation()])
    stages = L.lifecycle_stages(F.lifecycle_records())
    uses = C.data_use(F.gem_terms(storage=False), F.GEM_ASSETS, F.USES, F.AT, F.ACTIONS)["bid-pdf"]
    bulk = C.bulk_request(F.gem_terms(storage=False), F.BID_ROUTE, F.AT)
    rollback = {rid: collection_decision(row, rights_status.get(rid, "pending"), last_metadata.get(rid))
                for rid, row in sorted(board.items())}
    checks = {
        "bid_comparison": bid_cmp["disputed"] == ["closes_at"] and bid_cmp["inherited_discrepancies"] == ["cppp-mirror"],
        "buyer_comparison": bool(buyer_cmp["irel"]) and buyer_cmp["local"]["status"] == "reconciled",
        "npl_open": npl["disputed"] == [b for b in F.NPL_DISPUTED if b not in {p["bid"] for p in primary}],
        "change_applied": len(change["applied"]) == 3 and held_ext["deadline"] == F.EXT_CLOSE,
        "auction_link": [s["stage"] for s in stages["stages"][F.LC_BID]] == ["bid", "reverse_auction"]
        and stages["unique_invitations"] == 2,
        "public_only": uses["view"]["status"] == "allow"
        and all(uses[u]["status"] != "allow" for u in ("retention", "reuse"))
        and all(not v.startswith("allow") for v in bulk.values()),
    }
    return {"bid_comparison": {"disputed": bid_cmp["disputed"], "inherited": bid_cmp["inherited_discrepancies"]},
            "buyer_comparison": {"irel": sorted(buyer_cmp["irel"]), "local": buyer_cmp["local"]["authority"]},
            "npl": {"disputed": npl["disputed"], "refused": len(npl["refused"]),
                    "resolved": sorted(b for b, v in npl["bids"].items() if v["state"] == "resolved")},
            "change": [(a["bid"], a["field"]) for a in change["applied"]], "extension": held_ext["condition"],
            "auction": stages["stages"][F.LC_BID], "limits": {u: d["status"] for u, d in uses.items()},
            "bulk": bulk, "rollback": rollback, "checks": checks, "offline_pass": all(checks.values())}
