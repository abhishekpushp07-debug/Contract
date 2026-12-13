"""Read bounded issuer register rows with exact field names and clock roles."""
from hashlib import sha256
import json
import re

from identity.cli import _unique
from lots.model import bounded, code, plain
from network.rules import identifier
from policy.model import fields, require
from rights.schema import canonical_origin
from validators.metadata import utc


# Only these literal issuer declarations have defined effects. Narrative text
# never determines whether a bid succeeded.
_KINDS = {
    "Award notification": "formal_award",
    "Letter of acceptance": "loa",
    "Letter of invitation": "invitation",
    "L1 list": "provisional_ranking",
    "Tentative rank list": "provisional_ranking",
    "Decision pending": "pending",
    "Contract value amendment": "amendment",
    "Annulment of award": "award_cancellation",
    "Archived result": "archive",
    "Awardee register": "awardee_check",
}
_DETAIL = {
    "formal_award": ("award_reference", "amount tax allocations quantity unit document syndicated_copy"),
    "loa": ("award_reference", "amount tax allocations quantity unit document syndicated_copy"),
    "provisional_ranking": ("ranking", ""),
    "amendment": ("award_reference predecessor previous_amount amount", "tax document"),
    "award_cancellation": ("award_reference predecessor", "document"),
    "archive": ("award_reference predecessor", ""),
    "awardee_check": ("award_reference predecessor names", ""),
}
_TAX = {"excludes GST": "net", "includes GST": "gross"}


def _name(value):
    name = plain(value, 256)
    require(any(c.isalnum() for c in name) and name.casefold() not in
            ("na", "n/a", "none", "unknown", "null", "pending", "tbd"), "Missing name or reference")
    return name


def _names(values):
    names = [_name(name) for name in bounded(values, "names", 64)]
    require(names and len(set(names)) == len(names), "Missing or duplicate bidder")
    return names


def _quantity(value):
    require(type(value) is int and 0 < value <= 10**12, "Invalid item count")
    return value


def _allocation(row):
    entries = bounded(row["allocations"], "allocations", 64)
    counted = "quantity" in row
    require(counted == ("unit" in row), "Provide both quantity and unit")
    for entry in entries:
        fields(entry, "name units" if counted else "name")
    _names([entry["name"] for entry in entries])
    if counted:
        total = _quantity(row["quantity"])
        plain(row["unit"], 64)
        allocated = sum(_quantity(a["units"]) for a in entries)
        require(allocated <= total, "Over-allocation")
        return dict(allocated=allocated, available=total, unit=row["unit"], partial=allocated < total)


def _amount(raw, tax):
    match = re.fullmatch(r"(INR |USD |EUR |GBP |₹)([0-9]{1,15})(?:\.([0-9]{1,6}))?(m?)",
                         plain(raw, 32))
    require(match, "Unsupported award amount")
    currency, whole, fraction, suffix = match.groups()
    require(tax is None or tax in _TAX, "Unsupported amount basis")
    # Preserve source precision. The numeric value is coefficient * 10^exponent.
    decimals = len(fraction or "")
    return dict(raw=raw, currency="INR" if currency == "₹" else currency.strip(),
                decimals=decimals, coefficient=int(whole + (fraction or "")),
                exponent=(6 if suffix else 0) - decimals, basis=_TAX.get(tax, "unknown"))


def _link(url, origin=None):
    require(isinstance(url, str) and len(url) <= 2048, "Invalid URL")
    site = canonical_origin(url)
    require((not origin or site == origin) and url[len(site):].strip("/"), "Invalid issuer path")
    return site


def _document(doc, origin):
    fields(doc, "url access", "sha256")
    _link(doc["url"], origin)
    access = doc["access"]
    require(access in ("official_link_only", "bidder_sign_in", "deleted"), "Unexpected access")
    if access == "official_link_only":
        require(re.fullmatch("[0-9a-f]{64}", plain(doc.get("sha256"), 64)),
                "Expected document receipt")
    else:
        require("sha256" not in doc, "Only link receipts carry a document hash")
    return dict(doc, proof="broken" if access == "deleted" else
                "restricted" if access == "bidder_sign_in" else "receipt_only",
                verified=False, mirror_allowed=False)


def read(capture, parent, lots, as_of, known_at):
    fields(capture, "scope url observed_at fetched_at processed_at body sha256")
    origin = canonical_origin(parent["profile"]["url"])
    require(capture["scope"] == parent["scope"], "Different invitation or source")
    _link(capture["url"], origin)
    body = capture["body"]
    require(isinstance(body, str) and len(body.encode()) <= 65536, "Expected a bounded result row")
    require(sha256(body.encode()).hexdigest() == capture["sha256"], "Result digest mismatch")
    row = json.loads(body, object_pairs_hook=_unique)
    require(isinstance(row, dict), "Expected a result object")
    label = plain(row["notice"], 128) if "notice" in row else None
    kind = _KINDS.get(label, "unknown")
    required, optional = _DETAIL.get(kind, ("", ""))
    fields(row, "id buyer tenant selector reference lot effective_at published_at assertion " + required,
           "notice financial_year round extra " + optional)
    identifier(row["id"])
    require(all(row[k] == parent["profile"][k] for k in ("buyer", "tenant", "selector"))
            and row["reference"] == parent["scope"]["reference"]
            and all(row.get(k) == parent[k] for k in ("round", "financial_year")),
            "Mismatched issuer, tenant or invitation")
    lot = lots.get(code(row["lot"]))
    require(lot, "Unregistered lot")
    effective = utc(row["effective_at"])
    published = utc(row["published_at"])
    observed, fetched, processed = (utc(capture[k]) for k in
                                    ("observed_at", "fetched_at", "processed_at"))
    require(effective <= published <= min(observed, fetched)
            and max(observed, fetched) <= processed <= utc(known_at) and effective <= utc(as_of),
            "Invalid result clock or unavailable evidence")
    revisions = [r for r in lot["history"] if r["issued_on"] <= row["effective_at"][:10]]
    require(revisions, "Result predates lot")
    plain(row["assertion"], 2048)
    if "extra" in row:
        require(isinstance(row["extra"], dict) and len(row["extra"]) <= 32,
                "Invalid optional source columns")
        for name, value in row["extra"].items():
            identifier(name)
            plain(value)
    event = dict(id=row["id"], kind=kind, lot=row["lot"], lot_id=lot["lot_id"],
                 revision_id=revisions[-1]["revision_id"], effective_at=row["effective_at"],
                 published_at=row["published_at"], assertion=row["assertion"], notice=label,
                 evidence={k: v for k, v in capture.items() if k != "body"},
                 extra=row.get("extra", {}))
    if "award_reference" in row:
        event["award_reference"] = _name(row["award_reference"])
    if "predecessor" in row:
        identifier(row["predecessor"])
        event["predecessor"] = row["predecessor"]
    if "ranking" in row:
        event["ranking"] = _names(row["ranking"])
    if "names" in row:
        event["names"] = _names(row["names"])
    if "tax" in row:
        require("amount" in row, "Tax basis without amount")
        event["tax"] = plain(row["tax"], 64)
    if "amount" in row:
        event["amount"] = _amount(row["amount"], row.get("tax"))
    if "previous_amount" in row:
        event["previous_amount"] = _amount(row["previous_amount"], None)["raw"]
    if "allocations" in row:
        event["quantity"] = _allocation(row)
        event["allocations"] = row["allocations"]
    else:
        require("quantity" not in row and "unit" not in row, "Missing allocations")
    if "document" in row:
        event["document"] = _document(row["document"], origin)
    if "syndicated_copy" in row:
        require(_link(row["syndicated_copy"]) != origin, "Expected a distinct syndicator")
        event["syndicated_copy"] = row["syndicated_copy"]
    return event
