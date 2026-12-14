"""B14 group 2 controls: MP Tenders organisation view, same-period joins, durable traces, enquiry and central buyers."""
import re

from nic.reader import _prompt  # reuse the repository's session-expiry and access-prompt wording rules
from v3.b14.common import Rejected, fold, ref

PERMITTED = ("public-org-view", "authorised-export")
HEADERS = ["S.No", "Organisation Name", "Tender Count"]
_SESSION = re.compile(r";jsessionid=|[?&](?:session|sp|jsessionid)=|\$DirectLink", re.I)
_TENDER_ID = re.compile(r"\b(20\d\d_[A-Z]+_\d+_\d+)\b")


def read_org_table(page, headers=HEADERS):
    """B14.06 Check route, expiry/access text, status and headers before parsing; a 200 expiry page is no roster."""
    if page["route"] not in PERMITTED:
        raise Rejected("route-not-permitted", route=page["route"])
    prompt = _prompt([page.get("text", "")])
    if prompt:
        state = "stale-session" if prompt == "stale_session" else "access-limited"
        return {"state": state, "status": page["status"], "roster": None,
                "restriction": {"kind": state, "status": page["status"], "url": page["url"]}}
    if page["status"] != 200:
        return {"state": "http-%d" % page["status"], "status": page["status"], "roster": None, "restriction": None}
    if page["headers"] != list(headers):
        return {"state": "unexpected-headers", "status": 200, "roster": None, "restriction": None}
    roster = {}
    for _serial, name, count in page["rows"]:
        if name in roster:
            raise Rejected("duplicate-organisation", name=name)
        roster[name] = int(count)
    return {"state": "listed" if roster else "verified-empty", "status": 200, "roster": roster, "restriction": None}


def read_routes(pages):
    """B14.06 Read the public view and the permitted export independently."""
    return {name: read_org_table(page) for name, page in sorted(pages.items())}


def join_views(org_view, loc_view):
    """B14.07 Join frozen same-filter organisation and location views on tender ID; keep office and delivery district."""
    if org_view["filters"] != loc_view["filters"]:
        raise Rejected("filter-mismatch", organisation=org_view["filters"], location=loc_view["filters"])
    places = {}
    for row in loc_view["rows"]:
        places.setdefault(row["tender_id"], set()).add(row["district"])
    joined, only_org = {}, []
    for row in sorted(org_view["rows"], key=lambda r: r["tender_id"]):
        if row["tender_id"] not in places:
            only_org.append(row["tender_id"])
            continue
        delivery = sorted(places[row["tender_id"]])
        joined[row["tender_id"]] = {"organisation": row["organisation"], "office_district": row["office_district"],
                                    "delivery_districts": delivery,
                                    "differs": delivery != [row["office_district"]]}
    org_ids = {r["tender_id"] for r in org_view["rows"]}
    return {"filters": org_view["filters"], "joined": joined, "only_org": only_org,
            "only_location": sorted(set(places) - org_ids)}


def durable(url):
    return bool(url) and not _SESSION.search(url) and bool(_TENDER_ID.search(url))


def trace_rfp(notices, listing):
    """B14.08 Take the identifier from the permitted list or a durable link; a session link alone stays unresolved."""
    out = {}
    for notice in sorted(notices, key=lambda n: n["id"]):
        matches = sorted(r["tender_id"] for r in listing
                         if fold(notice["department"]) in fold(r["organisation"])
                         and ref(notice["project_ref"]) in ref(r["reference"]))
        if len(matches) > 1:
            raise Rejected("ambiguous-trace", notice=notice["id"], candidates=matches)
        link_ok = durable(notice["detail_url"])
        if matches:
            tender_id, source = matches[0], "listing"
        elif link_ok:
            tender_id, source = _TENDER_ID.search(notice["detail_url"]).group(1), "durable-link"
        else:
            tender_id, source = None, None
        out[notice["id"]] = {"department": notice["department"], "project_ref": notice["project_ref"],
                             "tender_id": tender_id, "id_source": source, "link_durable": link_ok,
                             "state": "traced" if tender_id else "unresolved",
                             "reason": None if tender_id else ("session-link-only" if notice["detail_url"]
                                                               else "no-match")}
    return out


def attribute_enquiries(links, landings, verified):
    """B14.09 Attribute an enquiry listing to the utility only when its displayed organisation is the verified name."""
    names = {fold(n) for n in verified["names"]}
    out = {}
    for link in sorted(links, key=lambda l: l["id"]):
        landing = landings.get(link["href"])
        shown = landing["organisation"].split("||")[0] if landing else None
        if shown is not None and fold(shown) in names:
            out[link["id"]] = {"state": "attributed", "buyer": verified["cin"], "displayed": shown,
                               "notices": sorted(link["notices"])}
        else:
            out[link["id"]] = {"state": "held", "buyer": None, "displayed": shown,
                               "reason": "organisation-mismatch" if landing else "landing-unread", "notices": []}
    return out


def mp_buyers(notices, offices):
    """B14.10 A notice is an MP buyer's only on legal issuer plus purchasing unit; delivery in MP is recorded apart."""
    index = {(fold(o["issuer"]), o["unit"]): o["code"] for o in offices}
    out = {}
    for notice in sorted(notices, key=lambda n: n["id"]):
        office = index.get((fold(notice["issuer"]), notice["unit"]))
        in_mp = fold(notice["delivery_state"]) == fold("Madhya Pradesh")
        verdict = "mp-buyer" if office else ("mp-delivery-only" if in_mp else "not-mp")
        out[notice["id"]] = {"source": notice["source"], "office": office, "delivery_in_mp": in_mp,
                             "verdict": verdict}
    return {"notices": out, "mp_buyer_count": sum(v["verdict"] == "mp-buyer" for v in out.values())}


def refresh_roster(register, page_result, seen_at):
    """B14-2 Only a clean listing re-verifies the roster; an error screen keeps the old list, its old date and a gap."""
    if page_result["state"] in ("listed", "verified-empty"):
        return {"organisations": dict(page_result["roster"]), "verified_at": seen_at, "gaps": list(register["gaps"])}
    gap = {"at": seen_at, "reason": page_result["state"], "status": page_result["status"]}
    return {"organisations": dict(register["organisations"]), "verified_at": register["verified_at"],
            "gaps": list(register["gaps"]) + [gap]}


def period_view(register, org_view, loc_view, period_end):
    """B14-2 Join only when the roster was verified inside the frozen period; a stale roster yields no join."""
    if register["verified_at"] is None or register["verified_at"][:10] < period_end:
        return {"join": None, "reason": "stale-roster", "verified_at": register["verified_at"]}
    return {"join": join_views(org_view, loc_view), "reason": None, "verified_at": register["verified_at"]}
