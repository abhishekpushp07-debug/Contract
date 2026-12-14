"""B29 exit (offline): freeze the union of buyer registers, reconcile 36 jurisdictions and central bodies, show misses."""
from v3.b29 import frames, gaps, local, omissions
from v3.b29.common import digest


def freeze_union(fx, roster):
    """B29-exit Union of national, institutional, fiscal, local and weekly registers, frozen with its date."""
    g1, g2 = fx["g1"], fx["g2"]
    bridge = frames.bridge_frames(g1["scan"], g1["budget"], g1["candidates"])
    register = frames.institution_register(g1["rows"])
    authority = frames.spending_authorities(g1["lines"], g1["mandates"])
    lgd = local.lgd_history(g2["units"], g2["changes"], g2["publications"])
    week = gaps.weekly_diff(*fx["weeks"])
    members = {}

    def add(key, source):
        members.setdefault(key, set()).add(source)

    for no in range(1, bridge["cabinet"]["rows"] + 1):
        add("CAB-%02d" % no, "cabinet-index")
    for inst in register["institutions"]:
        add(inst["name"], "institution-register")
    for who in authority["authorities"]:
        add(who, "spending-authority")
    for key in roster["carried_forward"]:
        add(key, "roster")
    for code, unit in lgd["units"].items():
        if unit["from"] is not None:
            add(code, "lgd")
    for oid in sorted(set(fx["weeks"][0]["offices"]) | set(fx["weeks"][1]["offices"])):
        add(oid, "weekly-offices")
    rows = {k: sorted(v) for k, v in sorted(members.items())}
    return {"as_of": fx["as_of"], "count": len(rows), "digest": digest(rows),
            "by_register": {s: sum(s in v for v in rows.values()) for s in sorted({x for v in rows.values() for x in v})}}


def run(fx):
    """B29-exit Before and after repairs, independent misses and unresolved offices stay visible; scores stay frozen."""
    g1, g3 = fx["g1"], fx["g3"]
    before_roster = frames.roster_revision(g1["before"], fx["roster_after"], g1["orders"], g1["monitored"])
    after_roster = frames.roster_revision(g1["before"], fx["roster_after"], g1["orders"] + fx["repair_orders"],
                                          g1["monitored"])
    union = freeze_union(fx, before_roster)
    scan = omissions.group_check(g3)
    ledger = omissions.ledger_denominator(g3["ledger"], g3["windows"])
    reports = omissions.missing_department(g3["reports"], g3["gazette"], g3["directory"], g3["parents"])
    edition = gaps.recovery_edition(fx["audit"], fx["recovered"], "SYN-REC-2026-11")
    rec = gaps.reconcile_registers(fx["edition"], fx["registers"], "CENTRAL", fx["as_of"], fx["next_check"],
                                   "SYN reviewer role")

    def unresolved(roster):
        return sorted([r["key"] for r in roster["review"]] + roster["new_unexplained"]
                      + [k for k, v in reports.items() if not v["government_route"]])

    misses = scan["missed_at_freeze"]
    still_missing = [b for b in misses if b not in scan["recovered_late"]]
    before = {"score": scan["frozen_score"]["text"], "independent_misses": misses,
              "current_omissions": scan["current_gaps"], "ledger_misses": [m["id"] for m in ledger["candidate_misses"]],
              "unresolved_offices": unresolved(before_roster)}
    after = {"score": scan["frozen_score"]["text"], "recovered_late": scan["recovered_late"],
             "misses_open": still_missing, "audit_recovery": [r["bid"] for r in edition["rows"]],
             "unresolved_offices": unresolved(after_roster),
             "retests": [{"item": b, "next_check": fx["next_check"]} for b in still_missing]}
    statement = "withheld" if rec["overall"]["percentage"] is None else "limited"
    return {"union": union, "reconciliation": {"rows": rec["row_count"], "counts": rec["counts"],
                                               "percentage": rec["overall"]["percentage"],
                                               "unknown": rec["overall"]["codes"]},
            "before": before, "after": after, "national_statement": statement}
