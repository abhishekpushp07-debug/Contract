"""B12 group 1 controls: budget headings, department resolution, central purchasing, power issuers and local offices."""
import re

from v3.b12.common import Rejected


def _slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.casefold()).strip("-")


def expand_headings(volume):
    """B12.01 Give every funding line its own source ID and expand each named function into a separate row."""
    rows, seen = [], set()
    for heading in volume["headings"]:
        source = "%s/%s" % (volume["source"], heading["code"])
        for name in (part.strip() for part in heading["text"].split(";")):
            if not name:
                raise Rejected("empty-function", source=source)
            if name.casefold() in seen:
                raise Rejected("function-listed-twice", source=source, function=name)
            seen.add(name.casefold())
            rows.append({"id": source + "#" + _slug(name), "source": source, "function": name,
                         "line": heading["text"]})
    shared = {}
    for row in rows:
        shared.setdefault(row["source"], []).append(row["function"])
    return {"volume": volume["source"], "edition": volume["edition"], "lines": len(volume["headings"]),
            "rows": rows, "functions": len(rows),
            "shared_lines": {k: v for k, v in sorted(shared.items()) if len(v) > 1}}


def resolve_departments(rows, allocation, export, on):
    """B12.02 A function counts as covered only with an in-force allocation and an authorised buyer code."""
    if on < allocation["effective"]:
        raise Rejected("allocation-not-in-force", order=allocation["order"], on=on)
    dept_of = {e["function"].casefold(): e["dept"] for e in allocation["entries"]}
    codes = {}
    for entry in export["codes"]:
        codes.setdefault(entry["dept"], []).append(entry["code"])
    functions, unmatched = {}, []
    for row in rows:
        dept = dept_of.get(row["function"].casefold())
        held = sorted(codes.get(dept, [])) if dept else []
        reason = "no-allocation" if dept is None else ("no-buyer-code" if not held else "")
        functions[row["id"]] = {"function": row["function"], "dept": dept, "codes": held,
                                "state": "unmatched" if reason else "covered"}
        if reason:
            unmatched.append({"row": row["id"], "function": row["function"], "reason": reason})
    covered = sorted({f["dept"] for f in functions.values() if f["state"] == "covered"})
    allocated = sorted({f["dept"] for f in functions.values() if f["dept"]})
    return {"order": allocation["order"], "export": export["id"], "functions": functions, "covered": covered,
            "covered_count": len(covered), "allocated_count": len(allocated), "unmatched": unmatched}


def central_purchases(contracts, delegations):
    """B12.03 One statewide rate contract per issuing agent; receiving units stay consignees, never extra contracts."""
    orders = {d["order"]: d for d in delegations}
    out = {}
    for rc in contracts:
        rule = orders.get(rc["clause"]["order"])
        if rule is None:
            raise Rejected("delegation-order-unknown", contract=rc["id"], order=rc["clause"]["order"])
        if rule["agency"] != rc["issuer"]:
            raise Rejected("delegation-agency-mismatch", contract=rc["id"], issuer=rc["issuer"],
                           delegated=rule["agency"])
        key = "%s|%s" % (rc["issuer"], rc["ref"])
        if key in out:
            raise Rejected("duplicate-rate-contract", contract=rc["id"], key=key)
        names = [c["unit"] for c in rc["consignees"]]
        if len(set(names)) != len(names):
            raise Rejected("consignee-listed-twice", contract=rc["id"])
        out[key] = {"contract": rc["id"], "agent": rc["issuer"], "delegation": rule["order"],
                    "clause": rc["clause"]["no"], "for": rule["for"],
                    "beneficiaries": sorted({rule["for"]} | {c["dept"] for c in rc["consignees"]}),
                    "consignees": sorted(names)}
    return {"contracts": out, "count": len(out), "agents": sorted({v["agent"] for v in out.values()}),
            "consignees": sum(len(v["consignees"]) for v in out.values())}


COVER = re.compile(r"^Issued by:\s*(.+)$", re.M)


def _company_on(relations, station, day):
    live = [r["company"] for r in relations
            if r["station"] == station and r["from"] <= day and (r["to"] is None or day <= r["to"])]
    return live[0] if len(live) == 1 else None


def station_issuers(listing, relations, covers):
    """B12.04 The legal issuer is the one named on the signed cover; a group heading is kept only as a listing label."""
    packages, companies = {}, {}
    for row in listing:
        company = _company_on(relations, row["station"], row["date"])
        if company is None:
            raise Rejected("station-undated", package=row["package"], station=row["station"])
        cover = covers.get(row["cover"])
        printed = COVER.search(cover["text"]) if cover else None
        issuer = printed.group(1).strip() if printed else None
        if issuer and issuer != company:
            raise Rejected("cover-station-mismatch", package=row["package"], cover=issuer, station_company=company)
        flags = []
        if issuer is None:
            flags.append("issuer-unsigned")
        if issuer and row["heading"] != issuer:
            flags.append("heading-differs-from-issuer")
        packages[row["package"]] = {"issuer": issuer, "station": row["station"], "station_company": company,
                                    "listed_under": row["heading"], "cover": row["cover"] if printed else None,
                                    "control": cover.get("control") if cover else None, "flags": flags}
        if issuer:
            companies.setdefault(issuer, []).append(row["package"])
    return {"packages": packages, "companies": {k: sorted(v) for k, v in sorted(companies.items())}}


def _office_code(orders, office, day):
    live = [o for o in orders if o["office"] == office and o["from"] <= day and (o["to"] is None or day <= o["to"])]
    return live[0] if len(live) == 1 else None


def jurisdictions(notices, orders, places):
    """B12.05 Attribute a notice to its issuing office's dated jurisdiction; the project place is read separately."""
    out = {}
    for notice in notices:
        if not notice["issuer"].strip():
            raise Rejected("issuer-unresolved", notice=notice["id"], address=notice["address"])
        order = _office_code(orders, notice["issuer"], notice["date"])
        if order is None:
            raise Rejected("no-jurisdiction-in-force", notice=notice["id"], office=notice["issuer"])
        place = notice["address"].split(",")[-1].strip()
        where = places.get(place)
        flags = [] if where in (None, order["code"]) else ["location-outside-issuer-jurisdiction"]
        out[notice["id"]] = {"buyer": notice["issuer"], "jurisdiction": order["code"], "order": order["order"],
                             "location": place, "location_code": where, "flags": flags}
    return out


def office_register(volume, resolved, export, central, issuers, local):
    """B12-1 Count purchasing offices by name from buyer codes, delegations, signed covers and dated jurisdictions."""
    covered = set(resolved["covered"])
    offices = {}

    def add(name, basis, ref):
        row = offices.setdefault(name, {"bases": []})
        row["bases"] = sorted(set(row["bases"]) | {"%s:%s" % (basis, ref)})

    for c in export["codes"]:
        if c["dept"] in covered:
            add(c["office"], "buyer-code", c["code"])
    for rc in central["contracts"].values():
        add(rc["agent"], "delegation", rc["delegation"])
    for company, packages in issuers["companies"].items():
        add(company, "signed-cover", ",".join(packages))
    for notice in local.values():
        add(notice["buyer"], "jurisdiction", notice["jurisdiction"])
    sources = sorted({row["source"] for row in volume["rows"]})
    clash = sorted(set(offices) & (set(sources) | {volume["volume"]}))
    if clash:
        raise Rejected("funding-volume-not-office", ids=clash)
    return {"funding_volume": volume["volume"], "heading_sources": len(sources), "functions": volume["functions"],
            "departments_covered": resolved["covered_count"], "offices": dict(sorted(offices.items())),
            "office_count": len(offices)}


def claim_office(register, claimed, volume):
    """B12-1 Refuse any attempt to register a budget volume or one of its heading lines as a purchasing office."""
    sources = {row["source"] for row in volume["rows"]} | {volume["volume"]}
    if claimed["id"] in sources:
        raise Rejected("funding-volume-not-office", ids=[claimed["id"]])
    if claimed["id"] in register["offices"]:
        return register
    out = dict(register, offices=dict(sorted(dict(register["offices"], **{claimed["id"]: claimed["row"]}).items())))
    out["office_count"] = len(out["offices"])
    return out
