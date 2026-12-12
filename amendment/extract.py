"""Read reviewed board rows and line-oriented transcriptions of issuer orders."""
from datetime import date
from hashlib import sha256
import re

from identity.model import encode
from lifecycle.window import instant
from lots.model import plain, unit
from network.rules import identifier
from policy.model import fields, require
from rights.schema import canonical_origin
from validators.metadata import utc

KINDS = ("Corrigendum", "Addendum", "Amendment", "Clarification")
ROUTINE = ("Tender", "Notice")
ROMAN = ("I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X")
LABELS = {"deadline": "Submission deadline", "opening": "Opening time",
          "emd": "EMD", "eligibility": "Eligibility", "specification": "Specification",
          "boq": "BOQ"}


def extract_digest(item):
    """Fingerprint the reviewed extract and its receipt together, separately from the file hash."""
    data = {k: v for k, v in item.items() if k != "extract_sha256"}
    return sha256(encode(data).encode()).hexdigest()


def day(raw):
    require(date.fromisoformat(plain(raw, 10)).isoformat() == raw, "Invalid issuer date")
    return raw


def target_label(label):
    require(re.fullmatch(r"(?:Group|Lot|Schedule|Package|Work(?: serial)?) [a-zA-Z0-9_/.-]+",
                         plain(label, 128), re.ASCII | re.I), "Ambiguous target label")
    return unit(label)


def _heading(raw):
    kind, _, native = plain(raw, 160).partition(" ")
    if native:
        plain(native, 128)
    return kind, native or None


def _value(name, raw):
    plain(raw, 1024)
    if name in ("deadline", "opening"):
        instant(raw, "issuer_local")
    elif name == "emd":
        require(re.fullmatch(r"INR [0-9]{1,15}", raw), "Expected explicit whole INR")
        return int(raw[4:])
    elif name == "boq":
        identifier(raw)
    return raw


def _clause(line, number, origin):
    pieces = line.split(" | ")
    require(len(pieces) in (5, 6), "Malformed amendment clause")
    page, clause, name, old, new = pieces[:5]
    require(re.fullmatch(r"p[1-9][0-9]{0,4}", page) and name in LABELS,
            "Unsupported page or change")
    change = dict(field=name, page=int(page[1:]), clause=plain(clause, 96), line=number,
                  before=_value(name, old), after=_value(name, new), raw=line)
    if name == "boq":
        require(len(pieces) == 6 and canonical_origin(pieces[5]) == origin and
                re.search(r"\.(?:xlsx?|csv|pdf)$", pieces[5], re.I),
                "Missing official BOQ link")
        change["url"] = pieces[5]
    else:
        require(len(pieces) == 5, "Unexpected change data")
    if name == "emd":
        change["currency"] = "INR"
    return change


def parse_order(text, origin):
    require(isinstance(text, str) and 1 <= len(text) <= 16384, "Invalid order size")
    lines = text.split("\n")
    kind, native = _heading(lines[0])
    require(kind in KINDS and len(lines) <= 18, "Unsupported order")
    values, clauses = {}, {}
    for n, line in enumerate(lines[1:], 2):
        if " | " in line:
            row = _clause(line, n, origin)
            require(row["field"] not in clauses, "Conflicting field assertions")
            clauses[row["field"]] = row
        else:
            key, marker, value = line.partition(": ")
            require(marker and key not in values, "Malformed or duplicate header")
            values[key] = plain(value, 256)
    fields(values, "Reference Issued Effective", "Buyer Scope Sequence Predecessor Supersedes Statement")
    for key in ("Buyer", "Predecessor", "Supersedes"):
        if key in values:
            identifier(values[key])
    issued, effective = day(values["Issued"]), day(values["Effective"])
    require(effective >= issued, "Retroactive order requires review")
    marker = values.get("Sequence")
    sequence = None
    if marker:
        if marker in ROMAN:
            sequence = ROMAN.index(marker) + 1
        else:
            require(re.fullmatch(r"[1-9][0-9]{0,4}", marker), "Unsupported sequence")
            sequence = int(marker)
    if kind == "Addendum" and native in ROMAN:
        printed = ROMAN.index(native) + 1
        require(sequence in (None, printed), "Conflicting printed sequence")
        sequence = printed
    label = values.get("Scope")
    if label:
        require(label.startswith("only "), "Expected one explicit target")
        label = label[5:]
        target_label(label)
    if kind == "Clarification":
        require(not clauses and values.get("Statement") in ("No date changes.", "No fields changed.")
                and not {"Predecessor", "Supersedes"} & values.keys(), "Unsupported clarification")
    else:
        require(clauses and "Statement" not in values and "Predecessor" in values,
                "Expected changes and a predecessor")
    return dict(kind=kind, native=native, headers=values, reference=values["Reference"],
                buyer=values.get("Buyer"), target=label, sequence=sequence, issued_on=issued,
                effective_on=effective, predecessor=values.get("Predecessor"),
                supersedes=values.get("Supersedes"), clauses=list(clauses.values()))


def _source(item, origins, processed_at):
    binding = item["binding"]
    fields(binding, "source_key tenant selector")
    origin = origins.get(encode(binding))
    require(origin, "Unverified source binding")
    receipt = item["receipt"]
    fields(receipt, "url sha256 observed_at access")
    require(canonical_origin(receipt["url"]) == origin and
            len(origin) + 1 < len(receipt["url"]) <= 2048, "Expected same-origin static URL")
    require(receipt["access"] == "official_link_only", "Unsupported access")
    require(re.fullmatch("[a-f0-9]{64}", plain(receipt["sha256"], 64)), "Missing document digest")
    require(utc(receipt["observed_at"]) <= utc(processed_at), "Processed before receipt")
    require(item["extract_sha256"] == extract_digest(item), "Extract or receipt changed")
    return origin


def discover(entry, origins):
    """One board observation with optional order, or a directly reviewed order."""
    fields(entry, "id processed_at", "listing document")
    identifier(entry["id"])
    processed = entry["processed_at"]
    utc(processed)
    require("listing" in entry or "document" in entry, "Missing evidence")
    candidate = dict(entry, review=[], changes=[], summary=[], delay_seconds=None)
    heading = None
    if "listing" in entry:
        listing = entry["listing"]
        fields(listing, "binding receipt extract_sha256 row", "visible_at effective_on row_number")
        if "row_number" in listing:
            require(type(listing["row_number"]) is int and listing["row_number"] > 0,
                    "Expected a one-based board row")
        origin = _source(listing, origins, processed)
        row = listing["row"]
        require(isinstance(row, str) and len(row) <= 2304, "Invalid board row")
        title, separator, link = row.partition(" | ")
        heading = _heading(title)
        require(separator and canonical_origin(link) == origin and len(link) <= 2048,
                "Missing board link")
        require(heading[0] in KINDS + ROUTINE, "Unrecognized board row")
        if "effective_on" in listing:
            day(listing["effective_on"])
        if "visible_at" in listing:
            delta = utc(listing["receipt"]["observed_at"]) - utc(listing["visible_at"])
            require(delta.total_seconds() >= 0, "Received before visible")
            candidate["delay_seconds"] = int(delta.total_seconds())
            if candidate["delay_seconds"] % 60 == 0:
                candidate["delay_minutes"] = candidate["delay_seconds"] // 60
        if heading[0] in ROUTINE:
            require("document" not in entry, "Unexpected attachment on non-amendment")
        if "document" not in entry:
            candidate.update(kind=heading[0], native=heading[1])
            if heading[0] in KINDS:
                candidate["review"].append("missing_document")
            return candidate
    document = entry["document"]
    fields(document, "binding receipt extract_sha256 text", "tender_id")
    origin = _source(document, origins, processed)
    if "tender_id" in document:
        identifier(document["tender_id"])
    order = parse_order(document["text"], origin)
    if heading:
        require(listing["binding"] == document["binding"] and link == document["receipt"]["url"],
                "Detached attachment")
        require(heading == (order["kind"], order["native"]), "Conflicting document title")
        if listing.get("effective_on", order["effective_on"]) != order["effective_on"]:
            candidate["review"].append("effective_date_conflict")
    candidate.update(order)
    return candidate
