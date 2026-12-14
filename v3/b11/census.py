"""B11 group 1 controls: Bihar departments, organisation mandates, energy companies, works agencies and delegated buyers."""
from copy import deepcopy

from v3.b11.common import Rejected


def reconcile_menu(menu, allocation, grants):
    """B11.01 Resolve menu links to legal departments via the allocation order and a grant head, never via URLs."""
    alias = {label.casefold(): dept["id"] for dept in allocation["departments"] for label in dept["labels"]}
    heads = {g["dept"]: g["head"] for g in grants}
    links, depts = {}, {}
    for item in menu:
        dept = alias.get(item["label"].casefold())
        reason = "unallocated" if dept is None else ("no-grant-head" if dept not in heads else "")
        links[item["id"]] = {"label": item["label"], "url": item["url"], "candidate": dept,
                             "dept": None if reason else dept, "state": "pending" if reason else "resolved",
                             "reason": reason}
        if not reason:
            row = depts.setdefault(dept, {"links": [], "urls": [], "grant_head": heads[dept]})
            row["links"].append(item["id"])
            row["urls"] = sorted(set(row["urls"]) | {item["url"]})
    pending = sorted(k for k, v in links.items() if v["state"] == "pending")
    return {"order": allocation["order"], "links": links, "departments": depts, "legal_count": len(depts),
            "pending": pending, "pending_candidates": sorted({links[k]["candidate"] or "?" for k in pending})}


def mandates(entries, orders, successions, spending, boards):
    """B11.02 Cite the purchase-assigning order per entry; a new name links only through a dated succession order."""
    by_entry = {o["entry"]: o["id"] for o in orders}
    succession = {s["entry"]: s for s in successions}
    seen = [(r["payee"], r["date"], r["record"]) for r in spending] + [(r["name"], r["date"], r["record"]) for r in boards]
    out, unlinked = {}, []
    for entry in entries:
        order = by_entry.get(entry["id"])
        row = {"name": entry["name"], "order": order, "mandate": "cited" if order else "unresolved",
               "history": sorted(entry["notices"]), "successor": None}
        observed = entry.get("observed_name")
        if observed and observed != entry["name"]:
            rule = succession.get(entry["id"])
            proof = sorted(rec for name, day, rec in seen if rule and name == observed and day >= rule["effective"])
            if rule and rule["to_name"] == observed and proof:
                row["successor"] = {"name": observed, "from": rule["effective"], "order": rule["order"],
                                    "confirmed_by": proof}
            else:
                unlinked.append({"entry": entry["id"], "name": observed, "reason": "no-succession-order"})
        out[entry["id"]] = row
    return {"entries": out, "cited": sum(r["mandate"] == "cited" for r in out.values()),
            "unresolved": sorted(k for k, r in out.items() if r["mandate"] == "unresolved"), "unlinked": unlinked}


def energy_register(companies, notices):
    """B11.03 Match each signed utility notice to its legal company through the purchasing division it names."""
    owner = {div: c["id"] for c in companies for div in c["divisions"]}
    register = {c["id"]: {"name": c["name"], "segment": c["segment"], "parent": c["parent"],
                          "divisions": list(c["divisions"]), "notices": []} for c in companies}
    for notice in notices:
        company = owner.get(notice["division"])
        if company is None or company != notice["header"]:
            raise Rejected("company-division-mismatch", notice=notice["id"], header=notice["header"],
                           division_owner=company)
        register[company]["notices"].append(notice["id"])
    return register


def apply_correction(invitations, orders, correction):
    """B11.03 Apply a utility correction only when invitation and order share company, purchasing division and NIT."""
    scope = (correction["company"], correction["division"], correction["nit"])
    key = "|".join(scope)
    if key not in invitations:
        raise Rejected("no-scoped-invitation", correction=correction["id"], scope=key)
    order = orders.get(correction["order"])
    if order is None or (order["company"], order["division"], order["nit"]) != scope:
        raise Rejected("order-scope-mismatch", correction=correction["id"], order=correction["order"],
                       order_company=order and order["company"], correction_company=correction["company"])
    lots = correction.get("lots") or []
    if not lots:
        raise Rejected("lot-scope-missing", correction=correction["id"])
    unknown = sorted(set(lots) - set(invitations[key]["lots"]))
    if unknown:
        raise Rejected("unknown-lot", correction=correction["id"], lots=unknown)
    out = deepcopy(invitations)
    for lot in sorted(lots):
        row = out[key]["lots"][lot]
        if any(h["correction"] == correction["id"] for h in row["history"]):
            continue
        row["history"].append({"correction": correction["id"], "order": correction["order"], "from": row["close"],
                               "to": correction["close"]})
        row["close"] = correction["close"]
    return out


def works_identities(notices, roster):
    """B11.04 Key works invitations by agency, executing division and district, never by district or NIT alone."""
    index = {(r["agency"], r["district"], r["division"]): r for r in roster}
    invitations, districts = {}, {}
    for notice in notices:
        entry = index.get((notice["agency"], notice["district"], notice["division"]))
        if entry is None:
            raise Rejected("division-not-on-roster", notice=notice["id"], agency=notice["agency"],
                           district=notice["district"])
        identity = "%s|%s|%s" % (notice["agency"], notice["division"], notice["district"])
        key = identity + "|" + notice["nit"]
        if key in invitations:
            raise Rejected("duplicate-invitation", notice=notice["id"], key=key)
        invitations[key] = {"notice": notice["id"], "kind": entry["kind"], "scheme": notice["scheme"],
                            "identity": identity}
        districts.setdefault(notice["district"], set()).add(identity)
    return {"invitations": invitations, "districts": {d: sorted(v) for d, v in sorted(districts.items())}}


def delegated_invitations(notices, delegations):
    """B11.05 Bind a delegated purchase to the office whose order is in force; receiving units stay delivery sites."""
    invitations = {}
    for notice in notices:
        live = [d["id"] for d in delegations if d["body"] == notice["body"] and d["office"] == notice["office"]
                and d["from"] <= notice["date"] and (d["to"] is None or notice["date"] <= d["to"])]
        if len(live) != 1:
            raise Rejected("no-delegation-in-force" if not live else "ambiguous-delegation", notice=notice["id"])
        key = notice["office"] + "|" + notice["reference"]
        if key in invitations:
            raise Rejected("duplicate-invitation", notice=notice["id"], key=key)
        invitations[key] = {"notice": notice["id"], "buyer": notice["office"], "body": notice["body"],
                            "delegation": live[0], "delivery_sites": sorted(notice["deliveries"])}
    return {"invitations": invitations, "buyers": sorted({v["buyer"] for v in invitations.values()}),
            "sites": sum(len(v["delivery_sites"]) for v in invitations.values())}


def state_register(menu, companies, notices, invitations, orders, correction, delegated):
    """B11-1 One state register: the Energy department owns five distinct power buyers; corrections never cross them."""
    energy = energy_register(companies, notices)
    updated = apply_correction(invitations, orders, correction)
    changed = sorted("%s#%s" % (k, lot) for k in updated for lot in updated[k]["lots"]
                     if updated[k]["lots"][lot] != invitations[k]["lots"][lot])
    power = sorted(energy)
    return {"state": "Bihar", "departments": menu["legal_count"],
            "energy_department": menu["departments"]["ENERGY"]["links"],
            "power_buyers": power, "parents": {c: energy[c]["parent"] for c in power},
            "notices": {c: energy[c]["notices"] for c in power}, "changed_lots": changed,
            "delegated_buyers": delegated["buyers"]}
