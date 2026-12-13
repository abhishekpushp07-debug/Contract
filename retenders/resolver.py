"""Evaluate direct procurement lineage, keeping each call and lot addressable."""
from collections import Counter
from copy import deepcopy
import json
import re

from identity.model import MAX_INPUT, encode, key
from lots.model import bounded, plain, unit
from network.rules import identifier
from policy.model import fields, require
from rounds.lineage import _eligible, _terminal_before
from validators.metadata import utc

from .evidence import _known, prepare


_ORDINALS = "first second third fourth fifth sixth seventh eighth ninth tenth".split()


def _index(wording):
    marker = wording.casefold().split()
    if len(marker) != 2 or marker[1] not in ("call", "round", "invitation"):
        return None
    number = marker[0]
    if number in _ORDINALS:
        return 1 + _ORDINALS.index(number)
    match = re.fullmatch(r"([1-9][0-9]?)(st|nd|rd|th)?", number)
    if match:
        value = int(match[1])
        suffix = "th" if 11 <= value <= 13 else {1: "st", 2: "nd", 3: "rd"}.get(value % 10, "th")
        if match[2] in (None, suffix):
            return value
    return None


def _claims(new):
    fact = new["fields"].get("extra_lineage")
    if not fact:
        return []
    claims, seen, targets, prior = [], set(), set(), set()
    for part in fact["raw"].split(" || "):
        cells = part.split(" | ")
        require(len(cells) == 5 and cells[0].startswith("Replaces "), "Invalid predecessor clause")
        portal = _known(cells[0].removeprefix("Replaces "))
        reference, year, wording = map(_known, cells[1:4])
        require(re.fullmatch(r"[1-9][0-9]{3}-[0-9]{2}", year)
                and (int(year[:4]) + 1) % 100 == int(year[-2:]), "Invalid cited year")
        require(portal != new["portal_id"], "A call cannot replace itself")
        require(portal not in prior, "Group all mappings for a predecessor under one identity")
        prior.add(portal)
        for pair in cells[4].split("; "):
            left, arrow, right = pair.partition(" -> ")
            require(arrow, "Missing lot target")
            _, old_lot = unit(left)
            _, new_lot = unit(right)
            require(new_lot in new["lots"] and new["lots"][new_lot]["label"] == right,
                    "Wrong successor lot label")
            token = portal, old_lot, new_lot
            require(token not in seen and len(seen) < 64, "Duplicate or excessive mapping")
            seen.add(token)
            targets.add(new_lot)
            claims.append(dict(predecessor=portal, reference=reference, financial_year=year,
                               wording=wording, old_lot=old_lot, old_label=left, new_lot=new_lot))
    require(targets == new["lots"].keys(), "Incomplete successor mapping")
    return claims


def _same_channel(a, b):
    return _eligible(a["register"]["parent"], b["register"]["parent"])


def _block(old, new, rows, claim):
    a, b = rows[old["portal_id"]], rows[new["portal_id"]]
    if not _same_channel(a, b):
        return "different_authority"
    if any(old[k] != claim[k] for k in ("reference", "financial_year", "wording")):
        return "different_prior_identity"
    for key in ("division", "district"):
        if not old[key] or not new[key]:
            return "missing_" + key
        if old[key] != new[key]:
            return "different_" + key
    if old["issued_on"] >= new["issued_on"]:
        return "unproven_chronology"
    prior, current = old["call_index"], new["call_index"]
    if not prior or not current or prior >= current:
        return "unproven_call_sequence"
    lot = claim["old_lot"]
    if lot not in old["lots"] or old["lots"][lot]["label"] != claim["old_label"]:
        return "different_prior_lot"
    before = old["lots"][lot]["worksites"]
    after = new["lots"][claim["new_lot"]]["worksites"]
    if before and after and set(before) != set(after):
        return "different_worksites"
    if not _terminal_before(a, lot, new["issued_on"]):
        return "prior_closure_unproven"
    return None


def _possible(records, rows, new):
    """A weak overlap can only suggest a manual review."""
    queue = []
    for name, old in records.items():
        if (old["issued_on"] >= new["issued_on"] or
                not _same_channel(rows[name], rows[new["portal_id"]]) or
                old["division"] != new["division"]):
            continue
        signals = []
        if old["title"].casefold() == new["title"].casefold():
            signals.append("title")
        if old["district"] and old["district"] == new["district"]:
            signals.append("district")
        if signals:
            queue.append(dict(predecessor=name, reason="possible", signals=signals))
    return queue


def _delta(a, b):
    if a and b and (a["item"], a["unit"]) == (b["item"], b["unit"]):
        return dict(item=b["item"], unit=b["unit"], change=b["quantity"] - a["quantity"])
    return None


def _available(row):
    return max([row["timeline"][0]["available_at"]] + [
        obs["processed_at"] for order in row["timeline"][1:] for obs in order["observations"]])


def _bind(records, rows, new):
    claims = _claims(new)
    if not claims:
        return [], _possible(records, rows, new), []
    edges, queue, unresolved = [], [], []
    left = Counter((c["predecessor"], c["old_lot"]) for c in claims)
    right = Counter(c["new_lot"] for c in claims)
    for claim in claims:
        prior = claim["predecessor"]
        old = records.get(prior)
        if old is None:
            unresolved.append(dict(claim, status="unresolved", citation=new["fields"]["extra_lineage"]))
            continue
        blocker = _block(old, new, rows, claim)
        if blocker:
            queue.append(dict(claim, reason=blocker))
            continue
        a, b = claim["old_lot"], claim["new_lot"]
        delta = None
        if left[prior, a] == right[b] == 1:
            delta = _delta(old["lots"][a]["measure"], new["lots"][b]["measure"])
        current = new["portal_id"]
        binding = key("lineage", old["tender_id"], a, new["tender_id"], b,
                      old["source"], new["source"], old["schedule"], new["schedule"],
                      old["orders"], new["orders"])
        edges.append(dict(id=binding, predecessor=prior, successor=current,
                          old_lot=a, new_lot=b, status="verified", quantity_delta=delta,
                          available_at=max(_available(rows[prior]), _available(rows[current])),
                          citation=new["fields"]["extra_lineage"], reason=new["fields"].get("extra_reason")))
    return edges, queue, unresolved


def _reviews(panel, edges):
    index = {e["id"]: e for e in edges}
    history, sample = [], {}
    for edge in edges:
        history.append(dict(edge=edge["id"], action="verify", at=edge["available_at"],
                            citation=edge["citation"]))
    for item in bounded(panel.get("reviews", []), "reviews", 128):
        fields(item, "edge action at operator citation", "correct")
        identifier(item["edge"])
        identifier(item["operator"])
        plain(item["citation"], 512)
        edge = index.get(item["edge"])
        require(edge and edge["status"] == "verified", "Unknown, stale or reversed link")
        require(utc(edge["available_at"]) <= utc(item["at"]) <= utc(panel["known_at"]),
                "Review outside evidence window")
        if item["action"] == "revoke":
            require("correct" not in item and (item["edge"] not in sample or
                    sample[item["edge"]]["at"] <= item["at"]), "Invalid reversal")
            edge["status"] = "revoked"
        else:
            require(item["action"] == "audit" and type(item.get("correct")) is bool
                    and item["edge"] not in sample, "Invalid or repeated audit")
            sample[item["edge"]] = item
        history.append(item)
    checked = len(sample)
    correct = sum(x["correct"] for x in sample.values())
    return history, dict(reviewed=checked, correct=correct,
                         precision_percent=round(correct * 100 / checked, 6) if checked else None)


def _project(panel):
    fields(panel, "current invitations orders known_at as_of", "syndication reviews files lookup")
    records, rows, postings, warnings = prepare(panel)
    current = panel["current"]
    new = records[current]
    for name, record in records.items():
        record["call_index"] = _index(record["wording"])
        require(name == current or "extra_lineage" not in record["fields"],
                "Supply only direct predecessors and their founding registers")
    edges, queue, unresolved = _bind(records, rows, new)
    history, sample = _reviews(panel, edges)
    live = [e for e in edges if e["status"] == "verified"]
    for edge in live:
        old = records[edge["predecessor"]]
        new["predecessors"].append(dict(portal_id=old["portal_id"], lot=edge["old_lot"],
                                        new_lot=edge["new_lot"], edge=edge["id"], status="verified"))
        old["successors"].append(dict(portal_id=current, lot=edge["new_lot"],
                                      old_lot=edge["old_lot"], edge=edge["id"], status="verified"))
    old_urls = {doc["url"] for name, row in records.items() if name != current
                for doc in row["documents"]}
    for doc in new["documents"]:
        if doc["url"] in old_urls:
            warnings.append(dict(code="reused_document_link", id=doc["id"]))
    alerts = []
    disputed = sample["reviewed"] != sample["correct"]
    if disputed:
        warnings.append(dict(code="adverse_audit", portal_id=current))
    if live and not (disputed or queue or unresolved) and len(live) == len(edges) and any(
            lot["status"] == "open" for lot in new["lots"].values()):
        alerts.append(dict(kind="new_opportunity", portal_id=current,
                           id=key("rebid", new["profile"]["source_key"], new["tender_id"]),
                           observations=[new["observation_id"], *[p["observation_id"] for p in postings]]))
    if not live and new["call_index"] and new["call_index"] > 1:
        warnings.append(dict(code="no_confirmed_predecessor", portal_id=current))
    classification = ("rebid" if live else "pending" if queue or unresolved
                      else "revoked" if edges else "unlinked")
    detail = None
    if "lookup" in panel:
        lookup = _known(panel["lookup"])
        require(lookup in records, "Unknown detail target")
        detail = deepcopy(records[lookup])
    return dict(current=current, records=records, detail=detail, edges=edges,
                review_queue=queue, unresolved=unresolved,
                classification=classification, history=history, audit=sample, alerts=alerts,
                syndication=postings, as_of=panel["as_of"], known_at=panel["known_at"],
                warnings=warnings, review_required=bool(queue or unresolved or warnings),
                fetch_allowed=False, download_allowed=False, publication_allowed=False,
                notification_allowed=False)


def link_successor(new_notice):
    """Return one offline direct-lineage projection with both navigation directions."""
    try:
        raw = encode(new_notice).encode()
        require(len(raw) <= MAX_INPUT, "Oversized register")
        return deepcopy(_project(json.loads(raw)))
    except (KeyError, TypeError, IndexError, RecursionError, OverflowError) as error:
        raise ValueError("Invalid offline register") from error


def verify_lineage(new_notice, decision):
    """Rebuild a projection before relying on a stored result."""
    require(encode(link_successor(new_notice)) == encode(decision), "Decision differs from evidence")
