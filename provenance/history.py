"""Build field histories from extracts and their independently timed responses."""
from base64 import b64decode, b64encode
from collections import defaultdict
from hashlib import sha256
import re

from network.rules import identifier
from policy.model import fields, require, rows, text
from rights.schema import canonical_origin
from validators.metadata import MAX_BODY, utc
from .clocks import parse_time, reviewed_timezone


def _positive(value):
    require(type(value) is int and value > 0, "Expected a one-based index")
    return value


def _coordinate(item):
    locator = {}
    if "page" in item:
        locator["page"] = _positive(item["page"])
    if "cell" in item:
        cell = item["cell"]
        fields(cell, "table row column")
        identifier(cell["table"])
        _positive(cell["row"])
        _positive(cell["column"])
        locator["cell"] = cell.copy()
    return locator


def _body(observation):
    encoded = observation["body_b64"]
    require(isinstance(encoded, str) and encoded, "Expected response bytes")
    body = b64decode(encoded, validate=True)
    require(len(body) <= MAX_BODY and b64encode(body).decode("ascii") == encoded,
            "Oversized or noncanonical base64")
    digest = sha256(body).hexdigest()
    require(observation.get("sha256", digest) == digest, "Response digest mismatch")
    return body, digest


def _clocks(observation):
    clocks = {k: observation[k] for k in ("observed_at", "fetched_at", "processed_at")}
    observed, fetched, processed = (utc(clocks[k]) for k in ("observed_at", "fetched_at", "processed_at"))
    require(processed >= max(fetched, observed), "Processing precedes observation or fetch")
    if "server_at" in observation:
        delta = utc(observation["server_at"]) - fetched
        clocks.update(server_at=observation["server_at"], skew_seconds=int(delta.total_seconds()))
    return clocks


def _event(events, observation, sequence):
    if "event" not in observation:
        return {}
    item = observation["event"]
    fields(item, "id valid_from")
    key = item["id"]
    identifier(key)
    utc(item["valid_from"])
    entry = events.setdefault(key, dict(item, sequences=[]))
    require(entry["valid_from"] == item["valid_from"], "Conflicting effective times for event")
    entry["sequences"].append(sequence)
    return dict(event_id=key, valid_from=item["valid_from"])


def _append(observation, defaults, histories, events, seen):
    fields(observation, "sequence source_key url body_b64 observed_at fetched_at processed_at "
           "parser_version normalization_version fields", "server_at event sha256")
    seq = _positive(observation["sequence"])
    require(seq not in seen, "Reused observation sequence")
    seen.add(seq)
    source = observation["source_key"]
    identifier(source)
    canonical_origin(observation["url"])
    body, digest = _body(observation)
    versions = {}
    for key in ("parser_version", "normalization_version"):
        version = text(observation[key], key)
        require(re.fullmatch(r"[a-zA-Z0-9_.+-]{1,128}", version), "Invalid release ID")
        versions[key] = version
    common = dict(sequence=seq, **_clocks(observation), **versions, **_event(events, observation, seq))
    names = set()
    for item in rows(observation["fields"], "fields"):
        fields(item, "name raw kind", "page cell")
        name, raw, kind = item["name"], item["raw"], item["kind"]
        identifier(name)
        require(name not in names and kind in ("text", "time") and isinstance(raw, str),
                "Malformed or repeated assertion")
        names.add(name)
        locator = _coordinate(item)
        literal = raw.encode("utf-8")
        # For formatted documents the caller supplies the decoded page or cell citation.
        require(locator or literal in body, "Missing literal in response")
        evidence = dict(source_key=source, url=observation["url"], sha256=digest, **locator)
        history = histories.setdefault(name, dict(kind=kind, observations=[]))
        require(history["kind"] == kind, "Field kind changed")
        fact = dict(common, raw=raw, evidence=evidence)
        if kind == "time":
            fact["source_time"] = parse_time(raw, default_zone=defaults.get(source))
        history["observations"].append(fact)
    require(names, "No fields in observation")


def _disagree(kind, group):
    if kind == "text":
        return len({f["raw"] for f in group}) > 1
    readings = [f["source_time"] for f in group]
    instants = {r["utc"] for r in readings if r["utc"]}
    if len(instants) > 1:
        return True
    # The same instant may fall on different printed dates in different zones.
    # Compare partial readings at their shared precision, never at midnight.
    dated = {r["date"] for r in readings if r["utc"]}
    partial = {r["date"] for r in readings if r["date"] and not r["utc"]}
    if len(partial) > 1 or (dated and partial and not partial.issubset(dated)):
        return True
    local = {r["time"] for r in readings if r["date"] and r["reason"] == "missing_timezone"}
    return len({t if len(t) == 8 else t + ":00" for t in local}) > 1


def _summarize(history):
    facts = history["observations"]
    facts.sort(key=lambda f: (f["observed_at"], f["sequence"]))
    history.update(first_seen=facts[0]["observed_at"], last_seen=facts[-1]["observed_at"])
    # Signal disagreements within the same amendment only. Keep both readings.
    groups = defaultdict(list)
    for fact in facts:
        groups[fact.get("event_id")].append(fact)
    history["conflicts"] = []
    for key, group in groups.items():
        readings = [f for f in group if f["raw"].strip()]
        if _disagree(history["kind"], readings):
            history["conflicts"].append(dict(event_id=key, sequences=[f["sequence"] for f in readings]))


def _inferences(rule, histories):
    fields(rule, "deadline status as_of")
    for name in ("deadline", "status"):
        identifier(rule[name])
    deadline, status = rule["deadline"], rule["status"]
    require(deadline in histories and histories[deadline]["kind"] == "time"
            and histories.get(status, {}).get("kind", "text") == "text", "Expected deadline and status")
    as_of = rule["as_of"]
    utc(as_of)
    # These are conclusions about specific citations, never a resolved record status.
    for fact in histories[deadline]["observations"]:
        end = fact["source_time"]["utc"]
        if (end and end <= as_of and fact["processed_at"] <= as_of
                and fact.get("valid_from", as_of) <= as_of):
            yield dict(name=status, value="closed", origin="inferred", rule="elapsed_deadline",
                       as_of=as_of, deadline_field=deadline, sequence=fact["sequence"])


def explain(panel):
    """Return one record's declared fields, inferred values and dated event order."""
    fields(panel, "record_id observations", "defaults elapsed_status")
    identifier(panel["record_id"])
    defaults = panel.get("defaults", {})
    require(isinstance(defaults, dict), "Expected source-specific zone defaults")
    for key, zone in defaults.items():
        identifier(key)
        require(reviewed_timezone(zone), "Missing zone review")
    histories, events, seen = {}, {}, set()
    for observation in rows(panel["observations"], "observations"):
        _append(observation, defaults, histories, events, seen)
    require(histories, "No observations")
    for history in histories.values():
        _summarize(history)
    for event in events.values():
        event["sequences"].sort()
    ordered = sorted(events.values(), key=lambda event: (event["valid_from"], event["sequences"][0]))
    inferred = list(_inferences(panel["elapsed_status"], histories)) if "elapsed_status" in panel else []
    return dict(record_id=panel["record_id"], fields=histories, effective_order=ordered,
                inferences=inferred)
