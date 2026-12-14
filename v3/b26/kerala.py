"""B26 group 2 (Kerala): channel omissions, local works parties, board roles, district sightings, Malayalam dates."""
import re
from datetime import datetime

from v3.b26.common import Rejected, day, digest, fold, fold_digits, ref_key


# ---------------------------------------------------------------- B26.06
def channel_omissions(local_sample, department_extract, period):
    """B26.06 Local invitations in the period missing from the department board are channel omissions, not absences."""
    lo, hi = day(period["start"]), day(period["end"])
    board = {ref_key(r["issuer_ref"]): r["tender_id"] for r in department_extract
             if lo <= day(r["published_on"]) <= hi}
    checked, omissions, outside = [], [], []
    for inv in sorted(local_sample, key=lambda r: ref_key(r["issuer_ref"])):
        ref = ref_key(inv["issuer_ref"])
        if not lo <= day(inv["published_on"]) <= hi:
            outside.append(ref)
            continue
        tender = board.get(ref)
        checked.append({"ref": ref, "issuer": inv["issuer"], "kind": inv["kind"], "local_source": inv["source"],
                        "board_tender": tender, "status": "on-board" if tender else "channel-omission"})
        if tender is None:
            omissions.append({"ref": ref, "kind": inv["kind"], "channel": "department-board",
                              "reason": "absent-from-department-board", "local_source": inv["source"]})
    return {"checked": checked, "counted": len(checked), "omissions": omissions, "outside_period": outside}


# ---------------------------------------------------------------- B26.07
def read_local_works(notice, register):
    """B26.07 Contracting panchayat from the signatory's code; supervising office only from the approval block."""
    code = notice["signatory"].get("panchayat_code", "")
    panchayat = register.get(code)
    if panchayat is None:
        raise Rejected("panchayat-code-unknown", ref=notice["ref"], code=code)
    supervisor = notice["approval"].get("technical_sanction_by", "").strip()
    if not supervisor:
        raise Rejected("approval-block-missing", ref=notice["ref"])
    return {"ref": ref_key(notice["ref"]),
            "contracting": {"id": panchayat["id"], "name": panchayat["name"], "code": code,
                            "district": panchayat["district"], "signed_as": notice["signatory"]["designation"]},
            "supervising": {"office": supervisor, "sanction_no": notice["approval"]["sanction_no"]}}


# ---------------------------------------------------------------- B26.08
def _board(line, boards):
    hits = [b for b in boards if fold(line).startswith(fold(b))]
    return hits[0] if hits else None


def read_order(order, boards):
    """B26.08 Buyer from the order heading; supplier from the counterparty line; the roles never swap."""
    buyer = _board(order["heading"], boards)
    if buyer is None:
        raise Rejected("buyer-heading-unrecognised", order=order["id"])
    match = re.fullmatch(r"Supplier:\s*(.+)", order["counterparty"].strip())
    if not match:
        raise Rejected("counterparty-line-missing", order=order["id"])
    supplier = match.group(1).strip()
    if fold(supplier) == fold(buyer):
        raise Rejected("buyer-and-supplier-identical", order=order["id"])
    return {"order": order["id"], "buyer": buyer, "supplier": supplier,
            "supplier_is_board": _board(supplier, boards) is not None, "item": order["item"]}


# ---------------------------------------------------------------- B26.09
def add_sightings(bids, sightings):
    """B26.09 A district sighting with the same local reference and scope adds a source under that bid only."""
    held = {ref_key(b["bid_id"]): {"bid_id": b["bid_id"], "scope": b["scope"],
                                   "sources": [{"url": u, "role": "panchayat"} for u in b["sources"]]}
            for b in bids}
    review = []
    for s in sorted(sightings, key=lambda s: (s["seen_on"], s["url"])):
        bid = held.get(ref_key(s["local_ref"]))
        if bid is None or fold(bid["scope"]) != fold(s["scope"]):
            review.append({"local_ref": s["local_ref"], "url": s["url"],
                           "reason": "no-panchayat-bid" if bid is None else "scope-differs"})
            continue
        if not any(src["url"] == s["url"] for src in bid["sources"]):
            bid["sources"].append({"url": s["url"], "role": "district-register", "seen_on": s["seen_on"]})
    return {"opportunity_count": len(held), "bids": [held[k] for k in sorted(held)], "review": review}


# ---------------------------------------------------------------- B26.10
ML_DATE = re.compile(r"(\d{1,2})\.(\d{1,2})\.(\d{4})")
ML_HOUR = re.compile(r"(രാവിലെ|ഉച്ചയ്ക്ക്|വൈകുന്നേരം)?\s*(\d{1,2})\s*മണി")


def parse_ml_deadline(clause):
    """B26.10 Read a Malayalam closing clause (date plus a `3 മണി` hour with its part of day) to ISO local time."""
    text = fold_digits(clause)
    date_match, hour_match = ML_DATE.search(text), ML_HOUR.search(text)
    if not date_match or not hour_match:
        raise Rejected("ml-deadline-unreadable", clause=clause)
    d, m, y = (int(x) for x in date_match.groups())
    hour = int(hour_match.group(2))
    if hour_match.group(1) in ("ഉച്ചയ്ക്ക്", "വൈകുന്നേരം") and hour < 12:
        hour += 12
    return datetime(y, m, d, hour).isoformat(timespec="minutes")


def submission_history(original, revisions):
    """B26.10 Append each dated revision to one history; earlier wording and deadline stay as recorded."""
    entries = [{"id": original["id"], "issued_on": original["issued_on"], "clause": original["clause"],
                "clause_digest": digest(original["clause"]), "deadline": parse_ml_deadline(original["clause"])}]
    for rev in sorted(revisions, key=lambda r: (r["issued_on"], r["id"])):
        if any(e["id"] == rev["id"] for e in entries):
            continue
        if day(rev["issued_on"]) < day(entries[-1]["issued_on"]):
            raise Rejected("revision-predates-history", revision=rev["id"])
        deadline = parse_ml_deadline(rev["clause"])
        entries.append({"id": rev["id"], "issued_on": rev["issued_on"], "clause": rev["clause"],
                        "clause_digest": digest(rev["clause"]), "deadline": deadline,
                        "previous": entries[-1]["deadline"], "moves_deadline": deadline != entries[-1]["deadline"]})
    return {"current": entries[-1]["deadline"], "original": entries[0]["deadline"], "history": entries}


# ---------------------------------------------------------------- B26-2
def group_check(local_sample, department_extract, period, bids, sightings, notice, register):
    """B26-2 A local tender missing from the department board stays counted once from its local source."""
    omissions = channel_omissions(local_sample, department_extract, period)
    held = add_sightings(bids, sightings)
    works = read_local_works(notice, register)
    by_ref = {ref_key(b["bid_id"]): b for b in held["bids"]}
    tenders = []
    for row in omissions["checked"]:
        bid = by_ref.get(row["ref"])
        tenders.append({"ref": row["ref"], "board": row["status"],
                        "sources": [s["url"] for s in bid["sources"]] if bid else [row["local_source"]]})
    return {"tenders": tenders, "tender_count": len(tenders), "channel_gaps": omissions["omissions"],
            "opportunity_count": held["opportunity_count"], "contracting": works["contracting"]["id"],
            "supervising": works["supervising"]["office"]}
