"""B28 group 4 (Tripura): open counts from lifecycle, departmental confirmation, funder vs buyer, reposts, cancellations."""
import re

from v3.b28.common import Rejected, day, fold, moment, ref_key

TERMINAL = ("withdrawn", "cancelled")
OPENING = ("published", "extended")


# ---------------------------------------------------------------- shared lifecycle (B28.16, B28.20)
def lifecycle(events, at):
    """B28.16/B28.20 Apply verified events in effective-time order; a withdrawal or cancellation is final."""
    state, deadline, applied, ignored = None, None, [], []
    for ev in sorted(events, key=lambda e: (moment(e["effective"]), e.get("id", ""))):
        label = ev.get("id", ev["type"])
        if not ev.get("verified"):
            ignored.append({"event": label, "reason": "unverified"})
            continue
        if moment(ev["effective"]) > moment(at):
            ignored.append({"event": label, "reason": "after-observation"})
            continue
        if state in TERMINAL:
            ignored.append({"event": label, "reason": "after-" + state})
            continue
        if ev["type"] in OPENING:
            deadline = ev["deadline"]
        elif ev["type"] not in TERMINAL:
            raise Rejected("event-type-unknown", event=label)
        state = ev["type"]
        applied.append(label)
    if state is None:
        status = "unknown"
    elif state in TERMINAL:
        status = state
    else:
        status = "open" if moment(at) < moment(deadline) else "closed"
    return {"status": status, "deadline": deadline, "applied": applied, "ignored": ignored}


# ---------------------------------------------------------------- B28.16
def open_count(hits, events, at):
    """B28.16 Count a search hit as open only when its latest verified lifecycle event leaves it open at `at`."""
    by_bid = {}
    for ev in events:
        by_bid.setdefault(ev["bid"], []).append(ev)
    rows, unverified = [], []
    for hit in sorted(hits, key=lambda h: h["id"]):
        life = lifecycle(by_bid.get(hit["id"], []), at)
        unverified += ["%s:%s" % (hit["id"], i["event"]) for i in life["ignored"] if i["reason"] == "unverified"]
        rows.append({"id": hit["id"], "ref": ref_key(hit["ref"]), "search_status": hit["search_status"],
                     "status": life["status"], "deadline": life["deadline"]})
    open_ids = [r["id"] for r in rows if r["status"] == "open"]
    return {"rows": rows, "open": open_ids, "open_count": len(open_ids),
            "excluded": [{"id": r["id"], "reason": r["status"]} for r in rows if r["status"] != "open"],
            "unverified_events": unverified}


# ---------------------------------------------------------------- B28.17
OFFICE = re.compile(r"Executive Engineer,\s*([^,]+Division)")


def confirm_from_notice(notice, summary, observed_at):
    """B28.17 Office and submission status come from the departmental notice's latest filing instruction."""
    ref = ref_key(notice["ref"])
    match = OFFICE.search(notice["header"])
    if not match:
        raise Rejected("issuing-office-unreadable", ref=ref)
    if not notice["filing"]:
        raise Rejected("filing-instructions-missing", ref=ref)
    latest = max(notice["filing"], key=lambda f: (day(f["issued_on"]), f["source"]))
    status = "open" if moment(observed_at) < moment(latest["last_date"]) else "closed"
    search = summary["status"] if ref_key(summary["ref"]) == ref else None
    return {"ref": ref, "issuing_office": match.group(1).strip(), "deadline": latest["last_date"],
            "per": latest["source"], "status": status, "observed_at": observed_at, "search_says": search,
            "search_agrees": search == status}


# ---------------------------------------------------------------- B28.18
FUNDED = re.compile(r"funded by\s+(.+?),?\s+under\b")


def read_electrification(tender, offices):
    """B28.18 Buyer from the inviting office; the rural development grant goes to funding sources, whatever the heading."""
    ref = ref_key(tender["ref"])
    code = tender.get("inviting_authority", {}).get("office_code")
    if code not in offices:
        raise Rejected("inviting-office-unresolved", ref=ref)
    match = FUNDED.search(tender["funding_clause"])
    if not match:
        raise Rejected("funding-clause-unreadable", ref=ref)
    named = fold(match.group(1))
    funders = [c for c, o in sorted(offices.items()) if fold(o["name"]) == named]
    if not funders:
        raise Rejected("funder-unresolved", ref=ref, funder=match.group(1))
    if code in funders:
        raise Rejected("buyer-is-funder", ref=ref)
    return {"ref": ref, "buyer": {"office_code": code, "agency": offices[code]["agency"], "name": offices[code]["name"]},
            "funding_sources": [{"office_code": c, "agency": offices[c]["agency"]} for c in funders]}


# ---------------------------------------------------------------- B28.19
def read_repost(original, repost):
    """B28.19 The district signatory stays buyer of a council repost; the council is kept as republication source."""
    ref = ref_key(original["ref"])
    bodies = [p for p in repost["pages"] if p["kind"] == "body" and ref_key(p["ref"]) == ref]
    if len(bodies) != 1:
        raise Rejected("original-body-not-found", ref=ref, found=len(bodies))
    sig, body = original["signature"], bodies[0]["signature"]
    if (body["buyer_code"], body["designation"]) != (sig["buyer_code"], sig["designation"]):
        raise Rejected("signature-differs", ref=ref)
    covers = [p["signature"]["buyer_code"] for p in repost["pages"] if p["kind"] == "cover"]
    return {"ref": ref, "buyer": sig["buyer_code"], "signatory": sig["designation"],
            "sources": [{"url": original["url"], "role": "original"},
                        {"url": repost["url"], "role": "republication", "by": repost["council"]}],
            "forwarded_by": covers}


# ---------------------------------------------------------------- B28.20
def bid_state(listing, events, at):
    """B28.20 Order official events by effective time; a cancellation supersedes an earlier extension."""
    life = lifecycle(events, at)
    return {"ref": ref_key(listing["ref"]), "status": life["status"], "deadline": life["deadline"],
            "applied": life["applied"], "ignored": life["ignored"], "listing_deadline": listing["shown_deadline"],
            "listing_disagrees": life["status"] in TERMINAL and moment(listing["shown_deadline"]) > moment(at)}


# ---------------------------------------------------------------- B28-4
def group_check(fx):
    """B28-4 A withdrawn listing still visible in search never counts as an open opportunity."""
    counted = open_count(fx["hits"], fx["events"], fx["at"])
    confirmed = confirm_from_notice(fx["notice"], fx["summary"], fx["at"])
    visible = [h["id"] for h in fx["hits"]]
    return {"visible": visible, "open": counted["open"], "open_count": counted["open_count"],
            "visible_not_open": counted["excluded"],
            "department_notice": {"ref": confirmed["ref"], "status": confirmed["status"],
                                  "search_agrees": confirmed["search_agrees"]}}
