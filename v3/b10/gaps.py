"""B10 group 5 controls: national gap review (rosters, print register, issuer confirmation, increments, gap log)."""
from v3.b10.common import Rejected, comparison, scoped_key


def reconcile(ministry, autonomous, search):
    """B10.21 Join dated ministry and autonomous lists both ways; a body missing from search keeps its dated row."""
    for lst in (ministry, autonomous):
        if not lst.get("edition"):
            raise Rejected("undated-list", source=lst.get("source"))
    if not search.get("run"):
        raise Rejected("undated-search", source=search.get("source"))
    rows = {}
    for tag, lst in (("ministry", ministry), ("autonomous", autonomous)):
        for r in lst["rows"]:
            row = rows.setdefault(r["id"], {"name": r["name"], "kind": r["kind"], "sources": []})
            row["sources"].append({"list": tag, "source": lst["source"], "edition": lst["edition"]})
    found = set(search["ids"])
    for bid, row in rows.items():
        tags = {s["list"] for s in row["sources"]}
        row["match"] = "both" if len(tags) == 2 else "%s-only" % tags.pop()
        row["search"] = "found" if bid in found else "missing-from-search"
    stray = sorted(found - set(rows))
    return {"rows": dict(sorted(rows.items())), "count": len(rows),
            "unmatched": sorted(b for b, r in rows.items() if r["match"] != "both"),
            "missing_from_search": sorted(b for b, r in rows.items() if r["search"] != "found"),
            "search_only": stray, "as_of": {"ministry": ministry["edition"], "autonomous": autonomous["edition"],
                                            "search": search["run"]}}


PRINT_KEY = ("publication", "edition", "district", "language", "issue_date", "pr_department", "pr_number")


def print_register(clippings):
    """B10.22 Key each print placement by title, edition, district, language, issue date and PR reference."""
    out = {}
    for c in sorted(clippings, key=lambda r: r["id"]):
        missing = [f for f in PRINT_KEY if not c.get(f)]
        if missing:
            raise Rejected("print-key-incomplete", clipping=c["id"], missing=missing)
        k = scoped_key("b10-print", *[c[f] for f in PRINT_KEY])
        row = out.setdefault(k, dict({f: c[f] for f in PRINT_KEY}, page=c["page"], issuer_printed=c["issuer_printed"],
                                     reference=c["reference"], printed_deadline=c["deadline"], text=c["text"],
                                     citations=[], status="lead"))
        if c["id"] not in row["citations"]:
            row["citations"].append(c["id"])
    return {"placements": out, "count": len(out),
            "titles": {t: sum(1 for r in out.values() if r["publication"] == t)
                       for t in sorted({r["publication"] for r in out.values()})}}


def confirm_print(register, issuer_registers, issuers, corrections):
    """B10.23 Issuer-confirmed placements take later issuer web corrections; unconfirmed ads stay leads with print text."""
    placements, by_tid = {}, {}
    for k, p in register["placements"].items():
        issuer = issuers.get(comparison(p["issuer_printed"]))
        reg = issuer_registers.get(issuer)
        hit = [r for r in (reg["rows"] if reg else [])
               if comparison(r["reference"]) == comparison(p["reference"]) and p["pr_number"] in r["pr_numbers"]]
        row = {"placement": k, "citations": p["citations"], "issuer": issuer, "reference": p["reference"],
               "print_text": p["text"],
               "issue_date": p["issue_date"], "printed_deadline": p["printed_deadline"],
               "deadline": p["printed_deadline"], "deadline_basis": "print"}
        if hit:
            row.update(status="confirmed", tender_id=hit[0]["tender_id"], register_edition=reg["edition"])
            by_tid.setdefault(hit[0]["tender_id"], []).append(k)
        else:
            row.update(status="lead", tender_id=None, register_edition=None)
        placements[k] = row
    applied, ignored = [], {}
    for c in sorted(corrections, key=lambda r: (r["published"], r["id"])):
        if c["source"] != "issuer":
            ignored[c["id"]] = "not-issuer"
            continue
        if c["tender_id"] not in by_tid:
            ignored[c["id"]] = "unconfirmed-target"
            continue
        later = [k for k in by_tid[c["tender_id"]] if c["published"] > placements[k]["issue_date"]]
        if not later:
            ignored[c["id"]] = "precedes-print"
            continue
        for k in later:
            placements[k].update(deadline=c["deadline"], deadline_basis=c["id"])
        applied.append(c["id"])
    return {"placements": placements, "applied": applied, "ignored": ignored,
            "confirmed": sorted(t for t in by_tid), "leads": sorted(k for k, p in placements.items()
                                                                     if p["status"] == "lead")}


def count_incremental(leads, official, existing):
    """B10.24 Leads count once per matched issuer, invitation and lot, after subtracting already verified IDs."""
    index = {}
    for o in official:
        for lot in o["lots"]:
            index[(o["issuer"], comparison(o["reference"]), lot)] = "%s|%s" % (o["tender_id"], lot)
    matched, unconfirmed = {}, []
    for lead in sorted(leads, key=lambda r: r["id"]):
        key = index.get((lead["issuer"], comparison(lead["reference"]), lead["lot"]))
        if key is None:
            unconfirmed.append(lead["id"])
            continue
        routes = matched.setdefault(key, [])
        if lead["route"] not in routes:
            routes.append(lead["route"])
    new = sorted(k for k in matched if k.split("|")[0] not in existing)
    old = sorted(k for k in matched if k.split("|")[0] in existing)
    return {"matched": {k: sorted(v) for k, v in sorted(matched.items())}, "new_verified": new,
            "already_verified": old, "unconfirmed_leads": unconfirmed,
            "counts": {"leads_in": len(leads), "new": len(new), "existing": len(old), "unconfirmed": len(unconfirmed)}}


def gap_log(inaccessible, reviews):
    """B10.25 Every inaccessible edition carries an owner, next action, review date and a quoted or explicit unknown cost."""
    rows = []
    for e in sorted(inaccessible, key=lambda r: r["edition_id"]):
        rv = reviews.get(e["edition_id"])
        if rv is None:
            raise Rejected("gap-without-review", edition=e["edition_id"])
        missing = [f for f in ("owner", "next_action", "due") if not rv.get(f)]
        if missing:
            raise Rejected("incomplete-review", edition=e["edition_id"], missing=missing)
        cost = rv.get("licence_cost")
        rows.append({"edition_id": e["edition_id"], "publication": e["publication"], "language": e["language"],
                     "district": e["district"], "reason": e["reason"], "owner": rv["owner"],
                     "next_action": rv["next_action"], "due": rv["due"],
                     "cost": "INR %d per %s" % (cost["amount_inr"], cost["period"]) if cost else "unknown",
                     "cost_basis": cost["quote_ref"] if cost else "no-quote"})
    return {"rows": rows, "count": len(rows), "unknown_costs": [r["edition_id"] for r in rows if r["cost"] == "unknown"]}


def leads_stay_leads(clippings, issuer_registers, issuers, corrections, other_leads, existing, inaccessible, reviews):
    """B10-5 An ad without issuer confirmation stays a lead and never counts as a new verified tender."""
    reg = print_register(clippings)
    conf = confirm_print(reg, issuer_registers, issuers, corrections)
    official = [{"tender_id": r["tender_id"], "issuer": issuer, "reference": r["reference"], "lots": r["lots"]}
                for issuer, ir in sorted(issuer_registers.items()) for r in ir["rows"]]
    press, held = [], []
    for k, p in sorted(conf["placements"].items()):
        if p["status"] == "confirmed":
            press.append({"id": "press:" + k[-8:], "route": "press", "issuer": p["issuer"],
                          "reference": p["reference"], "lot": "1"})
        else:
            held.append("press:" + k[-8:])
    inc = count_incremental(press + other_leads, official, existing)
    gaps = gap_log(inaccessible, reviews)
    return {"placements": {k[-8:]: [p["status"], p["tender_id"], p["deadline"]] for k, p in
                           sorted(conf["placements"].items())},
            "new_verified": inc["new_verified"], "unconfirmed_leads": sorted(held + inc["unconfirmed_leads"]),
            "counts": inc["counts"], "gaps": [[g["edition_id"], g["cost"]] for g in gaps["rows"]]}
