"""Join one linked register payload to one optional, authorized terms document."""
from datetime import date
import re

from budget.model import digest, fields
from clauses import extract_sections
from clauses.wording import may_qualify
from linking import parent_key, replay
from lots.model import code
from policy.model import require
from rights.schema import canonical_origin


def text(value, limit=1024):
    require(isinstance(value, str) and 0 < len(value) <= limit and value.strip()
            and all(line.isprintable() for line in value.split("\n")), "Invalid text")
    return value


def safe(value, limit=1024):
    """Keep private columns out by construction. Reject contact-like free text too."""
    text(value, limit)
    require("@" not in value and not re.search(r"(?:\d[\W_]*){7}", value)
            and not re.search(r"(?i)\b(?:telephone|phone|mobile|whatsapp|e-?mail|fax)\b", value),
            "Review contact information offline")
    return value


def static(url, origin):
    require(canonical_origin(safe(url)) == origin and url != origin and not url.endswith("/"),
            "Unbound document location")
    return url


def read_order(panel):
    result = replay(panel)
    require(result["status"] == "linked" and len(result["parents"]) == 1
            and "deadline" not in result and "alias" not in result["parents"][0],
            "Expected one linked, local order")
    identity = result["identity"]
    links = result["links"]
    anchor = links[0]
    require(all(link["parent"] == anchor["parent"] and link["scope"] == anchor["scope"]
                for link in links) and anchor["scope"]["source_key"] == identity["source_key"],
            "Wrong invitation")
    issuer = {k: safe(identity[k]) for k in ("buyer", "source_id", "tenant", "selector", "origin")}
    scoped = anchor["scope"]
    candidate = result["candidates"][anchor["parent"]]
    scope = dict(issuer, parent=anchor["parent"], source_key=scoped["source_key"],
                 tender_id=scoped["tender_id"], reference=safe(scoped["reference"]),
                 invitation_sha256=candidate["input_sha256"],
                 lots={safe(code(link["lot"])): link["lot_id"] for link in links})
    proof = dict(register_sha256=result["source"]["sha256"], row_reference=result["observation"]["reference"],
                 body_sha256=result["body_sha256"], order_id=result["id"], native=safe(identity["native"]),
                 associations=[link["association_id"] for link in links],
                 issued_on=result["issued_on"], observed_at=result["source"]["observed_at"],
                 decided_at=result["decided_at"], link_warnings=result["warnings"],
                 discovery_warnings=[w["reason"] for w in result["discovery_warnings"]])
    payload = result["payload"]
    fields(payload, "notice", "minutes document_hash supersedes")
    return scope, proof, payload


# Whole provisions only. A modal, minimum or reference to another party's
# obligation does not establish that a bidder was subject to this criterion.
_MANY = r"(?:[2-9]|[1-9][0-9]{1,2}|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)"
_BIDDER = r"(?:(?:each|the) (?:bidder|applicant)|(?:all )?(?:bidders|applicants)) (?:shall|must)"
_CERTIFICATE = r"a (?:valid )?(?:completion |registration )?certificate"
_CRITERIA = (
    ("experience", rf"(?:at least )?{_MANY} completed (?:similar )?(?:works|contracts) are required"),
    ("experience", r"(?:at least )?(?:one|1) completed (?:similar )?(?:work|contract) is required"),
    ("experience", rf"{_BIDDER} have completed (?:at least )?{_MANY} (?:similar )?(?:works|contracts)"),
    ("experience", rf"{_BIDDER} have (?:at least )?{_MANY} years of (?:relevant )?experience"),
    ("certificate", rf"{_BIDDER} (?:submit|provide|furnish) {_CERTIFICATE}"),
    ("certificate", rf"{_CERTIFICATE} is required"),
)


def _criterion(section, lot):
    """Recognize unconditional standalone requirements in the linked SBD."""
    if (section["kind"] != "clause" or section["incomplete"] or section["warnings"]
            or section["context"] or section["conflicts"] or section["parent"]
            or section["container_id"] or section["negations"] or section["qualifiers"]
            or may_qualify(section)):
        return None
    body = " ".join(section["raw"][section["body_start"]:].split())
    for kind, pattern in _CRITERIA:
        match = re.fullmatch(pattern + r"(?: for lot ([a-z0-9._/-]+?))?\.?", body, re.I | re.ASCII)
        if match and match[1] in (None, lot):
            return kind
    return None


def read_terms(document, scope, observed):
    """Retain every C057 passage and context pointer. Do not rephrase conditions."""
    fields(document, "source hash")
    index = extract_sections(document)
    record = index["scope"]
    route = record["route"]
    notice = document["source"]["manifest"]["checklist"]["invitation"]
    require(all(scope[k] == v for k, v in record["identity"].items())
            and route["source_key"] == scope["source_key"] and route["tender_id"] == scope["tender_id"]
            and route["lot_id"] == scope["lots"].get(route["lot"])
            and route["role"] == "sbd" and route["access"] == "reviewed_copy"
            and parent_key(notice) == scope["parent"] and digest(notice) == scope["invitation_sha256"]
            and record["observed"] <= observed < record["reader_grant"]["expires"],
            "Clause evidence must match this invitation, lot and observation")
    passages = []
    for s in index["sections"]:
        passages.append(dict(id=s["id"], number=s["number"], kind=s["kind"], raw=safe(s["raw"], 8192),
                             incomplete=s["incomplete"], warnings=s["warnings"],
                             requirement=_criterion(s, route["lot"]),
                             context=[c["section_id"] for c in s["context"]],
                             pages=[(c.get("locator") or c["margin"])["page"] for c in s["citations"]]))
    return dict(hash=index["hash"], lot=route["lot"], document=route["document_id"],
                revision=route["revision_id"], parser=index["parser"], warnings=index["warnings"],
                passages=passages)


def _day(day):
    require(date.fromisoformat(day).isoformat() == day, "Invalid civil date")
    return day


def pre_bid(notice):
    fields(notice, "meeting heading", "lines footer")
    heading = safe(notice["heading"])
    require(heading.casefold() in ("pre-bid conference", "pre-bid meeting"), "Unknown event")
    event = dict(meeting=safe(code(notice["meeting"])), heading=heading, kind="pre_bid",
                 meeting_date=None, previous_date=None, attendance=None, venue=None,
                 query_close=None, bid_close=None, evidence={})
    if "footer" in notice:
        text(notice["footer"])
    lines = notice.get("lines", [])
    require(isinstance(lines, list) and len(lines) <= 16, "Invalid notice")
    for n, line in enumerate(lines, 1):
        text(line, 256)
        shift = re.fullmatch(r"Meeting shifted from (\S+) to (\S+)", line)
        deadline = re.fullmatch(r"(Meeting on|Queries close|Bids close) (\S+)", line)
        if shift:
            field, value = "meeting_date", _day(shift[2])
            event["previous_date"] = _day(shift[1])
        elif deadline:
            field = {"Meeting on": "meeting_date", "Queries close": "query_close",
                     "Bids close": "bid_close"}[deadline[1]]
            value = _day(deadline[2])
        elif line.casefold() == "mandatory attendance for site visit only":
            field, value = "attendance", dict(required=True, activity="site_visit")
        elif line.casefold() in ("venue: online", "venue: in person"):
            field, value = "venue", line[7:].lower()
        else:
            raise ValueError("Unsupported notice line")
        require(event[field] is None, "Conflicting notice fields")
        event[field] = value
        event["evidence"][field] = dict(line=n, raw=line)
    return event


def attachments(minutes, origin):
    items = minutes.get("attachments", [])
    require(isinstance(items, list) and len(items) <= 32, "Invalid attachments")
    output = []
    for i, item in enumerate(items, 1):
        fields(item, "label url")
        url, label = static(item["url"], origin), safe(item["label"])
        require(url != minutes["url"] and all(a["url"] != url for a in output), "Repeated attachment")
        role = "supplementary_drawing" if re.fullmatch(r"(?i)drawing [a-z0-9.-]+", label) else "unclassified"
        output.append(dict(item=i, role=role, label=label, url=url))
    return output
