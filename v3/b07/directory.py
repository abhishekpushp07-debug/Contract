"""B07 group 1 controls: Railway Board and zones, dated division rosters, workshops, rail PSUs and metros, unit leads."""
from v3.b07.common import Rejected, comparison, scoped_key

BUYER_KINDS = ("railway-psu", "metro")


def _fold(text):
    return " ".join(text.casefold().split())


def assign_issuer(orgs, offices, copies):
    """B07.01 Each copy takes the issuing office named in its text; a Board masthead only marks a linked Board copy."""
    org_by_name = {_fold(o["name"]): o for o in orgs}
    org_by_id = {o["id"]: o for o in orgs}
    out = {}
    for copy in copies:
        named = [o for o in offices if _fold(o["name"]) in _fold(copy["issuer_line"])]
        if len(named) != 1:
            raise Rejected("unknown-issuer", copy=copy["copy"], matches=sorted(o["id"] for o in named))
        office = named[0]
        masthead = org_by_name.get(_fold(copy["masthead"]))
        if masthead is None:
            raise Rejected("unknown-masthead", copy=copy["copy"])
        ref = comparison(copy["ref"])
        entry = out.setdefault(ref, {"issuer": office["id"], "org": office["org"],
                                     "org_kind": org_by_id[office["org"]]["kind"], "copies": [],
                                     "board_copies": [], "mastheads": {}})
        if entry["issuer"] != office["id"]:
            raise Rejected("issuer-conflict", ref=ref, issuers=sorted([entry["issuer"], office["id"]]))
        entry["copies"].append(copy["copy"])
        entry["mastheads"][copy["copy"]] = masthead["id"]
        if masthead["kind"] == "board" and org_by_id[office["org"]]["kind"] != "board":
            entry["board_copies"].append(copy["copy"])
    return out


def division_roster(charts, observations, as_of):
    """B07.02 Divisions come from the latest dated zonal chart on or before as_of; tender rows only add counts."""
    zones = {}
    for chart in charts:
        if not chart.get("date"):
            raise Rejected("undated-chart", chart=chart.get("chart"))
        if chart["date"] > as_of:
            continue
        held = zones.get(chart["zone"])
        if held is None or chart["date"] > held["date"]:
            zones[chart["zone"]] = chart
    out, office_zone = {}, {}
    for zone, chart in sorted(zones.items()):
        divisions = {}
        for code, name in chart["divisions"]:
            divisions[code] = {"name": name, "tenders": 0, "in_index": False}
            office_zone[code] = zone
        out[zone] = {"chart": chart["chart"], "date": chart["date"], "divisions": divisions}
    unmatched = []
    for row in observations:
        zone = office_zone.get(row["office"])
        if zone is None:
            unmatched.append(row["ref"])
            continue
        division = out[zone]["divisions"][row["office"]]
        division["tenders"] += 1
        division["in_index"] = True
    return {"as_of": as_of, "zones": out, "unmatched": sorted(unmatched)}


def link_workshop_notices(units, notices):
    """B07.03 Notices follow the signing purchase officer; a shared postal address never merges two workshops."""
    by_id = {u["id"]: u for u in units}
    officers = {}
    for unit in units:
        officer = unit.get("purchase_officer")
        if officer:
            if officer in officers:
                raise Rejected("shared-purchase-officer", officer=officer, units=sorted([officers[officer], unit["id"]]))
            officers[officer] = unit["id"]
    out = {u["id"]: {"kind": u["kind"], "parent": u.get("parent"), "notices": []} for u in units}
    basis = {}
    for notice in notices:
        unit_id = officers.get(notice["signatory"])
        how = "signatory"
        if unit_id is None:
            at_address = [u["id"] for u in units if u["address"] == notice["address"]]
            if len(at_address) != 1:
                raise Rejected("ambiguous-address", ref=notice["ref"], units=sorted(at_address))
            unit_id, how = at_address[0], "address"
        unit = by_id[unit_id]
        if unit["kind"] == "workshop" and not unit["delegation"]["independent"]:
            unit_id, how = unit["parent"], "parent-delegation"
        out[unit_id]["notices"].append(notice["ref"])
        basis[notice["ref"]] = {"unit": unit_id, "basis": how}
    return {"units": out, "basis": basis}


def procurement_identities(entities, notices):
    """B07.04 Rail PSUs and metros are keyed by kind, legal name and entity ID; city and project stay attributes."""
    out, ids = {}, {}
    for e in entities:
        if e["kind"] not in BUYER_KINDS:
            raise Rejected("unknown-kind", entity=e["id"], kind=e["kind"])
        if e["entity_id"] in ids:
            raise Rejected("duplicate-entity-id", entity_id=e["entity_id"], entities=sorted([ids[e["entity_id"]], e["id"]]))
        ids[e["entity_id"]] = e["id"]
        out[e["id"]] = {"key": scoped_key("rail-buyer", e["kind"], e["legal_name"], e["entity_id"]), "kind": e["kind"],
                        "legal_name": e["legal_name"], "charter": e["charter"], "city": e["city"], "notices": [],
                        "projects": []}
    projects, cities = {}, {}
    for n in notices:
        owner = ids.get(n["entity_id"])
        if owner is None or out[owner]["legal_name"] != n["legal_name"]:
            raise Rejected("identity-mismatch", ref=n["ref"], entity_id=n["entity_id"])
        out[owner]["notices"].append(n["ref"])
        if n["project"] not in out[owner]["projects"]:
            out[owner]["projects"].append(n["project"])
        projects.setdefault(n["project"], [])
        if owner not in projects[n["project"]]:
            projects[n["project"]].append(owner)
    for eid, e in out.items():
        cities.setdefault(e["city"], []).append(eid)
    return {"entities": out, "projects": {p: sorted(v) for p, v in sorted(projects.items())},
            "by_city": {c: sorted(v) for c, v in sorted(cities.items())}}


def unit_leads(leads, windows, index):
    """B07.05 Each unit lead keeps its own source date and is compared only with the IREPS window holding that date."""
    out = {}
    for lead in leads:
        if not lead.get("source_date"):
            raise Rejected("undated-lead", lead=lead["lead"])
        window = next((w for w in windows if w["unit"] == lead["unit"]
                       and w["from"] <= lead["source_date"] <= w["to"]), None)
        refs = {comparison(r) for r in index.get(window["window"], [])} if window else set()
        found = comparison(lead["ref"]) in refs
        out[lead["lead"]] = {"unit": lead["unit"], "kind": lead["kind"], "ref": lead["ref"],
                             "source_date": lead["source_date"], "source_url": lead["url"],
                             "window": window["window"] if window else None,
                             "status": "matched-ireps" if found else ("unit-lead" if window else "unit-lead-uncompared")}
    return out


def place_notices(notices, orgs, offices, copies, charts, as_of, units, unit_notices, entities, buyer_notices,
                  leads, windows, index):
    """B07-1 The worksite comes only from a stated site clause; the posting office city is kept as a separate field."""
    issuers = assign_issuer(orgs, offices, copies)
    roster = division_roster(charts, [], as_of)
    workshops = link_workshop_notices(units, unit_notices)["basis"]
    buyers = procurement_identities(entities, buyer_notices)
    buyer_of = {ref: eid for eid, e in buyers["entities"].items() for ref in e["notices"]}
    lead_of = {comparison(v["ref"]): v for v in unit_leads(leads, windows, index).values()}
    divisions = {code for z in roster["zones"].values() for code in z["divisions"]}
    office_by_id = {o["id"]: o for o in offices}
    out = {}
    for n in notices:
        ref = comparison(n["ref"])
        if ref in issuers:
            poster, who = office_by_id[issuers[ref]["issuer"]]["city"], issuers[ref]["issuer"]
        elif ref in workshops:
            poster, who = n["posting_city"], workshops[ref]["unit"]
        elif ref in buyer_of:
            poster, who = buyers["entities"][buyer_of[ref]]["city"], buyer_of[ref]
        elif ref in lead_of:
            poster, who = n["posting_city"], lead_of[ref]["unit"]
        else:
            raise Rejected("unplaced-issuer", ref=ref)
        site = n.get("site_clause")
        division = site.get("division") if site else None
        if division and division not in divisions:
            raise Rejected("site-division-not-on-roster", ref=ref, division=division)
        out[ref] = {"issuer": who, "posting_city": poster, "worksite": site["place"] if site else None,
                    "worksite_division": division, "basis": site["clause"] if site else "worksite-not-stated"}
    return out
