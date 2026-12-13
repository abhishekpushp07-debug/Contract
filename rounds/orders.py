"""Bind explicit, reviewed UTF-8 orders to an exact original invitation."""
from collections import defaultdict
from datetime import date, datetime
from hashlib import sha256
import re
from zoneinfo import ZoneInfo

from identity.model import key
from lifecycle.window import effective_key, instant
from lots.model import bounded, plain, unit
from network.rules import identifier
from policy.model import fields, require
from rights.schema import canonical_origin
from validators.metadata import utc


def _parse(text):
    require(isinstance(text, str) and 1 <= len(text) <= 4096, "Invalid order length")
    headers = {}
    for line in text.split("\n"):
        label, marker, value = line.partition(": ")
        require(marker and label not in headers, "Invalid or repeated order header")
        headers[label] = plain(value, 256)
    fields(headers, "Order Buyer Reference Issued Effective Action", "Round Year Reason Published")
    identifier(headers["Order"])
    day = headers["Issued"]
    require(date.fromisoformat(day).isoformat() == day and
            day <= instant(headers["Effective"], "issuer_local", allow_day=True),
            "Invalid issuer chronology")
    return headers


def _targets(action, lots):
    active = [lot["id"] for lot in lots if lot["status"] == "active"]
    if action == "Cancel entire NIT":
        return "cancelled", active
    if action == "Administrative withdrawal of entire NIT":
        return "withdrawn", active
    match = re.fullmatch(r"Cancel only ((?:Lot|Group|Package|Schedule|Work(?: serial)?) [A-Za-z0-9_./-]+)",
                         action)
    require(match, "Expected one explicit order")
    kind, code = unit(match[1])
    require(any(lot["id"] == code and lot["kind"] == kind for lot in lots),
            "Order cites an unknown lot or a different type of work unit")
    require(code in active, "Package already withdrawn in the register")
    return "cancelled", [code]


def _bind(item, tree, headers):
    parent = tree["parent"]
    profile = parent["profile"]
    require(item["scope"] == parent["scope"] and headers["Buyer"] == profile["buyer"]
            and headers["Reference"] == parent["scope"]["reference"]
            and headers.get("Round") == parent["round"]
            and headers.get("Year") == parent["financial_year"], "Unrelated order")
    require(headers["Issued"] >= tree["evidence"][parent["event"]]["issued_on"],
            "Order predates invitation")
    require(headers["Order"] != parent["event"], "Order collides with original event")
    receipt = item["receipt"]
    fields(receipt, "url sha256 observed_at access")
    origin = canonical_origin(profile["url"])
    require(receipt["access"] == "official_link_only"
            and canonical_origin(receipt["url"]) == origin
            and len(origin) + 1 < len(receipt["url"]) <= 2048, "Invalid issuer link")
    require(sha256(item["text"].encode()).hexdigest() == receipt["sha256"],
            "Order does not match receipt")
    # Issued is an Indian civil day. Its first possible instant is local
    # midnight, even when the independent UTC capture has the prior date.
    issued = datetime.fromisoformat(headers["Issued"]).replace(tzinfo=ZoneInfo("Asia/Kolkata"))
    observed = utc(receipt["observed_at"])
    require(issued <= observed, "Order receipt predates issuance")
    require(observed <= utc(item["processed_at"]), "Premature processing")
    event = dict(id=headers["Order"], scope=item["scope"], round=parent["round"],
                 issued_on=headers["Issued"], effective_at=headers["Effective"],
                 assertion=headers["Action"], text=item["text"])
    action = headers["Action"]
    if action.startswith("Revoke cancellation "):
        target = action.removeprefix("Revoke cancellation ")
        identifier(target)
        event.update(kind="revoked", reverses=target)
    else:
        event["kind"], event["lots"] = _targets(action, tree["lots"])
    if "Reason" in headers:
        event["reason"] = headers["Reason"]
    if "Published" in headers:
        published = utc(headers["Published"])
        require(issued <= published, "Order publication predates issuance")
        require(published <= observed, "Premature receipt")
        event["published_at"] = headers["Published"]
    return event


def collect(items, trees, known_at, cutoff):
    """Keep all eligible observations, folding only exact retries of a capture."""
    orders, captures = {}, {}
    by_tender = defaultdict(list)
    for item in bounded(items, "orders", 128):
        fields(item, "scope text receipt processed_at")
        if utc(item["processed_at"]) > utc(known_at):
            continue
        headers = _parse(item["text"])
        scope = item["scope"]
        fields(scope, "tender_id reference source_key selector")
        tender = scope["tender_id"]
        identifier(tender)
        require(tender in trees, "Order lacks a visible original invitation")
        event = _bind(item, trees[tender], headers)
        receipt = item["receipt"]
        capture = receipt["url"], receipt["observed_at"]
        if capture in captures:
            require(captures[capture] == item, "Conflicting capture")
            continue
        captures[capture] = item
        binding = tender, event["id"]
        if binding in orders:
            prior = orders[binding]
            require(prior["text"] == event["text"]
                    and prior["observations"][0]["receipt"]["url"] == receipt["url"],
                    "Conflicting issuer order")
        else:
            event["observations"] = []
            orders[binding] = event
            if effective_key(event, "issuer_local") <= cutoff:
                by_tender[tender].append(event)
        observation = dict(observation_id=key("order", item), receipt=receipt,
                           processed_at=item["processed_at"])
        orders[binding]["observations"].append(observation)
    for event in orders.values():
        event["observations"].sort(key=lambda obs: obs["receipt"]["observed_at"])
    for events in by_tender.values():
        events.sort(key=lambda e: (effective_key(e, "issuer_local"), e["kind"] == "revoked", e["id"]))
        cancellable = {}
        for event in events:
            if "published_at" in event:
                event["first_seen_at"] = event["observations"][0]["receipt"]["observed_at"]
            if event["kind"] == "cancelled":
                cancellable[event["id"]] = event
            elif event["kind"] == "revoked":
                prior = cancellable.pop(event["reverses"], None)
                require(prior and prior["issued_on"] <= event["issued_on"],
                        "Missing or already revoked cancellation")
                event["lots"] = list(prior["lots"])
    return by_tender
