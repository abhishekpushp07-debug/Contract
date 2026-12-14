"""B11 group 4 controls: the BSPTCL 46 lag, a board-published GeM cancellation, Muzaffarpur, Madhubani and Samastipur."""
import re
from copy import deepcopy
from datetime import datetime

from gem.reader import NUMBER  # reuse the repository's GeM bid-number grammar
from values.fields import _DIGITS
from v3.b11.census import apply_correction
from v3.b11.common import IST, Rejected, at, digest, host, minutes, stamp

ORDER = ("publication", "discovery", "alert")


def late_change(events, original_close, new_close):
    """B11.16 Order publication, discovery and alert, measure each lag and flag an alert after the old cutoff."""
    clocks = {e["kind"]: at(e["at"]) for e in events}
    if set(clocks) != set(ORDER):
        raise Rejected("timeline-incomplete", kinds=sorted(clocks))
    if not clocks["publication"] <= clocks["discovery"] <= clocks["alert"]:
        raise Rejected("timeline-out-of-order")
    close = at(original_close)
    return {"order": [[k, stamp(clocks[k])] for k in ORDER], "original_close": original_close, "new_close": new_close,
            "publication_lead_min": minutes(clocks["publication"], close),
            "discovery_lag_min": minutes(clocks["publication"], clocks["discovery"]),
            "alert_lag_min": minutes(clocks["publication"], clocks["alert"]),
            "alert_minus_close_min": minutes(close, clocks["alert"]),
            "late_alert": clocks["alert"] > close, "found": True}


def board_cancellation(bids, notice, market):
    """B11.17 Cancel only the GeM bid whose full ID the board prints; marketplace confirmation stays a separate state."""
    printed = sorted({m.group(0) for m in NUMBER.finditer(notice["text"])})
    if len(printed) != 1:
        raise Rejected("bid-id-not-unique", notice=notice["id"], printed=printed)
    bid = printed[0]
    if bid not in bids:
        raise Rejected("bid-not-tracked", notice=notice["id"], bid=bid)
    out = deepcopy(bids)
    out[bid].update(status="cancelled", cancelled_by=notice["id"],
                    marketplace="confirmed-" + market[bid] if bid in market else "unresolved")
    return out


CLAUSE = re.compile(r"(\d{2})[./-](\d{2})[./-](\d{4})\D{0,12}?(\d{1,2})[:.](\d{2})")


def deadline_view(scan, listing, now):
    """B11.18 Compare the signed submission clause with the listing end; on conflict keep both and drop the countdown."""
    found = CLAUSE.search(scan["clause"].translate(_DIGITS))
    if not found:
        raise Rejected("clause-unreadable", doc=scan["doc"])
    day, month, year, hour, minute = (int(g) for g in found.groups())
    signed = datetime(year, month, day, hour, minute, tzinfo=IST)
    shown = at(listing["display_end"])
    facts = [{"source": "signed-scan", "doc": scan["doc"], "page": scan["page"], "value": stamp(signed)},
             {"source": "district-listing", "url": listing["url"], "value": stamp(shown)}]
    if signed == shown:
        return {"state": "agreed", "deadline": stamp(signed), "countdown_min": minutes(at(now), signed), "facts": facts}
    return {"state": "conflict", "deadline": None, "countdown_min": None, "facts": facts}


def attachment_buyer(notices, bodies):
    """B11.19 Set a buyer only from the attachment letterhead or signature; the hosting domain is never an issuer."""
    alias = {a.casefold(): b["id"] for b in bodies for a in b["aliases"]}
    out = {}
    for notice in notices:
        marks = [notice["attachment"].get(k) for k in ("letterhead", "signature")]
        named = sorted({alias[m.casefold()] for m in marks if m and m.casefold() in alias})
        state = "assigned" if len(named) == 1 else "issuer-unresolved" if not named else "issuer-conflict"
        out[notice["id"]] = {"buyer": named[0] if state == "assigned" else None, "state": state,
                             "host": host(notice["url"])}
    return out


INVITES = re.compile(r"\b(invites?|(?:is|are) (?:hereby )?invited)\b[^.]{0,80}\b(bids?|tenders?|quotations?|proposals?)\b"
                     r"|निविदा\S* आमंत्रित", re.I)
REFERENCE = re.compile(r"\bNIT No\.?\s*([0-9]+/[0-9]{4}-[0-9]{2})", re.I)


def samastipur_results(files):
    """B11.20 Keep only files whose text invites bids under a cited reference; copies group by tender and content."""
    groups, excluded = {}, []
    for item in sorted(files, key=lambda f: f["name"]):
        invite, ref = INVITES.search(item["text"]), REFERENCE.search(item["text"])
        if not invite or not ref:
            excluded.append({"file": item["name"], "reason": "no-invitation-clause" if not invite else "no-reference"})
            continue
        key = "%s|%s" % (item["issuer"], ref.group(1))
        group = groups.setdefault(key, {"files": [], "contents": []})
        group["files"].append(item["name"])
        body = digest(" ".join(item["text"].split()))
        if body not in group["contents"]:
            group["contents"].append(body)
    return {"opportunities": groups, "excluded": excluded}


def reconstruct_extension(invitations, orders, correction, events, bids, cancellation, market, scan, listing, now):
    """B11-4 Rebuild the late BSPTCL extension with its lag while unrelated lots, bids and district facts keep their values."""
    updated = apply_correction(invitations, orders, correction)
    key = "|".join((correction["company"], correction["division"], correction["nit"]))
    original = sorted({invitations[key]["lots"][lot]["close"] for lot in correction["lots"]})
    if len(original) != 1:
        raise Rejected("mixed-original-close", lots=correction["lots"])
    changed = sorted("%s#%s" % (k, lot) for k in updated for lot in updated[k]["lots"]
                     if updated[k]["lots"][lot] != invitations[k]["lots"][lot])
    after = board_cancellation(bids, cancellation, market)
    return {"invitations": updated, "changed_lots": changed,
            "timeline": late_change(events, original[0], correction["close"]),
            "bids_changed": sorted(b for b in after if after[b] != bids[b]), "bids": after,
            "muzaffarpur": deadline_view(scan, listing, now)}
