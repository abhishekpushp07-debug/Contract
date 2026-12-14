"""B21 group 3 (Himachal Pradesh): PWD omissions, hill sections, river agencies, rural boards and revision chains."""
from decimal import Decimal
from urllib.parse import urlsplit

from v3.b21.common import Rejected, named, ref_key, scoped_key


def pwd_omissions(pwd_extract, portal_extract, office_map):
    """B21.11 After office reconciliation, a PWD reference missing from the same-date portal extract is an omission."""
    if pwd_extract["dates"] != portal_extract["dates"]:
        raise Rejected("extract-dates-differ", pwd=pwd_extract["dates"], portal=portal_extract["dates"])
    portal = {(r["office_id"], ref_key(r["ref"])): r["portal_id"] for r in portal_extract["rows"]}
    matched, omissions, used = [], [], set()
    for row in pwd_extract["rows"]:
        office = office_map.get(row["office"])
        if office is None:
            raise Rejected("unreconciled-office", ref=row["ref"], office=row["office"])
        k = (office, ref_key(row["ref"]))
        if k in portal:
            matched.append({"ref": row["ref"], "office_id": office, "portal_id": portal[k]})
            used.add(k)
        else:
            omissions.append({"ref": row["ref"], "office_id": office, "status": "state-portal-omission"})
    portal_only = sorted(v for k, v in portal.items() if k not in used)
    return {"dates": pwd_extract["dates"], "matched": matched, "omissions": omissions, "portal_only": portal_only,
            "pwd_rows": len(pwd_extract["rows"])}


def _km(value):
    return Decimal(str(value))


def chainage_districts(road_id, lo, hi, road_districts):
    """B21 Districts whose chainage band on the road overlaps the section [lo, hi)."""
    bands = road_districts.get(road_id)
    if not bands:
        raise Rejected("unknown-road", road=road_id)
    return sorted({b["district"] for b in bands if _km(b["from_km"]) < hi and lo < _km(b["to_km"])})


def hill_section(package, road_districts, towns):
    """B21.12 Road ID, chainage and named endpoints form the section; a nearby town is context, never the site."""
    s = package.get("schedule") or {}
    if not s.get("from_km") or not s.get("to_km"):
        raise Rejected("no-chainage", package=package["id"])
    lo, hi = _km(s["from_km"]), _km(s["to_km"])
    if hi <= lo:
        raise Rejected("bad-chainage", package=package["id"], from_km=s["from_km"], to_km=s["to_km"])
    section = {"road": package["road_id"], "from_km": s["from_km"], "to_km": s["to_km"],
               "start_landmark": s["start_landmark"], "end_landmark": s["end_landmark"], "length_km": str(hi - lo)}
    section["key"] = scoped_key("b21-section", section["road"], section["from_km"], section["to_km"],
                                section["start_landmark"], section["end_landmark"])
    town = towns.get(package.get("nearby_town") or "")
    on_section = bool(town and town["road"] == package["road_id"] and lo <= _km(town["km"]) <= hi)
    return {"package": package["id"], "section": section,
            "districts": chainage_districts(package["road_id"], lo, hi, road_districts), "worksite_basis": "chainage",
            "nearby_town": {"name": package.get("nearby_town"), "district": town["district"] if town else None,
                            "on_section": on_section}}


def river_agencies(notices, registry):
    """B21.13 Each contracting entity keeps its own tender history; the river is project geography only."""
    histories, geography = {}, {}
    for n in notices:
        found = named(n["contracting_entity"], registry)
        if len(found) != 1:
            raise Rejected("contracting-entity-unresolved", notice=n["id"], found=found)
        histories.setdefault(found[0], []).append(n["id"])
        geography.setdefault(n["river"], []).append(n["id"])
    return {"histories": {k: sorted(v) for k, v in sorted(histories.items())}, "entities": len(histories),
            "geography": {k: sorted(v) for k, v in sorted(geography.items())},
            "kinds": {k: registry[k]["kind"] for k in sorted(histories)}}


def rural_board_notice(notice, registry, hosts):
    """B21.14 Issuer from the signed attachment; the district host and page heading stay on the publication record."""
    attachment = notice.get("attachment") or {}
    if not attachment.get("signed"):
        raise Rejected("unsigned-attachment", notice=notice["id"])
    found = named(attachment["signature"], registry)
    if len(found) != 1:
        raise Rejected("signature-office-unresolved", notice=notice["id"], found=found)
    host = urlsplit(notice["url"]).hostname
    return {"notice": notice["id"], "issuer": found[0], "issuer_kind": registry[found[0]]["kind"],
            "publication": {"url": notice["url"], "host_owner": hosts[host], "heading": notice["page_heading"],
                            "heading_mentions": named(notice["page_heading"], registry)}}


def revision_chain(base, deliveries):
    """B21.15 Append revisions by predecessor; a repeated delivery is recorded but never re-applied."""
    chain, seen, redelivered = [], {}, []
    terms, head = dict(base["terms"]), base["id"]
    for d in deliveries:
        if d["id"] in seen:
            if seen[d["id"]] != d["file_digest"]:
                raise Rejected("revision-digest-conflict", revision=d["id"])
            redelivered.append(d["id"])
            continue
        if d["predecessor"] != head:
            raise Rejected("predecessor-mismatch", revision=d["id"], expected=head, got=d["predecessor"])
        if d["clause"] not in terms:
            raise Rejected("unknown-clause", revision=d["id"], clause=d["clause"])
        chain.append({"id": d["id"], "predecessor": d["predecessor"], "clause": d["clause"],
                      "prior": terms[d["clause"]], "new": d["text"], "file_digest": d["file_digest"]})
        terms[d["clause"]], head = d["text"], d["id"]
        seen[d["id"]] = d["file_digest"]
    latest = {}
    for link in chain:
        latest[link["clause"]] = link["id"]
    for link in chain:
        link["status"] = "current" if latest[link["clause"]] == link["id"] else "superseded"
    return {"notice": base["id"], "head": head, "chain": chain, "terms": terms, "redelivered": redelivered}
