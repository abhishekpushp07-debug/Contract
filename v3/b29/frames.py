"""B29 group 1 controls: Cabinet-budget bridge, institution register, spending authorities, shared demands, rosters."""
from v3.b01.national import freeze_cabinet_index  # reuse the B01 94-entry Cabinet index freeze
from v3.b29.common import Rejected, digest, norm, overlaps

BUDGET_COUNT = 102
EXPLICIT_BASES = ("allocation-rule-cites-demand", "demand-names-department", "grant-note")
INSTITUTIONAL = ("commission", "constitutional", "judicial", "legislative")
SPENDING_ROLES = ("capital", "purchase", "works")
FISCAL_ROLES = ("interest", "loan-repayment", "transfer")
OPEN = "9999-12-31"


# B29.01 -----------------------------------------------------------------------------------------------
def bridge_frames(scan, budget, candidates):
    """B29.01 Keep the Cabinet index and budget demands apart; link them only by explicit candidate pairs."""
    index = freeze_cabinet_index(scan, [])
    entries = [e["no"] for e in index["entries"]]
    demands = [d["no"] for d in budget["demands"]]
    if sorted(demands) != list(range(1, BUDGET_COUNT + 1)):
        raise Rejected("budget-numbers", count=len(demands))
    seen, by_entry, by_demand = set(), {}, {}
    for pair in candidates:
        e, d = pair["entry"], pair["demand"]
        if e not in entries:
            raise Rejected("unknown-cabinet-entry", entry=e)
        if d not in demands:
            raise Rejected("unknown-budget-demand", demand=d)
        if pair.get("basis") not in EXPLICIT_BASES:
            raise Rejected("implicit-pairing", entry=e, demand=d, basis=pair.get("basis"))
        if (e, d) in seen:
            raise Rejected("duplicate-candidate", entry=e, demand=d)
        seen.add((e, d))
        by_entry.setdefault(e, []).append(d)
        by_demand.setdefault(d, []).append(e)

    def side(keys, linked, rows):  # each side reconciles to its own count: linked + unlinked == rows
        return {"rows": rows, "linked": len(linked), "unlinked": sorted(set(keys) - set(linked))}

    links = sorted(seen)
    return {"cabinet": dict(side(entries, by_entry, len(entries)), edition=scan["edition"]),
            "budget": dict(side(demands, by_demand, len(demands)), edition=budget["edition"]),
            "links": len(links),
            "one_to_many": {e: sorted(ds) for e, ds in sorted(by_entry.items()) if len(ds) > 1},
            "many_to_one": {d: sorted(es) for d, es in sorted(by_demand.items()) if len(es) > 1},
            "status": "candidate-links", "authority_proven": False, "bridge_digest": digest(links)}


# B29.02 -----------------------------------------------------------------------------------------------
def institution_register(rows):
    """B29.02 Institutions go to their own register; a parent needs a documented link, never a neighbouring row."""
    ministries, institutions, flags = {}, [], []
    for pos, row in enumerate(rows):
        if row["directory"] == "executive":
            ministries.setdefault(row["ministry"], []).append(row["name"])
            continue
        if row["directory"] not in INSTITUTIONAL:
            raise Rejected("unknown-directory", name=row["name"], directory=row["directory"])
        link = row.get("parent_link")
        if link is not None and not link.get("document"):
            raise Rejected("parent-link-undocumented", name=row["name"])
        institutions.append({"name": row["name"], "directory": row["directory"],
                             "parent": link["parent"] if link else None,
                             "parent_document": link["document"] if link else None,
                             "route": "documented-parent" if link else "own-institution"})
        neighbours = [rows[i] for i in (pos - 1, pos + 1) if 0 <= i < len(rows)]
        for near in neighbours:
            if near["directory"] == "executive" and not link:
                flags.append({"name": row["name"], "beside": near["ministry"], "action": "ignored-proximity"})
    return {"ministries": {m: sorted(v) for m, v in sorted(ministries.items())},
            "institutions": sorted(institutions, key=lambda i: i["name"]),
            "proximity_flags": sorted(flags, key=lambda f: (f["name"], f["beside"]))}


# B29.03 -----------------------------------------------------------------------------------------------
def spending_authorities(lines, mandates):
    """B29.03 Count distinct buyers only from spending lines with a documented contracting mandate."""
    counted, excluded, review = {}, [], []
    for line in lines:
        role, who = line["role"], line["authority"]
        if role in FISCAL_ROLES:
            excluded.append({"line": line["line"], "authority": who, "reason": role + "-not-spending"})
        elif role not in SPENDING_ROLES:
            raise Rejected("unknown-role", line=line["line"], role=role)
        elif who not in mandates:
            review.append({"line": line["line"], "authority": who, "reason": "mandate-unproven"})
        else:
            counted.setdefault(who, []).append(line["line"])
    return {"denominator": len(counted),
            "authorities": {a: {"kind": mandates[a]["kind"], "lines": sorted(ls), "mandate": mandates[a]["document"]}
                            for a, ls in sorted(counted.items())},
            "excluded": sorted(excluded, key=lambda x: x["line"]), "review": sorted(review, key=lambda x: x["line"])}


# B29.04 -----------------------------------------------------------------------------------------------
def _intersect(*windows):
    start = max(w[0] for w in windows)
    end = min(w[1] or OPEN for w in windows)
    return (start, None if end == OPEN else end) if start < end else None


def shared_demands(allocations, treasury, tenants):
    """B29.04 Intersect allocation, treasury and tenant dates; two departments on one head at once need a split."""
    alloc = {}
    for a in allocations:
        alloc.setdefault(a["dept"], []).append((a["from"], a["to"]))
    tenant = {}
    for t in tenants:
        tenant.setdefault(t["dept"], []).append((t["from"], t["to"], t["tenant"]))
    heads, unpublished = {}, []
    for row in treasury:
        spans = [(w, (tf, tt), name) for w in alloc.get(row["dept"], []) for tf, tt, name in tenant.get(row["dept"], [])]
        hits = [(_intersect((row["from"], row["to"]), w, t), name) for w, t, name in spans]
        hits = [(h, name) for h, name in hits if h]
        if not hits:
            unpublished.append({"demand": row["demand"], "dept": row["dept"]})
        for (start, end), name in hits:
            heads.setdefault(row["demand"], []).append({"dept": row["dept"], "tenant": name, "from": start, "to": end})
    splits = []
    for demand, rows in sorted(heads.items()):
        rows.sort(key=lambda r: (r["from"], r["dept"]))
        for i, a in enumerate(rows):
            for b in rows[i + 1:]:
                if a["dept"] != b["dept"] and overlaps(a["from"], a["to"], b["from"], b["to"]):
                    splits.append({"demand": demand, "departments": sorted([a["dept"], b["dept"]]),
                                   "from": max(a["from"], b["from"]), "status": "review-split"})
    return {"heads": {d: rows for d, rows in sorted(heads.items())}, "splits": splits,
            "unpublished": sorted(unpublished, key=lambda u: (u["demand"], u["dept"]))}


# B29.05 -----------------------------------------------------------------------------------------------
def roster_revision(before, after, orders, monitored):
    """B29.05 Freeze both denominators; a predecessor without a succession order stays in review, not erased."""
    old, new = set(before["offices"]), set(after["offices"])
    succeeded, explained = {}, set()
    for order in orders:
        if not set(order["to"]) <= new:
            raise Rejected("successor-not-in-roster", order=order["order"])
        for key in order["from"]:
            succeeded[key] = {"successors": sorted(order["to"]), "order": order["order"], "effective": order["effective"]}
        explained |= set(order["to"])
    review = [{"key": k, "name": before["offices"][k], "monitored": k in monitored, "reason": "unresolved-predecessor"}
              for k in sorted(old - new - set(succeeded))]
    carried = sorted(new | {r["key"] for r in review})
    return {"before": {"edition": before["edition"], "count": len(old), "keys_digest": digest(sorted(old))},
            "after": {"edition": after["edition"], "count": len(new), "keys_digest": digest(sorted(new))},
            "succeeded": dict(sorted(succeeded.items())), "review": review,
            "new_unexplained": sorted(new - old - explained), "carried_forward": carried,
            "carried_count": len(carried)}


# B29-1 ------------------------------------------------------------------------------------------------
def group_check(fx):
    """B29-1 Keep institutions and fiscal lines out of the ministry frame; links stay candidates until proven."""
    bridge = bridge_frames(fx["scan"], fx["budget"], fx["candidates"])
    register = institution_register(fx["rows"])
    authority = spending_authorities(fx["lines"], fx["mandates"])
    heads = shared_demands(fx["allocations"], fx["treasury"], fx["tenants"])
    roster = roster_revision(fx["before"], fx["after"], fx["orders"], fx["monitored"])
    departments = {norm(d) for names in register["ministries"].values() for d in names}
    leaked = sorted(i["name"] for i in register["institutions"]
                    if (i["parent"] and not i["parent_document"]) or norm(i["name"]) in departments)
    return {"ministry_frame": {"cabinet_rows": bridge["cabinet"]["rows"], "ministries": sorted(register["ministries"])},
            "fiscal_frame": {"budget_lines": bridge["budget"]["rows"], "links": bridge["links"],
                             "excluded_lines": [x["line"] for x in authority["excluded"]]},
            "institutions": [(i["name"], i["route"]) for i in register["institutions"]],
            "institutions_leaked_to_ministries": leaked,
            "buyer_denominator": authority["denominator"], "splits": heads["splits"],
            "roster_review": [r["key"] for r in roster["review"]], "carried_count": roster["carried_count"],
            "proof_status": "candidate-links; institutional status and spending authority unproven"}
