"""Cited observations from reviewed register transcriptions, in publication order."""
import json
import sqlite3

from budget.model import digest, fields
from identity.model import MAX_INPUT, encode, key
from lots.model import code
from policy.model import require
from .evidence import attachments, pre_bid, read_order, read_terms, safe, static, text
from .questions import parse_rows


def _revision(scope, evidence, payload, terms):
    notice = pre_bid(payload["notice"])
    if "minutes" not in payload:
        fields(payload, "notice")
        require(terms is None, "Need minutes to bind terms")
        return dict(event=notice, linked_meeting=None, evidence=evidence, sha256=None, url=None,
                    private_contacts_omitted=False, attachments=[], supersedes=None, superseded_by=None,
                    **parse_rows([], scope["lots"], None))
    fields(payload["minutes"], "meeting url rows", "attachments attendees")
    record = payload["minutes"]
    require(record["meeting"] == notice["meeting"], "Minutes refer to a different meeting")
    require(("document_hash" in payload) == (terms is not None)
            and (not terms or terms["hash"] == payload["document_hash"]), "Unbound terms")
    attendees = record.get("attendees", [])
    require(isinstance(attendees, list) and len(attendees) <= 128, "Invalid attendance list")
    for item in attendees:
        fields(item, "phone")
        text(item["phone"], 64)
    url = static(record["url"], scope["origin"])
    # Hash the reviewed content independently of its location and register metadata.
    content = digest({k: v for k, v in record.items() if k != "url"})
    table = parse_rows(record["rows"], scope["lots"], terms)
    return dict(event=notice, linked_meeting=record["meeting"], url=url, sha256=content,
                evidence=evidence, private_contacts_omitted=bool(attendees),
                attachments=attachments(record, scope["origin"]), supersedes=None,
                superseded_by=None, **table)


def _changes(older, newer):
    def keyed(revision):
        return {(q["id"], q["lot"]): q for q in revision["questions"]}

    old, new = keyed(older), keyed(newer)
    changes = []
    for pair in dict.fromkeys([*old, *new]):
        a, b = old.get(pair), new.get(pair)
        if a and b and (a["question"], a["answer"], a["status"]) == (b["question"], b["answer"], b["status"]):
            continue
        changes.append(dict(id=pair[0], lot=pair[1], before=a and a["answer"], after=b and b["answer"],
                            question_before=a and a["question"], question_after=b and b["question"],
                            status_before=a and a["status"], status_after=b and b["status"]))
    return dict(kind="new_minutes_revision", before=older["sha256"], after=newer["sha256"],
                same_url=older["url"] == newer["url"], changes=changes)


def _supersession(older, newer, link):
    fields(link, "sha256 signed signature_review")
    require(link["signed"] is True and link["sha256"] == older["sha256"]
            and newer["evidence"]["issued_on"] > older["evidence"]["issued_on"], "Wrong predecessor")
    newer["supersedes"] = dict(sha256=link["sha256"], signed=True,
                               signature_review=safe(code(link["signature_review"])))
    older["superseded_by"] = newer["sha256"]


def _alerts(scope, revision):
    # Draft an internal alert only for an evidenced, explicit relaxation.
    return [dict(id=key("clarification", scope, revision["sha256"], q["id"]),
                 kind="material_clarification", sent=False, question=q["id"], lot=q["lot"],
                 section_id=q["clause"]["section_id"], minutes_sha256=revision["sha256"])
            for q in revision["questions"] if q["material"]]


def _parse(packet):
    fields(packet, "orders", "document")
    panels = packet["orders"]
    require(isinstance(panels, list) and 1 <= len(panels) <= 8, "Expected 1 to 8 orders")
    orders = [read_order(panel) for panel in panels]
    scope = orders[0][0]
    terms = None
    if "document" in packet:
        terms = read_terms(packet["document"], scope, orders[-1][1]["decided_at"])
    revisions, comparisons, warnings = [], [], set()
    for issuer, proof, payload in orders:
        require(issuer == scope, "Changed tender, lot or issuer")
        revision = _revision(scope, proof, payload, terms)
        require(len(orders) == 1 or revision["linked_meeting"], "Notice without minutes in history")
        require(all(revision["sha256"] != r["sha256"] for r in revisions), "Repeated minutes")
        if revisions:
            prior = revisions[-1]
            prev = prior["evidence"]
            require(prior["linked_meeting"] == revision["linked_meeting"]
                    and prev["observed_at"] < proof["observed_at"] and prev["issued_on"] <= proof["issued_on"]
                    and prev["decided_at"] <= proof["decided_at"], "Unordered meeting history")
            comparisons.append(_changes(prior, revision))
            if "supersedes" in payload:
                _supersession(prior, revision, payload["supersedes"])
            else:
                warnings.add("revision_priority_unresolved")
        else:
            require("supersedes" not in payload, "Missing original minutes")
        if revision["audit"]["review"]:
            warnings.add("review_questions")
        if revision["audit"]["unanswered"]:
            warnings.add("unanswered_questions")
        if any(a["role"] == "unclassified" for a in revision["attachments"]):
            warnings.add("review_attachment")
        if proof["link_warnings"] or proof["discovery_warnings"]:
            warnings.add("review_link_evidence")
        revisions.append(revision)
    if not terms:
        warnings.add("terms_not_supplied")
    elif terms["warnings"] or any(p["warnings"] for p in terms["passages"]):
        warnings.add("review_clause_context")
    current = None if "revision_priority_unresolved" in warnings else revisions[-1]
    alerts = _alerts(scope, current) if current and "review_link_evidence" not in warnings else []
    return dict(scope=scope, terms=terms, revisions=revisions, comparisons=comparisons,
                current_sha256=current and current["sha256"], warnings=sorted(warnings),
                alerts=alerts, applied_changes=[], access="private", publisher_authenticated=False,
                coverage_certified=False, network_started=False, download_allowed=False, publication_allowed=False)


def parse_minutes(packet):
    """Read detached evidence. Report what the issuer said without editing any term."""
    try:
        raw = encode(packet).encode()
        require(len(raw) <= MAX_INPUT, "Oversized evidence")
        return _parse(json.loads(raw))
    except (KeyError, ValueError, IndexError, TypeError, AttributeError, StopIteration, RecursionError,
            OverflowError, AssertionError, OSError, sqlite3.Error):
        raise ValueError("Invalid private minutes evidence") from None


def _check(actual, expected, path):
    require(type(actual) is type(expected), "Mismatch at " + path)
    if isinstance(expected, dict):
        require(actual.keys() == expected.keys(), "Mismatch at " + path)
        for name, value in expected.items():
            _check(actual[name], value, path+"."+name)
    elif isinstance(expected, list):
        require(len(actual) == len(expected), "Mismatch at " + path)
        for i, value in enumerate(expected):
            _check(actual[i], value, path+"."+str(i))
    else:
        require(actual == expected, "Mismatch at " + path)


def validate(packet, decision):
    """Check every value and type in a stored decision against the original packet."""
    _check(decision, parse_minutes(packet), "decision")
    return True
