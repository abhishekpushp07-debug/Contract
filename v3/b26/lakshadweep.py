"""B26 group 4 (Lakshadweep): publishing office, island destination, ordering department, council notices, sailing dates."""
import re
from datetime import date

from v3.b26.common import Rejected, day, fold_digits, ref_key


# ---------------------------------------------------------------- B26.16
IMPRINT = re.compile(r"Published by (.+?) on (\d{2})\.(\d{2})\.(\d{4})")


def read_posting(posting, offices, mandates):
    """B26.16 Publishing office from the dated imprint; a mainland agent is linked only through a current mandate."""
    match = IMPRINT.fullmatch(fold_digits(posting["imprint"]).strip())
    if not match:
        raise Rejected("imprint-undated-or-unreadable", ref=posting["ref"])
    name, d, m, y = match.group(1), *(int(x) for x in match.groups()[1:])
    office = offices.get(name)
    if office is None:
        raise Rejected("imprint-office-unknown", ref=posting["ref"], name=name)
    published = date(y, m, d)
    agent = posting.get("procurement_agent")
    mandate = None
    if agent:
        hits = [x for x in mandates if x["office"] == office["id"] and x["agent"] == agent
                and day(x["from"]) <= published <= day(x["to"])]
        mandate = hits[0]["id"] if len(hits) == 1 else None
    return {"ref": ref_key(posting["ref"]), "published_on": published.isoformat(),
            "publisher": {"id": office["id"], "name": name, "island": office["island"]},
            "agent": None if not agent else {"name": agent, "mandate": mandate,
                                             "status": "linked" if mandate else "unlinked-no-mandate"}}


# ---------------------------------------------------------------- B26.17
def delivery_destination(schedule, islands):
    """B26.17 Destination island from the named final consignee, checked against the last leg; depots stay legs."""
    legs = [{"seq": i, "from": leg["from"], "to": leg["to"], "mode": leg["mode"]}
            for i, leg in enumerate(schedule["legs"], 1)]
    for a, b in zip(legs, legs[1:]):
        if a["to"] != b["from"]:
            raise Rejected("legs-not-continuous", ref=schedule["ref"], at=b["seq"])
    consignee = schedule.get("consignee") or {}
    if consignee.get("island") not in islands:
        raise Rejected("final-consignee-island-missing", ref=schedule["ref"])
    if not legs or legs[-1]["to"] != consignee["port"]:
        raise Rejected("consignee-leg-mismatch", ref=schedule["ref"])
    return {"ref": ref_key(schedule["ref"]), "destination_island": consignee["island"],
            "consignee": consignee["name"], "origin": legs[0]["from"], "legs": legs}


# ---------------------------------------------------------------- B26.18
def attribute_order(order):
    """B26.18 The ordering department comes from the requisition; the carrier only from the shipping schedule."""
    req, ship = order["requisition"], order["shipping"]
    buyer = req.get("indenting_department", "").strip()
    if not buyer:
        raise Rejected("indenting-department-missing", ref=req["ref"])
    carrier = ship.get("carrier", "").strip()
    if not carrier:
        raise Rejected("carrier-missing", ref=ship["ref"])
    return {"ref": ref_key(req["ref"]), "buyer": buyer, "item": req["item"], "destination": req["destination"],
            "carrier": {"name": carrier, "schedule": ship["ref"]}, "carrier_is_buyer": carrier == buyer}


# ---------------------------------------------------------------- B26.19
def council_notices(page, councils):
    """B26.19 Each notice on a district page keeps its signing council as issuer and its own island scope."""
    out = []
    for n in sorted(page["notices"], key=lambda n: n["id"]):
        council = councils.get(n["signed_by"])
        if council is None:
            raise Rejected("council-signature-unknown", notice=n["id"])
        outside = sorted(set(n["islands"]) - set(council["islands"]))
        if outside:
            raise Rejected("island-outside-council", notice=n["id"], islands=outside)
        out.append({"id": n["id"], "ref": ref_key(n["ref"]), "issuer": council["id"], "scope": sorted(n["islands"]),
                    "host": page["host"], "page": page["page"]})
    return {"notices": out, "issuers": sorted({n["issuer"] for n in out})}


# ---------------------------------------------------------------- B26.20
CLAUSE_TARGET = {"sailing-schedule": ("sailing", {"departs"}),
                 "bid-timetable": ("bid", {"submission_deadline", "opening"})}


def apply_date_changes(timetable, changes):
    """B26.20 Route each changed date by its clause; a bid date moves only on an explicit extension notice."""
    out = {"ref": timetable["ref"], "bid": dict(timetable["bid"]), "sailing": dict(timetable["sailing"]),
           "log": []}
    for change in changes:
        target = CLAUSE_TARGET.get(change["clause"])
        if target is None or change["field"] not in target[1]:
            raise Rejected("unclassified-date", clause=change["clause"], field=change["field"])
        section, _ = target
        if section == "bid" and not change.get("extension_notice"):
            raise Rejected("bid-date-without-extension", field=change["field"])
        out["log"].append({"section": section, "field": change["field"], "from": out[section][change["field"]],
                           "to": change["value"], "notice": change.get("extension_notice")})
        out[section][change["field"]] = change["value"]
    if out["bid"]["submission_deadline"] >= out["bid"]["opening"]:
        raise Rejected("deadline-not-before-opening", ref=timetable["ref"])
    return out


# ---------------------------------------------------------------- B26-4
def group_check(posting, delivery, order, offices, mandates, islands):
    """B26-4 Mainland depots, agents and loading ports never decide the island worksite or the publishing office."""
    post = read_posting(posting, offices, mandates)
    dest = delivery_destination(delivery, islands)
    attr = attribute_order(order)
    mainland = [leg["from"] for leg in dest["legs"]]
    return {"publisher": post["publisher"]["id"], "agent": post["agent"],
            "worksite": dest["destination_island"], "origin": dest["origin"], "mainland_points": mainland,
            "power_order": {"buyer": attr["buyer"], "destination": attr["destination"],
                            "carrier": attr["carrier"]["name"]}}
