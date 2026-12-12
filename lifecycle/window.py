"""Reconstruct one approved lot's submission schedule on two independent clocks."""
from datetime import date, datetime
import re

from identity.model import encode, MAX_INPUT
from network.rules import identifier
from policy.model import fields, require, rows
from rights.schema import canonical_origin
from validators.metadata import utc


def instant(value, clock, *, allow_day=False):
    """Return a comparable stamp without adding a timezone to a civil time."""
    require(clock in ("utc", "issuer_local"), "Unsupported effective clock")
    if clock == "utc":
        utc(value)
        return value
    require(isinstance(value, str), "Expected a civil date or time")
    if allow_day and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        return date.fromisoformat(value).isoformat()
    require(re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}(?::[0-9]{2})?", value),
            "Expected an issuer-local timestamp")
    return datetime.fromisoformat(value).isoformat(timespec="seconds")


def effective_key(event, clock):
    """Compare timed assertions to the second, retaining day-only date precision."""
    return instant(event["effective_at"], clock, allow_day=True)


def _citation(value):
    fields(value, "source_key url sha256", "page cell")
    identifier(value["source_key"])
    canonical_origin(value["url"])
    require(len(value["url"]) <= 2048 and isinstance(value["sha256"], str)
            and re.fullmatch(r"[a-f0-9]{64}", value["sha256"]), "Missing document digest")
    if "page" in value:
        require(type(value["page"]) is int and value["page"] > 0, "Invalid citation page")
    if "cell" in value:
        cell = value["cell"]
        fields(cell, "table row column")
        identifier(cell["table"])
        require(all(type(cell[k]) is int and cell[k] > 0 for k in ("row", "column")),
                "Invalid citation cell")


def project_window(events, *, as_of, known_at, clock):
    """Evaluate a caller-verified, single-lot chain. No issuer declarations inferred."""
    cutoff = instant(as_of, clock)
    utc(known_at)
    require(len(rows(events, "events")) <= 256 and len(encode(events).encode()) <= MAX_INPUT,
            "Oversized schedule")
    visible = {}
    for item in events:
        fields(item, "id effective_at observed_at processed_at evidence deadline",
               "predecessor previous_deadline")
        identifier(item["id"])
        when = effective_key(item, clock)
        require(utc(item["observed_at"]) <= utc(item["processed_at"]), "Premature processing")
        if item["processed_at"] > known_at or when > cutoff:
            continue
        _citation(item["evidence"])
        instant(item["deadline"], clock)
        require(item["id"] not in visible, "Duplicate schedule ID")
        visible[item["id"]] = item

    # Follow explicit edges. A missing ancestor or two competing successors
    # cannot be repaired by picking the most recent crawl or longest deadline.
    children = {}
    for item in visible.values():
        if "predecessor" in item:
            identifier(item["predecessor"])
            require("previous_deadline" in item, "Missing prior deadline")
        else:
            require("previous_deadline" not in item, "Missing deadline predecessor")
        key = item.get("predecessor")
        require(key not in children, "Competing schedules")
        children[key] = item

    chain = []
    prior = None
    while prior in children:
        item = children.pop(prior)
        if chain:
            parent = chain[-1]
            require(instant(item["previous_deadline"], clock) == instant(parent["deadline"], clock),
                    "Prior deadline mismatch")
            require(effective_key(parent, clock) <= effective_key(item, clock),
                    "Deadline revision predates its predecessor")
            require(item["evidence"]["source_key"] == parent["evidence"]["source_key"],
                    "Deadline source changed")
        prior = item["id"]
        chain.append(item)
    require(not children, "Broken schedule chain")
    if not chain:
        return dict(status="unknown", deadline=None, reopened=False, event_id=None, chain=[])

    last = chain[-1]
    elapsed = instant(last["deadline"], clock) <= cutoff
    # A fresh projection may reopen a previously elapsed view even when
    # the issuer had already extended the deadline before the old close.
    reopened = not elapsed and any(instant(x["deadline"], clock) <= cutoff for x in chain[:-1])
    return dict(status="elapsed" if elapsed else "open", deadline=last["deadline"],
                reopened=reopened, event_id=last["id"], chain=[x["id"] for x in chain])
