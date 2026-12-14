"""B21 group 1 (Punjab): service qualification, canal reaches, mandi boards, civic copies and corrigendum links."""
import re
from datetime import date
from urllib.parse import urlsplit

from v3.b21.common import Rejected, at, named, ref_key


def service_qualifies(references, results, window):
    """B21.01 Each independently frozen reference must match a dated in-window Punjab entry before the service counts."""
    start, end = date.fromisoformat(window["start"]), date.fromisoformat(window["end"])
    rows = []
    for ref in references:
        hits = [r for r in results if r["office"] == ref["office"] and ref_key(r["nit"]) == ref_key(ref["nit"])]
        for hit in hits:
            if at(ref["frozen_at"]) >= at(hit["queried_at"]):
                raise Rejected("reference-not-frozen-first", ref=ref["ref_id"], result=hit["result_id"])
        dated = [h for h in hits if h.get("published_on")]
        inside = [h["result_id"] for h in dated if start <= date.fromisoformat(h["published_on"]) <= end]
        if len(inside) > 1:
            raise Rejected("ambiguous-service-match", ref=ref["ref_id"], results=sorted(inside))
        if inside:
            status = "matched-in-window"
        elif dated:
            status = "match-outside-window"
        else:
            status = "undated-match" if hits else "no-match"
        rows.append({"ref": ref["ref_id"], "office": ref["office"], "nit": ref["nit"], "status": status,
                     "result": inside[0] if inside else None,
                     "outside": sorted("%s@%s" % (h["result_id"], h["published_on"]) for h in dated
                                       if h["result_id"] not in inside)})
    qualifies = bool(rows) and all(r["status"] == "matched-in-window" for r in rows)
    return {"window": window["id"], "references": rows, "qualifies": qualifies}


REACH = re.compile(r"\bof (?P<canal>[A-Z][\w ]*?(?:Branch|Distributary|Canal|Minor)) from RD (?P<lo>\d+) to RD (?P<hi>\d+)")


def irrigation_example(invitation, divisions, canals, places):
    """B21.02 Worksite from the canal reach in the schedule; contracting division from the signature block only."""
    reaches = [m.groupdict() for line in invitation["schedule"] for m in [REACH.search(line)] if m]
    if len(reaches) != 1:
        raise Rejected("schedule-reach-not-single", invitation=invitation["id"], found=len(reaches))
    canal, lo, hi = reaches[0]["canal"], int(reaches[0]["lo"]), int(reaches[0]["hi"])
    segments = canals.get(canal)
    if segments is None:
        raise Rejected("unknown-canal", invitation=invitation["id"], canal=canal)
    if not (segments[0]["from_rd"] <= lo < hi <= segments[-1]["to_rd"]):
        raise Rejected("reach-outside-canal", invitation=invitation["id"], canal=canal)
    worksite = sorted({s["district"] for s in segments if s["from_rd"] < hi and lo < s["to_rd"]})
    block = [line.strip() for line in invitation["signature"].splitlines() if line.strip()]
    signed = named("\n".join(block), divisions)
    if len(signed) != 1:
        raise Rejected("signature-division-unresolved", invitation=invitation["id"], found=signed)
    header = named(invitation["division"], divisions)
    if header != signed:
        raise Rejected("division-mismatch", invitation=invitation["id"], header=header, signed=signed)
    office_place = block[-1].split(",")[-1].strip()
    office_district = places.get(office_place)
    return {"invitation": invitation["id"], "canal": canal, "reach": {"from_rd": lo, "to_rd": hi},
            "division": signed[0], "worksite_districts": worksite, "office_place": office_place,
            "office_district": office_district, "office_in_reach": office_district in worksite}


def mandi_buyer(notice, postings, registry, hosts):
    """B21.03 Buyer is the board named in the contract clause; every host and banner is a publisher or mention only."""
    found = named(notice["contract_clause"], registry)
    if len(found) != 1:
        raise Rejected("contract-clause-buyer-unresolved", notice=notice["id"], found=found)
    rows = []
    for p in postings:
        host = urlsplit(p["url"]).hostname
        if host not in hosts:
            raise Rejected("unknown-host", notice=notice["id"], host=host)
        rows.append({"url": p["url"], "publisher": hosts[host], "banner": named(p.get("banner") or "", registry)})
    return {"notice": notice["id"], "ref": notice["ref"], "buyer": found[0],
            "buyer_kind": registry[found[0]]["kind"], "publishers": sorted({r["publisher"] for r in rows}),
            "additional_publishers": sorted({r["publisher"] for r in rows} - {found[0]}),
            "banner_mentions": sorted({b for r in rows for b in r["banner"]} - {found[0]}), "postings": rows}


def civic_register(postings, registry, hosts):
    """B21.04 Tag a posting original when its signer owns the host, else copy; count both per district."""
    rows, first = [], {}
    for p in sorted(postings, key=lambda r: (r["posted_on"], r["id"])):
        signer = named(p.get("signed_by") or "", registry)
        if len(signer) != 1:
            raise Rejected("unsigned-posting", posting=p["id"])
        owner = hosts[urlsplit(p["url"]).hostname]
        tag = "original" if signer[0] == owner else "copy"
        invitation = (signer[0], ref_key(p["ref"]))
        rows.append({"posting": p["id"], "district": p["district"], "signer": signer[0], "host_owner": owner,
                     "tag": tag, "posted_on": p["posted_on"], "same_as": first.get(invitation)})
        first.setdefault(invitation, p["id"])
    counts = {}
    for r in rows:
        slot = counts.setdefault(r["district"], {"original": 0, "copy": 0})
        slot[r["tag"]] += 1
    return {"postings": rows, "counts": counts, "invitations": len(first)}


CITED = re.compile(r"NIT No\.\s*(?P<nit>\S+?)\s+dated\s+(?P<d>\d{2})\.(?P<m>\d{2})\.(?P<y>\d{4})")


def corrigendum_link(corrigendum, originals, registry):
    """B21.05 Resolve the original from the NIT, office and year cited in the body; the filename is never read."""
    cited = CITED.search(corrigendum["body"])
    if cited is None:
        raise Rejected("no-cited-nit", corrigendum=corrigendum["id"])
    offices = named(corrigendum["body"], registry)
    if len(offices) != 1:
        raise Rejected("cited-office-unresolved", corrigendum=corrigendum["id"], found=offices)
    year = int(cited["y"])
    hits = [o["id"] for o in originals if o["office"] == offices[0] and ref_key(o["nit"]) == ref_key(cited["nit"])
            and int(o["issued_on"][:4]) == year]
    if len(hits) > 1:
        raise Rejected("ambiguous-original", corrigendum=corrigendum["id"], originals=sorted(hits))
    return {"corrigendum": corrigendum["id"], "file": corrigendum["file"], "cited_nit": cited["nit"], "office": offices[0], "year": year,
            "original": hits[0] if hits else None, "status": "linked" if hits else "unlinked"}
