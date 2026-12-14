"""B27 group 1 (Assam): index misses, flood-control eligibility, works versus utility, council purchaser, amendments."""
import re

from v3.b27.common import Rejected, digest, fold_digits, host, party, ref_key


# ---------------------------------------------------------------- B27.01
def freeze_sample(rows, window, frozen_on):
    """B27.01 Freeze the dated department-board sample; every row must fall inside the audit window."""
    for row in rows:
        if not window["start"] <= row["published_on"] <= window["end"]:
            raise Rejected("sample-outside-window", row=row["id"], published_on=row["published_on"])
    ordered = sorted(rows, key=lambda r: r["id"])
    return {"window": dict(window), "frozen_on": frozen_on, "rows": ordered, "digest": digest(ordered)}


def index_misses(frozen, index):
    """B27.01 Subtract state-index references listed inside the same window; what remains counts as a miss."""
    if digest(frozen["rows"]) != frozen["digest"]:
        raise Rejected("sample-changed-after-freeze", frozen=frozen["digest"])
    window = frozen["window"]
    listed = {}
    for entry in index:
        listed.setdefault(ref_key(entry["ref"]), []).append(entry["listed_on"])
    rows = []
    for row in frozen["rows"]:
        dates = sorted(listed.get(ref_key(row["ref"]), []))
        inside = [d for d in dates if window["start"] <= d <= window["end"]]
        if inside:
            status, reason = "listed", None
        else:
            status = "miss"
            reason = "index-entry-after-cutoff" if any(d > window["end"] for d in dates) else (
                "index-entry-before-window" if dates else "absent-from-index")
        rows.append({"id": row["id"], "department": row["department"], "ref": row["ref"], "status": status,
                     "listed_on": inside[0] if inside else None, "reason": reason})
    misses = [r["id"] for r in rows if r["status"] == "miss"]
    return {"window": dict(window), "sample_digest": frozen["digest"], "rows": rows, "sampled": len(rows),
            "misses": misses, "miss_count": len(misses)}


# ---------------------------------------------------------------- B27.02
OFFER = re.compile(r"\b(?:bids?|tenders?|offers?|quotations?) (?:are|is) (?:hereby )?invited\b"
                   r"|\binvites? (?:sealed |online )?(?:bids?|tenders?|offers?|quotations?)\b"
                   r"|\brequest for (?:offers?|proposals?|quotations?)\b", re.I)
FLOOD_SCOPE = re.compile(r"\b(?:embankment|flood protection|anti[- ]erosion|bund|spur)\b", re.I)


def flood_control(notices, as_of):
    """B27.02 Flood control is assigned only to an open procurement: request for offers, bid terms, open status."""
    rows, procurement, eligible, excluded = [], [], [], []
    for n in sorted(notices, key=lambda n: n["id"]):
        terms = n.get("bid_terms") or {}
        if not OFFER.search(n["body"]):
            reason = "no-request-for-offers"
        elif not terms.get("closes") or not (terms.get("emd") or terms.get("form_fee")):
            reason = "no-bid-terms"
        else:
            reason = None
        if reason:
            excluded.append({"id": n["id"], "reason": reason})
            continue
        procurement.append(n["id"])
        is_open = terms["closes"] > as_of
        purpose = "flood-control" if FLOOD_SCOPE.search(n["subject"]) else None
        if is_open and purpose:
            eligible.append(n["id"])
        rows.append({"id": n["id"], "open": is_open, "purpose": purpose,
                     "eligible": bool(is_open and purpose)})
    return {"as_of": as_of, "procurement": rows, "counts": {"procurement": len(procurement),
                                                             "flood_control": len(eligible)},
            "eligible": eligible, "excluded": excluded}


# ---------------------------------------------------------------- B27.03
def contract_pairs(documents, register):
    """B27.03 One contract per signed contract ID: buyer from the signature, scope from the schedule of works."""
    contracts = {}
    for doc in documents:
        body = party(doc.get("signature"), register, "signature")
        cid = ref_key(doc["contract_id"])
        row = {"contract_id": doc["contract_id"], "buyer": body["id"], "buyer_kind": body["kind"],
               "scope": doc["schedule"]["kind"], "asset": doc["schedule"]["asset"]}
        if cid in contracts and contracts[cid]["buyer"] != row["buyer"]:
            raise Rejected("contract-id-buyer-conflict", contract=doc["contract_id"],
                           buyers=sorted([contracts[cid]["buyer"], row["buyer"]]))
        contracts.setdefault(cid, row)
    by_asset = {}
    for cid in sorted(contracts):
        by_asset.setdefault(contracts[cid]["asset"], []).append(contracts[cid]["contract_id"])
    return {"contracts": [contracts[c] for c in sorted(contracts)], "by_asset": by_asset}


# ---------------------------------------------------------------- B27.04
def attribute(observation, register, boards):
    """B27.04 The printed issuer is the purchaser; the board that serves the file is recorded only as host."""
    issuer = party(observation.get("issuer_text"), register, "issuer")
    board_host = host(observation["url"])
    if board_host not in boards:
        raise Rejected("unknown-board", invitation=observation["id"], host=board_host)
    hosted_by = boards[board_host]
    return {"invitation": observation["id"], "ref": observation["ref"], "file_sha256": observation["file_sha256"],
            "purchaser": issuer["id"], "purchaser_kind": issuer["kind"], "register_entry": issuer["entry"],
            "host": {"board": board_host, "body": hosted_by}, "hosted_elsewhere": hosted_by != issuer["id"]}


def purchaser_tally(attributions):
    """B27.04 Count invitations per purchaser, never per hosting body."""
    tally = {}
    for a in attributions:
        tally[a["purchaser"]] = tally.get(a["purchaser"], 0) + 1
    return dict(sorted(tally.items()))


# ---------------------------------------------------------------- B27.05
CITED = re.compile(r"(\d{4}-\d{2})/(\d+)\s*$")


def resolve_amendment(amendment, tenders):
    """B27.05 Keep the Assamese reference verbatim; fold digits and look up within the same division and year."""
    folded = fold_digits(amendment["ref_verbatim"])
    match = CITED.search(folded)
    if not match:
        raise Rejected("unparsed-reference", amendment=amendment["id"])
    lookup = {"division": amendment["division"], "year": match.group(1), "serial": str(int(match.group(2)))}
    terms = {t["id"]: dict(t["terms"]) for t in tenders}
    parent = [t for t in tenders if (t["division"], t["year"], str(int(t["serial"]))) ==
              (lookup["division"], lookup["year"], lookup["serial"])]
    if len(parent) > 1:
        raise Rejected("ambiguous-parent", amendment=amendment["id"], parents=sorted(t["id"] for t in parent))
    if parent:
        terms[parent[0]["id"]].update(amendment["changes"])
        status, reason, pid = "resolved", None, parent[0]["id"]
    else:
        same_serial = sorted(t["id"] for t in tenders if t["division"] == lookup["division"]
                             and str(int(t["serial"])) == lookup["serial"])
        status, pid = "unresolved", None
        reason = "year-not-in-division" if same_serial else "no-parent-in-division"
    return {"amendment": amendment["id"], "ref_verbatim": amendment["ref_verbatim"], "lookup": lookup,
            "status": status, "parent": pid, "reason": reason, "terms": terms}
