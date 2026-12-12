"""Project unresolved expectations and actual recovery events at a supplied clock."""

from collections import Counter
import json
from xml.etree.ElementTree import ParseError

from identity.model import MAX_INPUT, encode, key
from lots.model import bounded, plain
from policy.model import fields, require
from validators.metadata import utc
from .evidence import (binding, checklist, controlling_orders, directives, locator_reports,
                       placeholder, reviewed_terms)


def _history(doc, history, sources, end):
    """Separate the observation clock, the latest successful receipt and the current gap."""
    last_check = max(sources[r["evidence"]["source_id"]]["observed_at"] for r in doc["references"])
    if doc["review"]:
        last_check = max(last_check, doc["review"]["observed_at"])
    checks = [(a["at"], a.get("sha256"), a.get("reason")) for a in doc["attempts"]]
    if history:
        last_check = max(last_check, history["pages"][-1]["observed_at"])
        checks.extend((a["check"]["at"], a["receipt"] and a["receipt"]["sha256"],
                       a["check"]["outcome"]) for a in history["events"] if a.get("check"))
    failed = 0
    last_success = digest = since = None
    recoveries = []
    # Different mirrors may have been probed in a different order from the
    # source anchors. Successful checks at one instant must agree on bytes.
    same_instant = {}
    for when, proof, reason in sorted(checks, key=lambda c: (c[0], bool(c[1]))):
        last_check = max(last_check, when)
        if proof:
            require(same_instant.setdefault(when, proof) == proof, "Ambiguous receipts")
            if since:
                recoveries.append(dict(document_id=doc["document_id"], missing_since=since,
                                       recovered_at=when, sha256=proof))
            since, failed = None, 0
            last_success, digest = when, proof
        else:
            failed += 1
            if reason == "HTTP 404":
                since = since or when
    if doc["state"] == "expected_unlocated":
        since = doc["first_seen_at"]
    age = (utc(end) - utc(since)).days if since else None
    return dict(last_check=last_check, last_verified=last_success, last_sha256=digest,
                failed_attempts=failed, missing_since=since, missing_days=age), recoveries


def _live_hashes(history):
    page_id = history["cursor"]["page_id"]
    return {event["receipt"]["sha256"] for event in history["events"]
            if event["evidence"]["page_id"] == page_id and event["locator"] in history["live"]}


def _reason(doc, status, instructions, history, rights):
    if status["state"] == "withdrawn":
        return "lot_withdrawn"
    if doc["superseded_by"]:
        return "superseded"
    if "withdrawal" in instructions["tags"]:
        return "withdrawn"
    if instructions["kind"]:
        return instructions["kind"]
    if placeholder(doc):
        return "placeholder"
    if not doc["url"]:
        if any("href_sha256" in r["evidence"] for r in doc["references"]):
            return "unsupported_link"
        return "missing"
    if rights and rights["retrieve"]["reason"] == "bidder_only":
        return "sign_in"
    if history:
        result = history["access_state"]
        if result == "verified" and len(_live_hashes(history)) != 1:
            return "conflicting_files"
        return {"verified": "verified", "expired": "expired", "removed": "link_removed",
                "restricted": "restricted"}.get(result, "locator_" + result)
    if doc["state"] == "verified_retrieved":
        return "verified"
    if doc["last_attempt"]:
        return {"HTTP 404": "missing", "HTTP 503": "temporary_failure"}.get(
            doc["last_attempt"]["reason"], "verification_failed")
    if doc["access"] == "official_link_only":
        return "link_only"
    return "unverified"


def _route(doc, instructions, reason, rights, history):
    tags = instructions["tags"]
    ref = doc["references"][0]["reference_id"]
    url = None
    if reason in ("withdrawn", "lot_withdrawn", "superseded"):
        kind = "check_issuer_change"
        text = "Do not use this document. Ask the issuer about any replacement."
        controlling = "withdrawal" if reason == "withdrawn" else reason
        ref = tags[controlling]["evidence"]
    elif instructions["kind"]:
        kind = instructions["kind"]
        text = instructions["instruction"]
        ref = tags.get("route", {}).get("evidence", ref)
    elif history:
        kind = "request_renewal" if reason == "expired" else "review_parent"
        text = "Review the official parent page with the issuer for a current access route."
        ref = history["landing"]["evidence"]
    elif rights and rights["link"]["status"] == "allow" and reason in ("verified", "link_only"):
        kind, text, url = "official_link", "Consult the official source under its access terms.", doc["url"]
    else:
        kind = "issuer_inquiry"
        text = "Ask the issuer about the cited reference and current access requirements."
    sale = instructions["sale"] if kind == "paper_sale" else None
    return dict(kind=kind, instructions=text, sale=sale, url=url, evidence=ref)


def _entry(doc, status, register, history, rights, panel):
    info = directives(doc, register["sources"])
    require(not history or not (info["instruction"] or "withdrawal" in info["tags"]),
            "Restricted file has locator history")
    reason = _reason(doc, status, info, history, rights)
    checks, recovered = _history(doc, history, register["sources"], panel["end"])
    orders = controlling_orders(doc, register, status)
    info["tags"].update(orders)
    for order in orders.values():
        checks["last_check"] = max(checks["last_check"], order["observed_at"])
    if reason in ("office_inspection", "fee_gated", "paper_sale", "pickup", "sign_in",
                  "restricted", "withdrawn", "superseded", "lot_withdrawn", "placeholder",
                  "unsupported_link"):
        checks.update(missing_since=None, missing_days=None)
    if doc["superseded_by"]:
        requirement = "superseded"
    else:
        requirement = info["tags"].get("requirement", {}).get("value", "Unknown").lower()
    mandatory = requirement == "mandatory"
    needed = mandatory or requirement == "unknown"
    open_gap = needed and reason != "verified"
    prioritize = open_gap and status["state"] == "open" and reason != "withdrawn"
    priority = panel["open_bonus"] if prioritize else 0

    if checks["failed_attempts"] >= panel["attempt_cap"]:
        wait = "attempt_cap_manual_review"
    elif rights and rights["retrieve"]["status"] == "deny":
        wait = "policy_prohibits_retrieval"
    elif doc["access"] != "reviewed_copy":
        wait = "access_review"
    else:
        wait = "independent_review"
    # Neither a link permission nor the existence of bytes proves mirror custody.
    mirror = bool(reason == "verified" and not history and rights and rights["custody"]
                  and rights["mirror"]["status"] == "allow")
    entry = dict(**binding(doc), **checks, reason=reason, evidence=info["tags"],
                 requirement=requirement, mandatory=mandatory, unresolved=open_gap,
                 priority=priority, verified=reason == "verified", mirror_verified=mirror,
                 route=_route(doc, info, reason, rights, history), rights=rights,
                 retry=dict(job_id=key("review", doc["revision_id"]), evaluated_at=panel["end"],
                            dispatch_at=None, queued=False, hold=wait), locators=history,
                 alternates=[])
    return entry, recovered


def _alternate(row, primary, entry, end):
    fields(row, "document_id revision_id alternate_revision citation manifest", "terms")
    require(row["revision_id"] == entry["revision_id"]
            and entry["reason"] not in ("withdrawn", "lot_withdrawn", "superseded"),
            "Wrong primary revision")
    plain(row["citation"])
    register, status = checklist(row["manifest"], end)
    alt, = register["documents"]
    identity = register["identity"]
    require(status["state"] != "withdrawn" and not alt["superseded_by"] and alt["url"]
            and alt["role"] and alt["role"] != "external" and alt["role"] == entry["role"]
            and status["label"] == primary["label"] and status["lot"] == entry["lot"]
            and alt["revision_id"] == row["alternate_revision"]
            and identity["source_id"] != primary["identity"]["source_id"]
            and identity["source_key"] != primary["identity"]["source_key"]
            and status["scope"]["reference"] == primary["scope"]["reference"]
            and status["qualifiers"] == primary["qualifiers"], "Different alternate scope")
    labels = {r["label"] for r in entry["references"] if r["label"]}
    require(any(ref["label"] in labels for ref in alt["references"]), "Different issuer label")
    policies, terms = reviewed_terms(row, register, end)
    rights = policies[alt["document_id"]]
    info = directives(alt, register["sources"])
    reason = _reason(alt, status, info, None, rights)
    require(reason != "withdrawn", "Withdrawn alternate")
    checksum = alt["last_attempt"]["sha256"] if reason == "verified" else None
    primary_hash = entry["last_sha256"] if entry["verified"] else None
    if entry["locators"] and entry["verified"]:
        primary_hash, = _live_hashes(entry["locators"])
    if primary_hash and checksum:
        match = "identical_bytes" if primary_hash == checksum else "digest_conflict"
    else:
        match = "insufficient_evidence"
    checks, _ = _history(alt, None, register["sources"], end)
    return dict(**binding(alt), **checks, status=status, sources=register["sources"],
                association=row["citation"], rights=rights, terms=terms, reason=reason,
                route=_route(alt, info, reason, rights, None), sha256=checksum,
                comparison=match, equivalent=True if match == "identical_bytes" else None,
                warnings=register["warnings"])


def _summarize(entries):
    required = [r for r in entries if r["mandatory"]]
    unknown = [r for r in entries if r["requirement"] == "unknown"]
    outstanding = [r for r in entries if r["unresolved"]]
    outstanding.sort(key=lambda r: -r["priority"])
    missing = Counter(r["role"] or "unknown" for r in outstanding if r["reason"] == "missing")
    return dict(referenced=len(entries), mandatory=len(required),
                verified_mandatory=sum(r["verified"] for r in required),
                requirement_unknown=len(unknown), missing_by_role=dict(missing),
                mirror_verified=sum(r["mirror_verified"] for r in entries),
                mirror_unavailable=sum(not r["mirror_verified"] for r in entries),
                unresolved=[r["document_id"] for r in outstanding])


def _diagnose(panel):
    fields(panel, "start end attempt_cap open_bonus tenders")
    start, end = panel["start"], panel["end"]
    require(utc(start) < utc(end), "Invalid recovery period")
    for name, cap in (("attempt_cap", 64), ("open_bonus", 100)):
        require(type(panel[name]) is int and 1 <= panel[name] <= cap, "Invalid review policy")
    entries, statuses, warnings, recoveries = [], [], [], []
    sources, lots = {}, set()
    require(bounded(panel["tenders"], "tenders", 8), "Empty panel")
    for tender in panel["tenders"]:
        fields(tender, "manifest", "terms locators alternates")
        register, status = checklist(tender["manifest"], end)
        require(status["lot_id"] not in lots, "Duplicate lot")
        lots.add(status["lot_id"])
        sources.update(register["sources"])
        warnings.extend(dict(w, lot_id=status["lot_id"]) for w in register["warnings"])
        if status["state"] == "unknown":
            warnings.append(dict(code="unknown_deadline", lot_id=status["lot_id"]))
        require(len(entries) + len(register["documents"]) <= 128, "Too many documents")
        policies, status["terms"] = reviewed_terms(tender, register, end)
        histories = locator_reports(tender, end)
        indexed = {}
        for doc in register["documents"]:
            did = doc["document_id"]
            entry, events = _entry(doc, status, register, histories.pop(did, None),
                                   policies.get(did), panel)
            if entry["requirement"] == "unknown":
                warnings.append(dict(code="unconfirmed_requirement", document_id=did))
            if not entry["rights"]:
                warnings.append(dict(code="no_policy_resource", document_id=did))
            indexed[did] = entry
            entries.append(entry)
            recoveries.extend(event for event in events if start <= event["recovered_at"] <= end)
        require(not histories, "Unbound history")
        seen = set()
        for row in bounded(tender.get("alternates", []), "alternate sources", 8):
            entry = indexed[row["document_id"]]
            candidate = _alternate(row, status, entry, end)
            require(candidate["document_id"] not in seen, "Repeated alternate")
            seen.add(candidate["document_id"])
            entry["alternates"].append(candidate)
        statuses.append(status)
    return dict(start=start, end=end, attempt_cap=panel["attempt_cap"], open_bonus=panel["open_bonus"],
                sources=sources, tenders=statuses, documents=entries, summary=_summarize(entries),
                recoveries=sorted(recoveries, key=lambda e: e["recovered_at"]), warnings=warnings,
                fetch_allowed=False, download_allowed=False, mirror_allowed=False,
                publication_allowed=False)


def diagnose(panel):
    """Reconstruct one private report from caller-supplied, offline evidence."""
    try:
        encoded = encode(panel).encode()
        require(len(encoded) <= MAX_INPUT, "Input too large")
        return _diagnose(json.loads(encoded))
    except (ValueError, TypeError, KeyError, IndexError, AttributeError, OverflowError,
            RecursionError, OSError, AssertionError, ParseError):
        pass
    raise ValueError("Invalid availability evidence")


def validate(panel, decision):
    """Check proposed private output against fresh evidence, including removed fields."""
    def check(left, right, path):
        require(type(left) is type(right), "Incorrect " + path)
        if isinstance(left, dict):
            for name, value in left.items():
                child = path + "." + name if path else name
                require(name in right, "Incorrect " + child)
                check(value, right[name], child)
            require(len(left) == len(right), "Incorrect " + path)
        elif isinstance(left, list):
            require(len(left) == len(right), "Incorrect " + path)
            for i, value in enumerate(left):
                check(value, right[i], path + "." + str(i))
        else:
            require(left == right, "Incorrect " + path)
    check(diagnose(panel), decision, "")
    return True
