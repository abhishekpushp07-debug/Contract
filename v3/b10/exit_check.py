"""B10 exit (offline): reconcile buyers, sample three sectors, trace one print lead and log editions without access."""
from v3.b10 import authorities, defence, gaps, health
from v3.b10.common import Rejected


def _sector(name, run):
    try:
        return run()
    except Rejected as err:
        return {"sector": name, "status": "withheld", "reason": err.reason}


def _defence(pages, terms, at, invitation, offices):
    sampled = defence.sample_permitted(pages, terms, at)
    cite = {s["page"]: s["permission"] for s in sampled["sample"]}
    if invitation["page"] not in cite:
        raise Rejected("not-permitted", page=invitation["page"])
    rec = defence.read_mes_invitation(invitation, offices)
    return {"sector": "defence-civil", "status": "sampled", "id": rec["tender_no"], "buyer": rec["office_id"],
            "permission": cite[invitation["page"]]["rules"]}


def _education(notice, units, terms, at):
    rec = health.institutional_tender(notice, units, terms, at)
    return {"sector": "health-education", "status": "sampled", "id": rec["reference"], "buyer": rec["unit_id"],
            "permission": rec["permission"]["rules"]}


def _independent(notice, board, terms, at):
    rec = authorities.compare_board(notice, board, terms, at)
    if rec["status"] != "resolved":
        raise Rejected("own-board-%s" % rec["status"], notice=notice["id"])
    return {"sector": "independent-authority", "status": "sampled", "id": rec["reference"], "buyer": rec["unit"],
            "permission": rec["permission"]["rules"]}


def exit_check(rosters, defence_in, education_in, independent_in, print_in, gap_in):
    """B10-exit Offline exit: every check must hold, and unconfirmed or inaccessible items stay named with their status."""
    try:
        rec, roster_reason = gaps.reconcile(*rosters), None
    except Rejected as err:
        rec, roster_reason = {"rows": {}, "count": 0, "unmatched": [], "missing_from_search": []}, err.reason
    sectors = [_sector("defence-civil", lambda: _defence(*defence_in)),
               _sector("health-education", lambda: _education(*education_in)),
               _sector("independent-authority", lambda: _independent(*independent_in))]
    clippings, registers, issuers, corrections = print_in
    conf = gaps.confirm_print(gaps.print_register(clippings), registers, issuers, corrections)
    traced = sorted((p for p in conf["placements"].values() if p["status"] == "confirmed"),
                    key=lambda p: p["citations"])
    try:
        log = gaps.gap_log(*gap_in)
        documented, gap_reason = True, None
    except Rejected as err:
        log, documented, gap_reason = {"rows": []}, False, err.reason
    named = {}
    for bid in rec["unmatched"] + rec["missing_from_search"]:
        row = rec["rows"][bid]
        named[bid] = "%s/%s" % (row["match"], row["search"])
    for p in conf["placements"].values():
        if p["status"] != "confirmed":
            named["%s:%s" % (p["issuer"], p["reference"])] = "unconfirmed-lead"
    for e in gap_in[0]:
        named[e["edition_id"]] = "inaccessible: %s" % e["reason"]
    for s in sectors:
        if s["status"] != "sampled":
            named["sector:%s" % s["sector"]] = "withheld: %s" % s["reason"]
    checks = {"reconciled": roster_reason is None and bool(rec["rows"]),
              "three_sectors": sum(1 for s in sectors if s["status"] == "sampled") == 3,
              "print_traced": bool(traced), "access_gaps_documented": documented}
    trace = None
    if traced:
        t = traced[0]
        trace = {"citations": t["citations"], "issuer": t["issuer"], "tender_id": t["tender_id"],
                 "register_edition": t["register_edition"], "deadline": t["deadline"],
                 "deadline_basis": t["deadline_basis"]}
    return {"checks": checks, "offline_pass": all(checks.values()), "bodies": rec["count"], "sectors": sectors,
            "trace": trace, "gaps": [[r["edition_id"], r["language"], r["cost"]] for r in log["rows"]],
            "gap_reason": gap_reason, "roster_reason": roster_reason, "rollback": {"named": dict(sorted(named.items()))}}
