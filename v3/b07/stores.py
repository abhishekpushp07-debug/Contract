"""B07 group 4 controls: eligible stores notices, consignee allocations, rate contracts, disposal auctions, packets."""
import re
from datetime import date, timedelta

from v3.b07.common import Rejected, comparison

_SELL = re.compile(r"\b(for sale|sale of|auction|disposal|surplus stock)\b", re.I)
_BUY = re.compile(r"\b(for (the )?supply of|procurement of|purchase of)\b", re.I)
_DELIVER = re.compile(r"\b(supplier|contractor|firm)\b.*\bdeliver", re.I)
_TO_RAILWAY = re.compile(r"\bpay\b.*\bto the Railway\b", re.I)
_RAILWAY_PAYS = re.compile(r"\bRailway (shall|will) pay\b", re.I)


def stores_eligibility(notices):
    """B07.16 A stores notice counts only when the railway buys and the supplier must deliver; a sale never counts."""
    out, counts = {}, {}
    for n in notices:
        role, terms = n["schedule"]["role_clause"], n["schedule"].get("delivery_clause", "")
        if _SELL.search(role["text"]):
            cls = "excluded-sale"
        elif _BUY.search(role["text"]):
            cls = "stores-procurement" if _DELIVER.search(terms["text"] if terms else "") else "no-delivery-terms"
        else:
            cls = "unclassified"
        basis = [role["id"]] + ([terms["id"]] if terms and cls == "stores-procurement" else [])
        out[comparison(n["ref"])] = {"unit": n["unit"], "class": cls, "basis": basis}
        counts.setdefault(n["unit"], 0)
        counts[n["unit"]] += cls == "stores-procurement"
    return {"notices": out, "stores_count": dict(sorted(counts.items()))}


def consignee_allocations(items):
    """B07.17 Each allocation is keyed by schedule, item and consignee and checked against its printed line total."""
    allocations, summary, mismatches = {}, {}, []
    for it in items:
        line = "%s/%s" % (it["schedule"], it["item"])
        consignees = []
        for a in it["allocations"]:
            k = "%s/%s" % (line, a["consignee"])
            if k in allocations:
                raise Rejected("duplicate-allocation", key=k)
            allocations[k] = a["qty"]
            consignees.append(a["consignee"])
        allocated = sum(a["qty"] for a in it["allocations"])
        summary[line] = {"line_total": it["line_total"], "allocated": allocated, "consignees": consignees,
                         "balanced": allocated == it["line_total"]}
        if allocated != it["line_total"]:
            mismatches.append(line)
    return {"allocations": allocations, "items": summary, "mismatches": mismatches}


def rate_contract(framework, orders):
    """B07.18 Rate-agreement validity stays on the framework; each order's deadline comes from its own delivery term."""
    out = {}
    for o in orders:
        if o["rc"] != framework["rc"]:
            raise Rejected("foreign-rate-contract", order=o["order"], rc=o["rc"])
        if not framework["valid_from"] <= o["date"] <= framework["valid_to"]:
            raise Rejected("order-outside-validity", order=o["order"], date=o["date"])
        if o.get("delivery_by"):
            deadline, basis = o["delivery_by"], "order-date-field"
        elif o.get("delivery_days"):
            deadline = (date.fromisoformat(o["date"]) + timedelta(days=o["delivery_days"])).isoformat()
            basis = "order-delivery-period"
        else:
            deadline, basis = None, "no-delivery-term"
        out[o["order"]] = {"date": o["date"], "delivery_deadline": deadline, "basis": basis}
    return {"framework": {"rc": framework["rc"], "valid_from": framework["valid_from"],
                          "valid_to": framework["valid_to"]}, "orders": out}


def railway_role(entry):
    """B07.19 Role comes from the catalogue type and the direction of payment, never from the title."""
    seller = entry["catalogue"] in ("disposal", "e-auction") or bool(_TO_RAILWAY.search(entry["payment"]))
    buyer = entry["catalogue"] == "tender" and bool(_RAILWAY_PAYS.search(entry["payment"]))
    if seller == buyer:
        return "unclassified"
    return "seller" if seller else "buyer"


def disposal_auctions(entries):
    """B07.19 Disposal auctions are saved as excluded by unit and add nothing to the unit's purchase totals."""
    units, unclassified = {}, []
    for e in entries:
        row = units.setdefault(e["unit"], {"eligible_invitations": [], "excluded_auctions": [], "purchase_total": 0})
        role = railway_role(e)
        if role == "buyer":
            row["eligible_invitations"].append(e["id"])
            row["purchase_total"] += 1
        elif role == "seller":
            row["excluded_auctions"].append(e["id"])
        else:
            unclassified.append(e["id"])
    return {"units": dict(sorted(units.items())), "unclassified": unclassified}


def document_packet(notices, observed):
    """B07.20 Every listed file is checked on its own; an inaccessible schedule keeps the packet incomplete but named."""
    out = {}
    for n in notices:
        files = observed.get(n["ref"], {})
        status = {}
        for label in n["expected"]:
            f = files.get(label)
            if f is None:
                status[label] = "absent"
            elif f["kind"] == "pdf" and f["access"] == "public":
                status[label] = "available"
            else:
                status[label] = "inaccessible-%s" % f["kind"]
        missing = [label for label in n["expected"] if status[label] != "available"]
        nit = status.get("NIT") == "available"
        out[comparison(n["ref"])] = {"identifiable": nit, "files": status, "complete": not missing,
                                     "missing": missing, "unexpected": sorted(set(files) - set(n["expected"]))}
    return out


def scrap_and_supply(notices, entries, schedules, framework, orders, expected, observed):
    """B07-4 Sales of scrap and procurement of supplies are kept in disjoint lists; only procurement gets consignees."""
    stores = stores_eligibility(notices)["notices"]
    feed = disposal_auctions(entries)
    procurement = {r for r, v in stores.items() if v["class"] == "stores-procurement"}
    sales = {r for r, v in stores.items() if v["class"] == "excluded-sale"}
    for unit in feed["units"].values():
        procurement |= {comparison(i) for i in unit["eligible_invitations"]}
        sales |= {comparison(i) for i in unit["excluded_auctions"]}
    if procurement & sales:
        raise Rejected("sale-counted-as-procurement", refs=sorted(procurement & sales))
    allocations = {r: consignee_allocations(items) for r, items in sorted(schedules.items()) if r in procurement}
    ignored = sorted(r for r in schedules if r not in procurement)
    packets = document_packet([n for n in expected if comparison(n["ref"]) in procurement], observed)
    return {"procurement": sorted(procurement), "sales": sorted(sales), "purchase_totals":
            {u: v["purchase_total"] for u, v in feed["units"].items()},
            "allocated": {r: sorted(a["allocations"]) for r, a in allocations.items()}, "schedules_ignored": ignored,
            "orders": rate_contract(framework, orders)["orders"], "packets": sorted(packets)}
