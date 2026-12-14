"""B05 group 5 controls: board-versus-CPPP omissions, circulars, two-division lists, mirrors and gap requests."""
from v3.b05.common import Rejected, comparison, digest, scoped_key
from v3.b05.epublish import classify_document
from v3.b05.field_offices import scope_reference


def reconcile_board(board, cppp, period):
    """B05.21 Freeze board and CPPP IDs for one period and name each board-only invitation as an omission."""
    def inside(item):
        return period[0] <= item["date"] <= period[1]
    b = {comparison(i["ref"]): i for i in board["items"] if inside(i)}
    c = {comparison(i["ref"]): i for i in cppp["items"] if inside(i)}
    frozen = {"period": list(period), "board_ids": sorted(b), "cppp_ids": sorted(c),
              "board_digest": digest(sorted(b)), "cppp_digest": digest(sorted(c))}
    omissions = [{"ref": r, "url": b[r]["url"], "office": board["office"], "observed_at": board["observed_at"],
                  "status": "missing-on-cppp"} for r in sorted(set(b) - set(c))]
    return {"frozen": frozen, "both": sorted(set(b) & set(c)), "board_only": omissions,
            "cppp_only": sorted(set(c) - set(b)), "outside_period": sorted(comparison(i["ref"]) for i in board["items"]
                                                                          if not inside(i))}


def ministry_count(documents):
    """B05.22 Count only documents that solicit an offer; circulars are tagged by number, date and topic."""
    tenders, circulars, others = [], [], []
    for d in documents:
        c = classify_document(d, d["issuer_name"])
        if c["class"] == "tender":
            tenders.append(d["name"])
        elif c["class"] == "circular":
            circulars.append({k: c[k] for k in ("name", "circular_no", "policy_date", "topics", "missing")})
        else:
            others.append(c)
    return {"open_opportunities": len(tenders), "tenders": tenders, "circulars": circulars, "others": others}


def reconcile_divisions(tree, lists, observed, issued):
    """B05.23 Compare each division only against its own dated office list; lists must fit their own office."""
    if len({l["state"] for l in lists}) != len(lists):
        raise Rejected("same-state", lists=[l["list_id"] for l in lists])
    wrong = sorted(l["division"] for l in lists
                   if any(scope_reference(tree, ref, issued[l["division"]])["office"] != l["division"]
                          for ref in l["ids"]))
    if wrong:
        raise Rejected("list-office-mismatch", divisions=wrong)
    out = {}
    for l in lists:
        seen = {comparison(r) for r in observed.get(l["division"], [])}
        listed = [comparison(r) for r in l["ids"]]
        out[l["division"]] = {"list": l["list_id"], "state": l["state"], "dated": l["dated"],
                              "listed": len(listed), "missing": sorted(set(listed) - seen),
                              "unlisted": sorted(seen - set(listed))}
    return out


def merge_mirrors(records):
    """B05.24 One opportunity per issuer, scoped NIT and package; each distinct URL is a further citation."""
    opps = {}
    for r in sorted(records, key=lambda r: (r["date"], r["url"])):
        key = scoped_key("opp", r["issuer"], comparison(r["nit"]), r["package"])
        o = opps.setdefault(key, {"issuer": r["issuer"], "nit": comparison(r["nit"]), "package": r["package"],
                                  "original": None, "citations": []})
        if r["source"] == "office" and o["original"] is None:
            o["original"] = r["url"]
        if r["url"] not in [c["url"] for c in o["citations"]]:
            o["citations"].append({"url": r["url"], "source": r["source"], "date": r["date"]})
    return {"count": len(opps), "opportunities": opps,
            "mirrors_without_original": sorted(k for k, o in opps.items() if o["original"] is None)}


PUBLIC_FIELDS = {"reference", "work_title", "nit_date", "bid_close", "package", "estimated_cost", "office_code"}


def _intervals(months, missing):
    runs, current = [], None
    for m in months:
        if m in missing:
            current = [m, m] if current is None else [current[0], m]
        elif current is not None:
            runs.append(current)
            current = None
    return runs + ([current] if current else [])


def gap_request(observed, months, fields):
    """B05.25 Draft, never send, a scoped public-export request naming unresolved offices and missing intervals."""
    bad = sorted(f for f in fields if f not in PUBLIC_FIELDS)
    if bad:
        raise Rejected("non-public-field", fields=bad)
    offices = []
    for code in sorted(observed):
        missing = [m for m in months if m not in observed[code]]
        if missing:
            offices.append({"office": code, "missing": _intervals(months, set(missing)), "months": len(missing)})
    return {"status": "draft-unsent", "sent": False, "recipient": None, "period": [months[0], months[-1]],
            "offices": offices, "fields": list(fields),
            "verified": sorted(c for c in observed if all(m in observed[c] for m in months))}


def department_gaps(departments, observations):
    """B05-5 Every department in the directory is either observed with a count or listed by name as a gap."""
    observed, gaps = {}, []
    for d in departments:
        rows = observations.get(d["id"])
        if rows:
            observed[d["id"]] = len(rows)
        else:
            gaps.append({"department": d["id"], "name": d["name"], "reason": "unobserved" if rows is None
                         else "observed-empty-unconfirmed"})
    return {"observed": observed, "gaps": gaps, "named": len(observed) + len(gaps) == len(departments),
            "coverage": "%d of %d observed" % (len(observed), len(departments))}
