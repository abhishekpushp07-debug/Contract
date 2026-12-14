"""B22 group 5 (regional): office names per parent, buyer subtotals by level, dated authority joins,
institution roles and unresolved correction channels."""
from datetime import date, timedelta

from v3.b22.common import Rejected, find, fold, government, in_window


def resolve_offices(entries, directory):
    """B22.21 Resolve each office name inside its parent government's directory; the city stays a separate column."""
    index = {}
    for row in directory:
        key = (row["parent"], fold(row["name"]))
        if key in index:
            raise Rejected("duplicate-name-in-parent", parent=row["parent"], name=row["name"])
        index[key] = row
    out = {}
    for e in sorted(entries, key=lambda e: e["entry"]):
        if not e.get("parent"):
            raise Rejected("parent-required", entry=e["entry"])
        row = index.get((e["parent"], fold(e["name"])))
        if row is None:
            raise Rejected("office-not-in-parent-directory", entry=e["entry"], parent=e["parent"])
        out[e["entry"]] = {"office": row["id"], "government": row["parent"], "name": row["name"], "city": row["city"],
                           "address": row["address"]}
    return {"resolved": out, "distinct_offices": len({r["office"] for r in out.values()})}


def buyer_subtotals(postings, registry):
    """B22.22 Distinct buyers by verified government level; boards count only in the route statistics."""
    levels, routes, unverified = {}, {}, []
    for p in sorted(postings, key=lambda p: p["id"]):
        routes[p["board"]] = routes.get(p["board"], 0) + 1
        if not p["verified"]:
            unverified.append(p["id"])
            continue
        g = government(registry, p["office"])
        cell = levels.setdefault(g["level"], {"buyers": set(), "invitations": set()})
        cell["buyers"].add(g["buyer"])
        cell["invitations"].add(p["invitation"])
    subtotals = {lvl: {"buyers": sorted(c["buyers"]), "buyer_count": len(c["buyers"]),
                       "invitations": len(c["invitations"])} for lvl, c in sorted(levels.items())}
    return {"subtotals": subtotals, "routes": dict(sorted(routes.items())), "unverified": unverified}


def _day(text):
    return date.fromisoformat(text)


def interval_flags(assignments):
    """B22.23 Per area, flag uncovered gaps and overlapping (conflicting) authority intervals."""
    gaps, conflicts = [], []
    by_area = {}
    for a in assignments:
        by_area.setdefault(a["area"], []).append(a)
    for area, rows in sorted(by_area.items()):
        rows = sorted(rows, key=lambda r: r["start"])
        for prev, nxt in zip(rows, rows[1:]):
            if prev["end"] is None or _day(nxt["start"]) <= _day(prev["end"]):
                conflicts.append({"area": area, "authorities": [prev["authority"], nxt["authority"]],
                                  "from": nxt["start"]})
            elif _day(nxt["start"]) > _day(prev["end"]) + timedelta(days=1):
                gaps.append({"area": area, "from": str(_day(prev["end"]) + timedelta(days=1)),
                             "to": str(_day(nxt["start"]) - timedelta(days=1))})
    return {"gaps": gaps, "conflicts": conflicts}


def authority_on(notices, assignments):
    """B22.23 Join each issue date to the authority effective that day; a mismatch, gap or overlap goes to review."""
    out = {}
    for n in sorted(notices, key=lambda n: n["id"]):
        covering = [a for a in assignments if a["area"] == n["area"] and a["start"] <= n["issued_on"]
                    and (a["end"] is None or n["issued_on"] <= a["end"])]
        row = {"issued_on": n["issued_on"], "recorded": n["recorded_authority"]}
        if not covering:
            row.update(status="review", reason="uncovered-date", effective=None)
        elif len(covering) > 1:
            row.update(status="review", reason="conflicting-assignments",
                       effective=sorted(a["authority"] for a in covering))
        elif covering[0]["authority"] != n["recorded_authority"]:
            row.update(status="review", reason="authority-differs-on-issue-date", effective=covering[0]["authority"],
                       evidence=covering[0]["evidence"])
        else:
            row.update(status="accepted", reason=None, effective=covering[0]["authority"],
                       evidence=covering[0]["evidence"])
        out[n["id"]] = row
    return {"notices": out, "intervals": interval_flags(assignments)}


def institution_role(invitation, registry):
    """B22.24 The signing clause fixes the purchasing institution; the bid recipient is cited when it differs."""
    purchaser = find(invitation["signing_clause"], registry, kinds={"institution"})
    if len(purchaser) != 1:
        raise Rejected("no-institution-in-signing-clause", invitation=invitation["id"], found=purchaser)
    recipient = find(invitation["recipient_clause"], registry)
    if len(recipient) != 1:
        raise Rejected("bid-recipient-not-resolved", invitation=invitation["id"], found=recipient)
    differs = recipient[0] != purchaser[0]
    citations = [{"clause": "signing", "text": invitation["signing_clause"]}]
    if differs:
        citations.append({"clause": "recipient", "text": invitation["recipient_clause"]})
    return {"purchaser": purchaser[0], "government": government(registry, purchaser[0])["government"],
            "recipient": recipient[0], "recipient_differs": differs, "citations": citations,
            "campus_address": invitation["campus_address"],
            "campus_mentions": find(invitation["campus_address"], registry)}


def institution_roles(invitations, registry):
    return {i["id"]: institution_role(i, registry) for i in sorted(invitations, key=lambda i: i["id"])}


def correction_channel_status(rows, window):
    """B22.25 Invitation and amendment checks are independent; unproven correction channels go to an exception queue."""
    offices, queue = {}, []
    for r in sorted(rows, key=lambda r: r["office"]):
        inv_ok = bool(r["invitation"]["verified_on"]) and in_window(r["invitation"]["verified_on"], window)
        corr, reason = r["corrections"], None
        if not corr.get("url"):
            reason = "no-corrections-url"
        elif not corr.get("proof"):
            reason = "no-amendment-proof"
        elif not in_window(corr["proof"]["observed_on"], window):
            reason = "proof-outside-window"
        offices[r["office"]] = {"invitation": "verified" if inv_ok else "unverified", "eligible_for_review": inv_ok,
                                "corrections": "unverified" if reason else "verified", "reason": reason}
        if reason:
            queue.append({"office": r["office"], "reason": reason})
    return {"offices": offices, "exception_queue": queue,
            "eligible": sorted(o for o, v in offices.items() if v["eligible_for_review"])}


def group_check(parts, registry):
    """B22-5 One shared Chandigarh address and identical office names still leave every authority distinct."""
    resolved = resolve_offices(parts["entries"], parts["directory"])
    subtotals = buyer_subtotals(parts["postings"], registry)
    roles = institution_roles(parts["institutions"], registry)
    addresses = {r["address"] for r in resolved["resolved"].values()}
    return {"resolved": resolved, "subtotals": subtotals, "roles": roles,
            "authorities_distinct": len(addresses) == 1 and resolved["distinct_offices"] == len(parts["entries"])
            and len(subtotals["subtotals"]) == 2 and all(r["purchaser"] == "in:univ" for r in roles.values())}
