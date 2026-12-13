"""Strict review inputs. A digest checks consistency, never authenticity."""
from datetime import date, datetime
from hashlib import sha256
import json
import re

from policy.model import fields, require
from rights.schema import canonical_origin

EVENTS = ("notice", "amendment", "award", "cancellation")
ACCESS = ("open", "gated", "restricted", "unknown")
MAX_BYTES = 1_048_576


def encode(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False).encode()


def bounded(value):
    """Limit even Python callers to a shallow, finite JSON tree."""
    pending = [(value, 0)]
    size = 0
    while pending:
        item, depth = pending.pop()
        size += 1
        require(depth < 16 and size <= 100_000, "Large or recursive input")
        if type(item) is dict:
            require(len(item) <= 256 and all(type(k) is str and len(k) <= 128 for k in item),
                    "Invalid object")
            pending.extend((v, depth + 1) for v in item.values())
        elif type(item) is list:
            require(len(item) <= 8192, "Large array")
            pending.extend((v, depth + 1) for v in item)
        elif type(item) is str:
            require(len(item) <= 512, "Large field")
        else:
            require(item is None or type(item) is bool, "Invalid field type")
    payload = encode(value)
    require(len(payload) <= MAX_BYTES, "Oversized input")
    return sha256(payload).hexdigest()


def key(value):
    require(type(value) is str and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,79}", value),
            "Expected a short identifier")
    return value


def label(value):
    require(type(value) is str and 0 < len(value) <= 120 and value == value.strip()
            and any(c.isalnum() for c in value)
            and all(c.isalnum() or c in " .()-&" for c in value)
            and value.casefold().split()[0] not in ("all", "any", "every", "nationwide", "statewide"),
            "Expected a named scope")
    return value


def day(value):
    require(type(value) is str and date.fromisoformat(value).isoformat() == value,
            "Expected an ISO calendar day")
    return value


def instant(value):
    require(type(value) is str and re.fullmatch(r"[0-9-]{10}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", value),
            "Expected UTC to the second")
    return datetime.fromisoformat(value)


def items(values, limit):
    require(type(values) is list and len(values) <= limit, "Invalid list")
    return values


def distinct(values, limit, check):
    checked = [check(v) for v in items(values, limit)]
    require(len(set(checked)) == len(checked), "Repeated value")
    return checked


def evidence_key(version, source):
    """Bind the review to its exact tenant, edition, definitions, plan and route."""
    frame = {k: version[k] for k in ("kind", "tenant", "edition", "window",
                                      "effective_on", "definitions", "frame")}
    scope = {k: v for k, v in source.items() if k != "audit"}
    audit = {k: v for k, v in source["audit"].items() if k != "scope_sha256"}
    return sha256(encode(dict(frame=frame, source=scope, audit=audit))).hexdigest()


def validate_frame(version):
    fields(version, "kind tenant edition effective_on window definitions frame sources claims")
    require(version["kind"] in ("synthetic", "supplied"), "Unknown edition kind")
    key(version["tenant"])
    key(version["edition"])
    window = version["window"]
    fields(window, "start end")
    start, end = day(window["start"]), day(window["end"])
    require(start <= end < day(version["effective_on"]) and
            (date.fromisoformat(end) - date.fromisoformat(start)).days < 366,
            "Expected a completed audit period")
    fields(version["frame"], "selected_on reference")
    require(day(version["frame"]["selected_on"]) < start, "Select before the audit")
    key(version["frame"]["reference"])
    ids, prior = set(), ""
    for definition in items(version["definitions"], 64):
        fields(definition, "id since unit")
        require(key(definition["id"]) not in ids and prior < day(definition["since"]) <= start
                and definition["unit"] in ("tender", "package"), "Invalid denominator history")
        ids.add(definition["id"])
        prior = definition["since"]
    require(ids, "Missing denominator")
    return version["definitions"][-1]


def validate_source(version, source):
    fields(source, "id family route state district level channel buyers owner events roles "
                   "since until proposed_on selected reference audit", "authorities")
    for field in ("id", "reference"):
        key(source[field])
    for field in ("family", "state"):
        label(source[field])
    if source["district"] is not None:
        label(source["district"])
    if source["owner"] is not None:
        key(source["owner"])
    require(source["level"] in ("state", "district", "municipal", "rural", "central", "department"),
            "Unknown jurisdiction level")
    require(source["level"] != "district" or source["district"], "Missing district")
    channel = source["channel"]
    require(channel in ("direct", "licensed", "offline", "candidate", "excluded"), "Unknown channel")
    if channel == "offline":
        require(source["route"] is None, "Offline board has an online route")
    else:
        canonical_origin(source["route"])
    buyers = distinct(source["buyers"], 64, label)
    linked = set()
    for authority in items(source.get("authorities", []), 64):
        fields(authority, "id buyer state district reference")
        require(key(authority["id"]) and key(authority["reference"])
                and label(authority["buyer"]) in buyers and authority["buyer"] not in linked
                and label(authority["state"]), "Invalid authority binding")
        if authority["district"] is not None:
            label(authority["district"])
        linked.add(authority["buyer"])
    events = distinct(source["events"], len(EVENTS), key)
    require(set(events) <= set(EVENTS), "Unknown event")
    roles = source["roles"]
    require(type(roles) is dict and len(roles) <= 32 and
            all(key(k) and v in ACCESS for k, v in roles.items()), "Invalid file capability")
    selected = distinct(source["selected"], 366, day)
    proposed = day(source["proposed_on"])
    require(proposed <= version["effective_on"], "Future proposal")
    if channel in ("offline", "candidate", "excluded"):
        require(not events and not roles and not selected and source["audit"] is None
                and source["since"] is None and source["until"] is None, "Unverified monitoring")
        return
    audit = source["audit"]
    fields(audit, "kind reference reviewed_on scope_sha256 checks downtime")
    require(audit["kind"] == {"direct": "official", "licensed": "licence"}[channel]
            and key(audit["reference"]) and audit["scope_sha256"] == evidence_key(version, source),
            "Unbound monitoring evidence")
    since = day(source["since"])
    require(proposed <= day(audit["reviewed_on"]) <= since <= version["effective_on"],
            "Invalid review dates")
    until = source["until"]
    require(until is None or day(until) >= since, "Invalid end of scope")
    start, end = version["window"]["start"], version["window"]["end"]
    require(buyers and events and selected == sorted(selected)
            and all(max(start, since) <= d <= min(end, until or end) for d in selected),
            "Day or buyer outside source scope")
    require(not selected or proposed <= version["frame"]["selected_on"],
            "Late discovery cannot enter the preselected sample")
