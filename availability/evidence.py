"""Bind dated document, route and policy evidence without acquiring a file."""

from datetime import date
from hashlib import sha256
import re
from zoneinfo import ZoneInfo

from identity.model import encode
from locators import resolve
from lots import inspect
from lots.model import bounded, plain
from manifest import discover
from policy.model import fields, require
from provenance import parse_time
from rights import evaluate
from rights.schema import canonical_origin
from validators.metadata import utc


_ISSUER_ZONE = ZoneInfo("Asia/Kolkata")


def _before(record, end):
    for clock in ("observed_at", "fetched_at", "processed_at"):
        if clock in record:
            require(utc(record[clock]) <= utc(end), "Observation outside snapshot")


def checklist(panel, end):
    """Check the full history before projecting earlier file attempts."""
    require("select" in panel, "Select one lot")
    register = discover(panel)
    tree = inspect(panel["invitation"], select=register["selected"])
    _before(tree["parent"]["evidence"], end)
    _before(tree["parent"]["profile"]["evidence"], end)
    # C033 validates issuer order but makes no assumption about acquisition
    # order. An Indian issue day must have begun by its own receipt, even
    # when the report is generated well after that day.
    for event in tree["evidence"].values():
        _before(event, end)
        received = utc(event["observed_at"]).astimezone(_ISSUER_ZONE).date()
        require(date.fromisoformat(event["issued_on"]) <= received,
                "Receipt predates the local issue day")
    for family in ("notices", "details", "listings"):
        for page in panel.get(family, []):
            _before(page["capture"], end)
            for link in page["identity"]["links"]:
                _before(link["evidence"], end)
    cut = False
    for review in panel.get("reviews", []):
        _before(review, end)
        if any(a["at"] > end for a in review.get("attempts", [])):
            cut = True
            review["attempts"] = [a for a in review["attempts"] if a["at"] <= end]

    lot, = tree["lots"]
    deadline = parse_time(lot["deadline"]) if lot["deadline"] else None
    change = next((r for r in reversed(lot["history"]) if "deadline" in r["after"]), None)
    evidence = None
    if change:
        evidence = dict(event=change["event"], citation=change["citation"],
                        receipt=tree["evidence"][change["event"]])
    if lot["status"] == "withdrawn":
        state = "withdrawn"
    elif not deadline or not deadline["utc"]:
        state = "unknown"
    else:
        state = "open" if end < deadline["utc"] else "closed"
    status = dict(scope=register["scope"], identity=register["identity"],
                  qualifiers=register["qualifiers"], lot=lot["id"], lot_id=lot["lot_id"],
                  label=lot["label"], state=state, deadline=deadline,
                  deadline_evidence=evidence, latest_event=tree["evidence"][lot["history"][-1]["event"]])
    if state == "withdrawn":
        order, = [r for r in lot["history"] if r["after"].get("status") == "withdrawn"]
        status["withdrawal"] = dict(event=order["event"], revision_id=order["revision_id"],
                                    citation=order["citation"], receipt=tree["evidence"][order["event"]])
    return (discover(panel) if cut else register), status


def locator_reports(tender, end):
    reports = {}
    for row in bounded(tender.get("locators", []), "locator histories", 8):
        fields(row, "document_id revision_id lot entry policy public_paths history")
        result = resolve(dict(row, manifest=tender["manifest"], as_of=end))
        doc = result["scope"]["document_id"]
        require(doc not in reports, "Competing locator histories")
        for event in row["history"]:
            for link in event["detail"]["identity"]["links"]:
                _before(link["evidence"], end)
        reports[doc] = result
    return reports


def reviewed_terms(tender, register, end):
    """Scope policy to the reviewed source. Rebuild each request ourselves."""
    terms = tender.get("terms")
    copies = {}
    snapshots = []
    if "terms" in tender:
        fields(terms, "source_key snapshots", "copies")
        require(len(encode(terms).encode()) <= 262144, "Excessive terms")
        require(terms["source_key"] == register["identity"]["source_key"], "Different policy tenant")
        snapshots = bounded(terms["snapshots"], "policy snapshots", 8)
        for item in snapshots:
            _before(item, end)
            bounded(item["rules"], "rules", 64)
            plain(item["evidence"])
            if "robots" in item:
                bounded(item["robots"]["disallow"], "robot exclusions", 128)
        for receipt in bounded(terms.get("copies", []), "custody attestations", 128):
            fields(receipt, "document_id revision_id sha256 snapshot rule")
            doc = receipt["document_id"]
            require(doc not in copies, "Duplicate custody attestation")
            copies[doc] = receipt

    rights = {}
    for doc in register["documents"]:
        if not doc["url"] or not doc["role"] or doc["role"] == "external":
            continue
        did = doc["document_id"]
        resource = {"id": did, "url": doc["url"], "owner": register["identity"]["buyer"],
                    "class": doc["role"]}
        custody = copies.pop(did, None)
        if custody:
            last = doc["last_attempt"]
            require(last and last["outcome"] == "retrieved" and last["sha256"] == custody["sha256"]
                    and doc["revision_id"] == custody["revision_id"], "Unbound copy")
            resource["copy"] = dict(id=did, snapshot=custody["snapshot"],
                                    rule=custody["rule"], captured_at=last["at"])
        requests = [dict(id=a, resource=did, at=end, action=a) for a in ("link", "retrieve", "mirror")]
        review = evaluate(dict(snapshots=snapshots, resources=[resource], requests=requests))
        decisions = {}
        for row in review["decisions"]:
            decisions[row["action"]] = {k: row[k] for k in ("status", "reason", "snapshot", "active")}
        rights[did] = dict(document_id=did, source_key=register["identity"]["source_key"],
                           owner=resource["owner"], role=doc["role"], custody=custody,
                           url_sha256=sha256(doc["url"].encode()).hexdigest(), **decisions)

    require(not copies, "Unknown custody attestation")
    if snapshots:
        origins = {canonical_origin(d["url"]) for d in register["documents"]
                   if d["document_id"] in rights}
        require(rights and all(s["origin"] in origins for s in snapshots), "Unrelated policy")
    return rights, snapshots


def _day(value):
    require(date.fromisoformat(value).isoformat() == value, "Invalid calendar date")
    return value


_SALE = re.compile(
    r"Paper sale ₹([1-9][0-9]{0,8}|[1-9][0-9]{0,2}(?:,[0-9]{3}){1,2}) at (.{1,160}) "
    r"on (working days|all days) from ([0-9-]+) to ([0-9-]+)"
)


def _instruction(raw):
    if raw.startswith("Paper sale "):
        sale = _SALE.fullmatch(raw)
        require(sale and _day(sale[4]) <= _day(sale[5]), "Ambiguous sale")
        return "paper_sale", dict(fee_inr=int(sale[1].replace(",", "")), location=plain(sale[2]),
                                  days=sale[3], start=sale[4], end=sale[5])
    if raw == "Bidder sign-in required":
        return "sign_in", None
    for label, kind in (("Office inspection at ", "office_inspection"),
                        ("Access after fee of ", "fee_gated"), ("Collect at ", "pickup")):
        if raw.startswith(label):
            plain(raw[len(label):])
            return kind, None
    return "restricted", None


def directives(doc, sources):
    """Only explicit register annotations can remove a pack requirement."""
    tags, routes, times = {}, set(), {}
    for ref in doc["references"]:
        label = ref["label"] or ""
        source = sources[ref["evidence"]["source_id"]]
        for tag in label.split(" :: ")[1:]:
            require(source["kind"] in ("nit", "amendment", "pre_bid"), "Non-issuer directive")
            if tag in ("Mandatory", "Optional", "Unrelated footnote"):
                group, value = "requirement", tag
            elif tag == "Withdrawn by issuer":
                require(source["kind"] == "amendment", "Withdrawal requires an issuer amendment")
                group, value = "withdrawal", tag
            elif tag.startswith("Expected available "):
                group, value = "forecast", _day(tag.removeprefix("Expected available "))
            else:
                require(_instruction(tag)[0] != "restricted", "Unknown directive")
                group, value = "route", tag
                routes.add(tag)
            cited = dict(value=value, evidence=ref["reference_id"])
            require(group not in tags or tags[group]["value"] == value, "Conflicting instructions")
            if group not in times or times[group] < source["observed_at"]:
                times[group] = source["observed_at"]
                tags[group] = cited

    if doc["route"]:
        routes.add(doc["route"])
    if routes:
        require(len(routes) == 1 and doc["access"] in ("restricted", "unknown"), "Conflicting access")
    if "withdrawal" in tags:
        require(not routes and "forecast" not in tags and not doc["attempts"], "Contradictory withdrawal")
    instruction = next(iter(routes), None)
    kind, sale = _instruction(instruction) if instruction else (None, None)
    return dict(tags=tags, instruction=instruction, kind=kind, sale=sale)


def controlling_orders(doc, register, status):
    """Resolve the actual controlling citations, independent of row order."""
    orders = {}
    if doc["superseded_by"]:
        successor, = [d for d in register["documents"] if d["document_id"] == doc["superseded_by"]]
        labels = {r["label"] for r in doc["references"] if r["label"]}
        candidates = []
        for ref in successor["references"]:
            if ref["replaces"] in labels:
                source = register["sources"][ref["evidence"]["source_id"]]
                require(source["kind"] == "amendment", "Missing replacement order")
                candidates.append((source["observed_at"], ref["reference_id"]))
        when, reference = max(candidates)
        orders["superseded"] = dict(value=successor["document_id"], evidence=reference, observed_at=when)
    if status["state"] == "withdrawn":
        withdrawal = status["withdrawal"]
        orders["lot_withdrawn"] = dict(value=withdrawal["event"], evidence=withdrawal["revision_id"],
                                       observed_at=withdrawal["receipt"]["observed_at"])
    return orders


def binding(doc):
    return {k: doc[k] for k in ("document_id", "revision_id", "lot_id", "lot", "role",
                                 "access", "references", "review", "attempts", "first_seen_at",
                                 "superseded_by")}


def placeholder(doc):
    marker = sha256(b"#").hexdigest()
    return not doc["url"] and any(r["evidence"].get("href_sha256") == marker for r in doc["references"])
