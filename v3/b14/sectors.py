"""B14 group 1 controls: Hindi sector inventory, dated remits, health and energy hierarchies and local delegated buyers."""
from v3.b14.common import Rejected, fold, path

SUBJECT_WORDS = (("अनुसूचित जनजाति", "st"), ("जनजातीय", "st"), ("अनुसूचित जाति", "sc"), ("पिछड़ा वर्ग", "obc"),
                 ("scheduled tribe", "st"), ("tribal", "st"), ("scheduled caste", "sc"), ("backward", "obc"))
SLUG_WORDS = {"sc": "sc", "st": "st", "tribal": "st", "obc": "obc"}


def inventory_departments(panels, expected_sectors=9):
    """B14.01 Count department links by their target under each sector tab; tab anchors are never departments."""
    tabs = {}
    for panel in panels:
        if panel["tab"]["id"] in tabs:
            raise Rejected("duplicate-tab", tab=panel["tab"]["id"])
        tabs[panel["tab"]["id"]] = panel["tab"]["label"]
    if len(tabs) != expected_sectors:
        raise Rejected("sector-count", expected=expected_sectors, found=len(tabs))
    tab_labels = {fold(label) for label in tabs.values()}
    departments, skipped = {}, []
    for panel in panels:
        tab = panel["tab"]
        for item in panel["items"]:
            href = item.get("href") or ""
            if not href or href.startswith("#") or href.startswith("javascript:") or href == tab["href"]:
                skipped.append({"tab": tab["id"], "label": item["label"], "href": href})
                continue
            code = path(href).rstrip("/").rsplit("/", 1)[-1]
            if code in departments:
                if fold(departments[code]["label"]) != fold(item["label"]):
                    raise Rejected("department-label-conflict", code=code,
                                   labels=[departments[code]["label"], item["label"]])
                departments[code]["tabs"].append(tab["id"])
                continue
            departments[code] = {"label": item["label"], "tabs": [tab["id"]], "href": href,
                                 "shares_tab_label": fold(item["label"]) in tab_labels}
    return {"sectors": len(tabs), "tabs": tabs, "count": len(departments), "departments": departments,
            "skipped": len(skipped), "review": sorted(c for c, d in departments.items() if d["shares_tab_label"])}


def _claims(text, slug=False):
    if slug:
        return sorted({SLUG_WORDS[w] for w in text.split("-") if w in SLUG_WORDS})
    folded, found = fold(text), set()
    for word, subject in SUBJECT_WORDS:
        if word in folded:
            found.add(subject)
            folded = folded.replace(word, " ")
    return sorted(found)


def _operative(orders, code, day):
    live = [o for o in orders if code in o["clauses"] and o["effective"] <= day]
    return max(live, key=lambda o: o["effective"]) if live else None


def assign_remits(links, orders, buyers, as_of):
    """B14.02 Resolve each label and link against the operative allocation clause first, then assign subject buyers."""
    remits = {}
    for code, link in sorted(links.items()):
        current = _operative(orders, code, as_of)
        if current is None:
            raise Rejected("unresolved-remit", department=code)
        clause = set(current["clauses"][code])
        claims = {"label": _claims(link["label"]), "slug": _claims(link["slug"], slug=True),
                  "title": _claims(link["title"])}
        remits[code] = {"remit": sorted(clause), "order": current["id"], "claims": claims,
                        "unsupported": {k: sorted(set(v) - clause) for k, v in claims.items() if set(v) - clause},
                        "history": {o["effective"]: {"order": o["id"], "remit": sorted(o["clauses"][code])}
                                    for o in sorted(orders, key=lambda o: o["effective"]) if code in o["clauses"]}}
    assigned = {}
    for buyer in sorted(buyers, key=lambda b: b["id"]):
        day = buyer.get("as_of", as_of)
        owners = sorted(c for c in links if (o := _operative(orders, c, day)) and buyer["subject"] in o["clauses"][c])
        if len(owners) != 1:
            raise Rejected("ambiguous-remit" if owners else "no-remit", buyer=buyer["id"], departments=owners)
        assigned[buyer["id"]] = {"department": owners[0], "order": _operative(orders, owners[0], day)["id"],
                                 "as_of": day}
    return {"remits": remits, "buyers": assigned}


def _delegation(delegations, department, scope, day):
    live = [d for d in delegations if d["department"] == department and scope in d["scope"] and d["effective"] <= day]
    return max(live, key=lambda d: d["effective"]) if live else None


def _agency(delegations, department, order):
    basis = _delegation(delegations, department, order["scope"], order["date"])
    return basis["agency"] if basis else None


def health_hierarchy(departments, delegations, entities, orders, as_of):
    """B14.03 Departments keep their own delegated agency; hospitals are recipients by role, never buyers or agencies."""
    out = {}
    for code, label in sorted(departments.items()):
        live = sorted((d for d in delegations if d["department"] == code and d["effective"] <= as_of),
                      key=lambda d: (d["effective"], d["order"]))
        out[code] = {"label": label, "agencies": sorted({d["agency"] for d in live}),
                     "orders": [d["order"] for d in live],
                     "hospitals": sorted(e for e, v in entities.items()
                                         if v["kind"] == "hospital" and v["department"] == code)}
    roles = {}
    for eid, ent in sorted(entities.items()):
        roles[eid] = {"agency": "procurement-agency", "directorate": "departmental-buyer",
                      "hospital": "recipient-hospital"}[ent["kind"]]
    placed = {}
    for order in sorted(orders, key=lambda o: o["id"]):
        basis = _delegation(delegations, order["for"], order["scope"], order["date"])
        if basis is None or basis["agency"] != order["issuer"]:
            raise Rejected("no-delegation", order=order["id"], department=order["for"], issuer=order["issuer"])
        recipients = {}
        for site in order["delivery"]:
            if entities.get(site, {}).get("kind") != "hospital":
                raise Rejected("unknown-recipient", order=order["id"], site=site)
            recipients[site] = entities[site]["department"]
        placed[order["id"]] = {"buyer": order["issuer"], "for": order["for"], "delegation": basis["order"],
                               "recipients": recipients,
                               "outside_delegation": sorted(s for s, d in recipients.items() if d != order["for"]
                                                            and _agency(delegations, d, order) != order["issuer"])}
    buyers = sorted({o["buyer"] for o in placed.values()} | {e for e, r in roles.items() if r != "recipient-hospital"})
    return {"departments": out, "roles": roles, "orders": placed, "buyers": buyers}


def energy_units(units):
    """B14.04 Resolve each station unit to its legal company by corporate ID; name variants never add a parent."""
    companies, resolved, unresolved = {}, {}, []
    for unit in sorted(units, key=lambda u: u["unit"]):
        if not unit.get("cin"):
            unresolved.append(unit["unit"])
            continue
        if unit["unit"] in resolved:
            prior = resolved[unit["unit"]]
            if (prior["site"], prior["company"]) != (unit["site"], unit["cin"]):
                raise Rejected("unit-conflict", unit=unit["unit"], sites=[prior["site"], unit["site"]])
            continue
        resolved[unit["unit"]] = {"station": unit["station"], "site": unit["site"], "company": unit["cin"],
                                  "record": unit["record"]}
        entry = companies.setdefault(unit["cin"], {"names": [], "units": []})
        if unit["company"] not in entry["names"]:
            entry["names"] = sorted(entry["names"] + [unit["company"]])
        entry["units"] = sorted(entry["units"] + [unit["unit"]])
    return {"companies": companies, "units": resolved, "parents": len(companies), "unresolved": unresolved}


def local_roster(registers, orders, as_of):
    """B14.05 Join each local register entry to a dated parent order by office code and jurisdiction; keep misses."""
    out = {}
    for kind in sorted(registers):
        entries, missing = {}, []
        for entry in sorted(registers[kind], key=lambda e: e["code"]):
            same_code = [o for o in orders if o["office"] == entry["code"]]
            live = [o for o in same_code if o["jurisdiction"] == entry["jurisdiction"] and o["effective"] <= as_of]
            order = max(live, key=lambda o: o["effective"]) if live else None
            entries[entry["code"]] = {"name": entry["name"], "jurisdiction": entry["jurisdiction"],
                                      "parent": order["parent"] if order else None,
                                      "order": order["order"] if order else None}
            if order is None:
                if not same_code:
                    reason = "no-parent-order"
                elif any(o["jurisdiction"] == entry["jurisdiction"] for o in same_code):
                    reason = "order-not-yet-effective"
                else:
                    reason = "jurisdiction-mismatch"
                missing.append({"code": entry["code"], "reason": reason})
        out[kind] = {"entries": entries, "missing": missing}
    return out


def sector_buyers(panels, links, orders, subject_buyers, health, energy, registers, local_orders, as_of):
    """B14-1 Build the MP buyer roster from department links, agencies, energy parents and local entries only."""
    inventory = inventory_departments(panels)
    remits = assign_remits(links, orders, subject_buyers, as_of)
    hierarchy = health_hierarchy(*health, as_of)
    power = energy_units(energy)
    local = local_roster(registers, local_orders, as_of)
    roster = {}
    for code, dept in inventory["departments"].items():
        roster["dept:" + code] = {"label": dept["label"], "source": "department-link"}
    for eid, role in hierarchy["roles"].items():
        if role != "recipient-hospital":
            roster["agency:" + eid] = {"label": eid, "source": role}
    for cin, company in power["companies"].items():
        roster["company:" + cin] = {"label": company["names"][0], "source": "corporate-id"}
    for kind, block in local.items():
        for code, entry in block["entries"].items():
            roster["local:" + code] = {"label": entry["name"], "source": kind, "parent": entry["parent"]}
    return {"roster": roster, "count": len(roster), "tabs": inventory["sectors"], "review": inventory["review"],
            "remit_of": {b: v["department"] for b, v in remits["buyers"].items()}}
