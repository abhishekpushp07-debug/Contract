"""Validate reviewed extracts. Printed codes are strings throughout."""
from datetime import date
import re
from urllib.parse import urlsplit

from network.rules import identifier
from policy.model import fields, require, rows, text
from provenance import parse_time
from rights.schema import canonical_origin
from validators.metadata import utc

MAX_INPUT = 4 * 1024 * 1024
FACTS = ("title", "worksites", "estimate", "emd", "deadline", "opening",
         "eligibility", "specification", "extra", "status")
_CODE = r"[a-zA-Z0-9]+(?:[-./_][a-zA-Z0-9]+)*"
_LABEL = re.compile(
    rf"(?P<kind>Lot|Group|Work(?: serial)?|Package|Schedule) (?P<id>{_CODE})", re.I | re.ASCII)
_GROUP = re.compile(rf"(?<![\w./-])GR-(?P<id>{_CODE})(?![\w./-])", re.I)
_BOQ = re.compile(rf"BOQ-Lot-({_CODE})\.(?:xlsx?|csv|pdf)", re.I | re.ASCII)


def bounded(value, name, limit=256):
    require(len(rows(value, name)) <= limit, f"Too many {name}")
    return value


def plain(value, limit=1024):
    require(len(text(value, "label")) <= limit and value.isprintable() and "://" not in value,
            "Invalid label")
    return value


def code(value):
    require(re.fullmatch(_CODE, plain(value, 96)) and value.casefold() not in
            ("unknown", "none", "null", "na", "n/a", "pending", "tbd"), "Invalid lot code")
    return value


def unit(label):
    match = _LABEL.fullmatch(plain(label))
    if match:
        kind = match["kind"].lower().split()[0]
    else:
        groups = list(_GROUP.finditer(label))
        require(len(groups) == 1 and len(re.findall(r"(?i)\bGR-", label)) == 1
                and not re.search(r"(?i)\b(lot|group|package|schedule|work serial)\s+\w", label),
                "Missing or ambiguous lot label")
        match, kind = groups[0], "group"
    return kind, code(match["id"])


def amount(value):
    require(type(value) is int and 0 <= value <= 999_999_999_999_999,
            "Expected whole nonnegative INR")
    return value


def validate_facts(facts):
    fields(facts, "", " ".join(FACTS))
    for name, value in facts.items():
        if name == "worksites":
            require(bounded(value, "worksites", 32) and len(set(map(plain, value))) == len(value),
                    "Empty or repeated worksite")
        elif name in ("emd", "estimate"):
            amount(value)
        elif name in ("deadline", "opening"):
            stamp = parse_time(plain(value, 64))
            require(stamp["date"] and stamp["reason"] in (None, "missing_time", "missing_timezone"),
                    "Unsupported issuer date")
        elif name == "extra":
            require(isinstance(value, dict) and 1 <= len(value) <= 32, "Expected 1–32 source fields")
            for label, raw in value.items():
                identifier(label)
                plain(raw, 2048)
        elif name == "status":
            require(value in ("active", "withdrawn"), "Unsupported status")
        else:
            plain(value, 2048)


def _source(url, origin):
    require(isinstance(url, str) and len(url) <= 2048 and canonical_origin(url) == origin
            and urlsplit(url).path.strip("/"), "Expected a static same-origin issuer URL")


def validate_event(event, scope, origin, previous):
    required = "id scope issued_on predecessor evidence"
    fields(event, required if previous is None else required + " targets",
           "add revise documents expected combined estimate emd" if previous is None
           else "add revise documents expected combined")
    identifier(event["id"])
    require(event["scope"] == scope, "Different invitation scope")
    require(event["predecessor"] == (previous["id"] if previous else None),
            "Broken event predecessor")
    issued = date.fromisoformat(plain(event["issued_on"], 10))
    require(issued.isoformat() == event["issued_on"]
            and (not previous or event["issued_on"] >= previous["issued_on"]),
            "Invalid issuer order")
    evidence = event["evidence"]
    fields(evidence, "url access sha256 observed_at")
    _source(evidence["url"], origin)
    require(evidence["access"] == "official_link_only", "Unsupported evidence access")
    require(re.fullmatch("[0-9a-f]{64}", plain(evidence["sha256"], 64)), "Bad document digest")
    utc(evidence["observed_at"])
    require(any(event.get(k) for k in ("add", "revise", "documents", "expected", "combined")),
            "Empty event")


def document(doc, origin, tender, lots, event_id):
    fields(doc, "id role url access citation", "lot shared items")
    identifier(doc["id"])
    plain(doc["citation"])
    _source(doc["url"], origin)
    require(doc["access"] == "official_link_only", "Unsupported document access")
    role = doc["role"]
    require(role in ("nit", "sbd", "boq", "form", "corrigendum"), "Invalid document role")
    name = urlsplit(doc["url"]).path.split("/")[-1]
    match = _BOQ.fullmatch(name)
    require(not match or role == "boq", "Conflicting BOQ role")
    if "shared" in doc:
        require(doc["shared"] is True and "lot" not in doc and role in ("nit", "sbd"),
                "Unclear shared scope")
        target, basis = None, "parent"
    else:
        target = code(doc["lot"]) if "lot" in doc else None
        if match:
            require(target in (None, match[1]), "Conflicting BOQ filename")
            target = code(match[1])
        require(target in lots, "Unresolved document scope")
        basis = "lot" if "lot" in doc else "filename"
    if "items" in doc:
        require(role == "boq", "Only a BOQ has items")
        seen = set()
        for item in bounded(doc["items"], "items", 4096):
            fields(item, "number description")
            number = plain(item["number"], 64)
            plain(item["description"])
            require(number not in seen, "Repeated line in BOQ")
            seen.add(number)
    return dict(doc, lot=target, lot_id=lots[target]["lot_id"] if target else None,
                tender_id=tender, event=event_id, scope_basis=basis)
