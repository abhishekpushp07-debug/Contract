"""B09 group 1 controls: enterprise directories, subsidiaries, ownership class, purchasing units and unit channels."""
import re

from v3.b09.common import Rejected, comparison, scoped_key

CIN = re.compile(r"[LU][0-9]{5}[A-Z]{2}[0-9]{4}[A-Z]{3}[0-9]{6}")


def reconcile_directories(directories):
    """B09.01 Merge dated directory rows by registration number only; keep every source date and flag rows without IDs."""
    companies, review = {}, []
    for d in directories:
        if not d.get("edition"):
            raise Rejected("undated-directory", source=d["source"])
        for row in d["rows"]:
            cin = row.get("cin")
            if not cin or not CIN.fullmatch(cin):
                review.append({"source": d["source"], "name": row["name"],
                               "reason": "no-registration-number" if not cin else "malformed-registration-number"})
                continue
            entry = companies.setdefault(cin, {"key": scoped_key("b09-co", cin), "names": [], "sources": []})
            if row["name"] not in entry["names"]:
                entry["names"] = sorted(entry["names"] + [row["name"]])
            entry["sources"].append({"source": d["source"], "label": d["label"], "date": d["edition"],
                                     "name": row["name"]})
    for entry in companies.values():
        entry["sources"].sort(key=lambda s: (s["date"], s["source"]))
    return {"companies": companies, "review": review,
            "reconciled": sorted(c for c, e in companies.items() if len({s["source"] for s in e["sources"]}) > 1)}


def subsidiary_routes(parent, ownership, checks):
    """B09.02 Each subsidiary or venture needs its own route check; the parent's verified page activates none of them."""
    if parent["route"]["status"] != "verified":
        raise Rejected("parent-route-unverified", parent=parent["id"])
    entities = {}
    for rec in ownership:
        if not rec.get("date"):
            raise Rejected("undated-ownership-record", entity=rec["entity"])
        if rec["parent"] != parent["id"]:
            raise Rejected("parent-mismatch", entity=rec["entity"], parent=rec["parent"])
        check = checks.get(rec["entity"])
        if check is None:
            state, reason, page, seen = "unverified", "no-own-route", None, None
        elif check["page"] == parent["route"]["page"]:
            state, reason, page, seen = "unverified", "parent-page-only", check["page"], check.get("observed")
        elif check["status"] == "verified" and check.get("observed"):
            state, reason, page, seen = "verified", None, check["page"], check["observed"]
        else:
            state, reason, page, seen = "unverified", "own-route-unchecked", check["page"], check.get("observed")
        entities[rec["entity"]] = {
            "parent": rec["parent"], "kind": rec["kind"],
            "ownership": {"record": rec["record"], "date": rec["date"], "share": rec["share"]},
            "route_check": {"id": scoped_key("b09-route", rec["entity"]), "status": state, "reason": reason,
                            "page": page, "observed": seen}}
    return {"parent": {"id": parent["id"], "status": "verified", "page": parent["route"]["page"]},
            "entities": entities,
            "verified": sorted(e for e, v in entities.items() if v["route_check"]["status"] == "verified"),
            "unverified": sorted(e for e, v in entities.items() if v["route_check"]["status"] != "verified")}


def ownership_class(enterprises, disclosures, as_of):
    """B09.03 Ownership comes from the latest dated disclosure; the transaction portal is only a separate host field."""
    latest = {}
    for d in disclosures:
        if not d.get("date"):
            raise Rejected("undated-disclosure", enterprise=d["enterprise"])
        if d["date"] > as_of:
            continue
        prior = latest.get(d["enterprise"])
        if prior and prior["date"] == d["date"] and prior["controlling_government"] != d["controlling_government"]:
            raise Rejected("conflicting-disclosure", enterprise=d["enterprise"], date=d["date"])
        if not prior or d["date"] > prior["date"]:
            latest[d["enterprise"]] = d
    out = {}
    for e in enterprises:
        d = latest.get(e["id"])
        out[e["id"]] = {"ownership": d["controlling_government"] if d else "unknown",
                        "basis": {"source": d["source"], "date": d["date"]} if d else None,
                        "transaction_host": e["listed_on"], "host_scope": e["portal_scope"]}
    return out


FIELDS = {"office": re.compile(r"Ordering office:\s*([^,|]+?)\s*[,|]"),
          "plant": re.compile(r"Plant Code\s+([A-Z0-9-]+)"),
          "office_code": re.compile(r"Office Code\s+([A-Z0-9-]+)"),
          "officer": re.compile(r"Purchasing officer:\s*([^|]+?)\s*(?:\||$)")}


def purchasing_units(invitations):
    """B09.04 Key purchasing units by company and printed office code; an officer's name is never part of the key."""
    units = {}
    for inv in invitations:
        got = {f: (m.group(1) if (m := rx.search(inv["cover"])) else None) for f, rx in FIELDS.items()}
        if not got["office_code"]:
            raise Rejected("no-office-code", invitation=inv["id"])
        key = (inv["company"], got["office_code"])
        unit = units.setdefault(key, {"company": inv["company"], "office_code": got["office_code"],
                                      "office": got["office"], "plant": got["plant"], "officers": [],
                                      "invitations": [], "key": scoped_key("b09-unit", *key)})
        if unit["plant"] != got["plant"]:
            raise Rejected("office-plant-conflict", office_code=got["office_code"], plants=[unit["plant"], got["plant"]])
        if got["officer"] and got["officer"] not in unit["officers"]:
            unit["officers"] = sorted(unit["officers"] + [got["officer"]])
        unit["invitations"].append(inv["id"])
    return {"%s/%s" % k: v for k, v in sorted(units.items())}


CHANNELS = ("invitation", "correction")


def unit_channels(units, pages):
    """B09.05 Two dated checks per unit; a verified invitation page leaves a gap until the correction channel is checked."""
    out = {}
    for unit in units:
        links = pages.get(unit, {})
        checks, gaps = {}, []
        for channel in CHANNELS:
            link = links.get(channel)
            if link is None:
                state = "unchecked"
            elif not link.get("observed"):
                raise Rejected("undated-observation", unit=unit, channel=channel)
            elif not link["permitted"]:
                state = "not-permitted"
            else:
                state = "verified"
            checks[channel] = {"id": scoped_key("b09-chk", unit, channel), "status": state,
                               "url": link["url"] if link else None, "observed": link["observed"] if link else None}
            if state != "verified":
                gaps.append("%s-%s" % (channel, state))
        out[unit] = {"checks": checks, "status": "gap" if gaps else "watch-ready", "gaps": gaps}
    return out


def enterprise_view(directories, parent, ownership, checks, enterprises, disclosures, as_of, invitations, pages):
    """B09-1 Count an entity live only from its own verified route and watch-ready units; the parent lends nothing."""
    registry = reconcile_directories(directories)
    subs = subsidiary_routes(parent, ownership, checks)
    owners = ownership_class(enterprises, disclosures, as_of)
    units = purchasing_units(invitations)
    channels = unit_channels(sorted(units), pages)
    rows = {parent["id"]: {"route": "verified", "units": [], "ownership": owners.get(parent["id"], {}).get("ownership")}}
    for entity, v in subs["entities"].items():
        rows[entity] = {"route": v["route_check"]["status"], "units": [],
                        "ownership": owners.get(entity, {}).get("ownership", "unknown")}
    for name, unit in units.items():
        if unit["company"] in rows:
            rows[unit["company"]]["units"].append({"unit": name, "status": channels[name]["status"]})
    live = sorted(e for e, r in rows.items() if r["route"] == "verified" and
                  all(u["status"] == "watch-ready" for u in r["units"]))
    return {"companies": len(registry["companies"]), "entities": rows, "live": live, "live_count": len(live),
            "held": sorted(set(rows) - set(live))}
