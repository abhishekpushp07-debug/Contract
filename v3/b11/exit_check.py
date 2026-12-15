"""B11-exit Offline exit wiring: one register over all group controls with every open exception."""
from v3.b11 import boards as Bd
from v3.b11 import census as C
from v3.b11 import eproc2 as E
from v3.b11 import fixtures as F
from v3.b11 import holdout as H
from v3.b11 import records as R


def exit_register(menu, mandate, table, entry, extension, checklist, local):
    """B11-exit Offline exit register: every department, unit and open route with each exception once."""
    register = [{"kind": "department", "id": d, "status": r["status"], "flags": r["flags"]}
                for d, r in sorted(table["rows"].items())]
    register += [{"kind": "unit", "id": u, "status": r["mandate"], "successor": (r["successor"] or {}).get("name")}
                 for u, r in sorted(mandate["entries"].items())]
    exceptions = [{"kind": "menu-link", "id": k, "reason": menu["links"][k]["reason"]} for k in menu["pending"]]
    exceptions += [{"kind": "unit", "id": u, "reason": "no-assigning-order"} for u in mandate["unresolved"]]
    exceptions += [{"kind": "unit-name", "id": u["entry"], "reason": u["reason"]} for u in mandate["unlinked"]]
    exceptions += [{"kind": "district-route", "id": k, "reason": c["state"]}
                   for k, c in sorted(checklist["cells"].items()) if c["state"] != "covered"]
    exceptions += [{"kind": "eproc2-route", "id": g["route"], "reason": g["reason"]}
                   for g in entry["gaps"] if g["closed_at"] is None]
    exceptions += [{"kind": "department", "id": d, "reason": "limited:" + ",".join(table["rows"][d]["flags"])}
                   for d in table["limited"]]
    exceptions += [{"kind": "department", "id": d, "reason": "no-evidence"} for d in table["no-evidence"]]
    chain = table["phase_chain"] and entry["state"] == "reachable"
    return {"direct_chain": chain, "chain_departments": table["full"],
            "utility": {"changed_lots": extension["changed_lots"], "late_alert": extension["timeline"]["late_alert"],
                        "lead_min": extension["timeline"]["publication_lead_min"],
                        "bids_changed": extension["bids_changed"]},
            "district": dict(checklist["counts"], total=checklist["total"]),
            "municipal": sorted("%s:%s" % (v["kind"], k) for k, v in local["authorities"].items()),
            "accounted": {"departments": len(table["rows"]), "units": len(mandate["entries"]),
                          "routes": checklist["total"] + len({c["route"] for c in entry["checks"]})},
            "register": register, "exceptions": exceptions,
            "verdict": "chain-and-cross-checks" if chain else "limited"}


def run(drop_direct=False, gap=False):
    """B11-exit Wire the synthetic fixtures through every group control and build the exit register."""
    menu = C.reconcile_menu(F.menu(), F.allocation(), F.grants())
    mandate = C.mandates(F.org_entries(), F.purchase_orders(), F.SUCCESSIONS, F.SPENDING, F.BOARDS)
    table = H.department_table(sorted(menu["departments"]), F.CALLS, F.revisions(drop_direct), F.LOCAL_CHECKS,
                               F.MISSED)
    entry = E.entry_check(F.entry_history(), F.entry_check(), F.INSTRUCTIONS)
    if gap:
        entry = E.entry_check(entry, F.entry_check(503, "2026-12-14T11:00"), F.INSTRUCTIONS)
    extension = R.reconstruct_extension(F.invitations(), F.UTILITY_ORDERS, F.correction(), F.timeline(), F.gem_bids(),
                                        F.CANCELLATION, F.marketplace(), F.SCAN, F.listing(), F.NOW)
    checklist = Bd.district_checklist(F.DISTRICTS, F.district_paths())
    local = Bd.local_authorities(F.local_notices(), F.LOCAL_CODES)
    return exit_register(menu, mandate, table, entry, extension, checklist, local)
