"""B25 group 3 (Telangana): host identity versus reuse rights, service intervals, buyers, Hyderabad reposts, filing."""
from datetime import date
from urllib.parse import urlsplit

from rights import evaluate  # reuse the dated, per-host and per-action permission engine

from v3.b25.common import Rejected, at, party, ref_key

REUSE_ACTION = "metadata"  # reusing listing facts; the rights engine decides it per host, path, owner and class
FILING_FIELDS = ("channel", "address", "portal")


def host_listing_rights(directory, terms, when):
    """B25.11 A state directory link fixes the host; listing reuse is decided only under that host and action."""
    link = directory["link"]
    host = urlsplit(link["target"]).hostname
    if not host or not directory.get("observed_at"):
        raise Rejected("undated-or-hostless-directory-link", site=directory["site"])
    resource = {"id": "listing", "url": link["target"], "owner": link["owner"], "class": "listing"}
    report = evaluate(dict(terms, resources=[resource],
                           requests=[{"id": "reuse", "resource": "listing", "action": REUSE_ACTION, "at": when}]))
    decision = report["decisions"][0]
    return {"host": host, "host_basis": {"directory": urlsplit(directory["site"]).hostname,
                                         "observed_at": directory["observed_at"]},
            "reuse": {"status": decision["status"], "reason": decision["reason"], "rules": decision["rules"],
                      "snapshot": decision["snapshot"]}}


def service_intervals(contract):
    """B25.12 Performance period from the work schedule and bid window from the submission table, kept apart."""
    sched, table = contract.get("work_schedule") or {}, contract.get("submission_table") or {}
    if not sched.get("commencement") or not sched.get("completion"):
        raise Rejected("no-performance-period", contract=contract["id"])
    if not table.get("bid_open") or not table.get("bid_close"):
        raise Rejected("no-submission-window", contract=contract["id"])
    start, end = date.fromisoformat(sched["commencement"]), date.fromisoformat(sched["completion"])
    opens, closes = at(table["bid_open"]), at(table["bid_close"])
    if end < start or closes <= opens:
        raise Rejected("empty-interval", contract=contract["id"])
    return {"contract": contract["id"],
            "performance": {"start": sched["commencement"], "end": sched["completion"], "days": (end - start).days + 1},
            "submission": {"opens": table["bid_open"], "closes": table["bid_close"]}}


def industrial_buyer(order, roster):
    """B25.13 The signatory's infrastructure body is the buyer; the operating water board is a separate party."""
    buyer = party(order.get("signatory"), roster, "signatory")
    operator = party(order["operator"], roster, "operator") if order.get("operator") else None
    return {"order": order["id"], "buyer": buyer["id"], "buyer_kind": buyer["kind"],
            "operator": operator["id"] if operator else None, "operator_kind": operator["kind"] if operator else None}


def hyderabad_repost(notice, reposts, places, register):
    """B25.14 Issuer from the signature, worksite from the site schedule, repost host kept as its own field."""
    authority = party(notice.get("signature"), register, "signature")
    districts = set()
    for place in notice["site_schedule"]:
        if place not in places:
            raise Rejected("unknown-site-place", notice=notice["id"], place=place)
        districts.add(places[place])
    rows = []
    for r in reposts:
        if ref_key(r["ref"]) != ref_key(notice["id"]):
            raise Rejected("repost-ref-mismatch", board=r["board"])
        rows.append({"board": r["board"], "board_district": r["board_district"],
                     "in_work_district": r["board_district"] in districts})
    return {"notice": notice["id"], "authority": authority["id"], "worksite_districts": sorted(districts),
            "reposts": rows}


def filing_revision(original, revision):
    """B25.15 Apply only the filing fields a revision amends; the close carries forward unless explicitly extended."""
    clause = revision["clause"]
    unknown = sorted(set(clause) - set(FILING_FIELDS) - {"closes"})
    if unknown:
        raise Rejected("unknown-filing-field", rev=revision["rev"], fields=unknown)
    filing = {k: original["filing"].get(k) for k in FILING_FIELDS}
    for name in FILING_FIELDS:
        if name in clause:
            filing[name] = clause[name]
    closes, status = original["closes"], "carried-forward"
    if "closes" in clause:
        if revision.get("extends") is not True:
            raise Rejected("unflagged-deadline-change", rev=revision["rev"])
        if at(clause["closes"]) <= at(original["closes"]):
            raise Rejected("extension-not-later", rev=revision["rev"])
        closes, status = clause["closes"], "extended"
    amended = sorted(k for k in clause if k in FILING_FIELDS)
    return {"tender": original["id"], "rev": revision["rev"], "filing": filing, "closes": closes,
            "deadline": status, "amended": amended,
            "carried": sorted(k for k in FILING_FIELDS if k not in amended and filing[k] is not None)}
