"""Validate a trusted, reviewed route manifest separately from the delivery log."""
import re

from policy.model import fields, rows, require
from rights.schema import canonical_origin


def key(value):
    require(isinstance(value, str) and re.fullmatch(r"[a-zA-Z0-9_-]{1,128}", value), "Bad ID")
    return value


def number(value, low, high):
    require(type(value) is int and low <= value <= high, "Invalid limit")
    return value


def url(value):
    require(isinstance(value, str) and len(value) <= 2048, "Invalid address")
    return canonical_origin(value)


def review(rule):
    fields(rule, "source_key revision url listing extract retain",
           "assets links consent dismiss_notice limits")
    key(rule["source_key"])
    key(rule["revision"])
    origin = url(rule["url"])
    for flag in ("listing", "extract", "retain", "dismiss_notice"):
        require(type(rule.get(flag, False)) is bool, "Expected a permission flag")
    require(rule.get("consent", "none") in ("none", "essential"), "Unsupported consent")
    seen = {rule["url"]}
    for field in ("assets", "links"):
        for entry in rows(rule.get(field, []), field):
            require(url(entry) == origin and entry not in seen, "Overlapping or cross-origin grant")
            seen.add(entry)
    limits = rule.get("limits", {})
    fields(limits, "", "requests timeout_ms memory_bytes")
    number(limits.get("requests", 16), 1, 64)
    number(limits.get("timeout_ms", 3000), 1, 10_000)
    number(limits.get("memory_bytes", 8 * 1024**2), 1, 64 * 1024**2)


_EVENTS = {
    "document": "html", "permission": "name", "request": "url method",
    "click": "name", "focus": "name", "memory": "bytes",
    "trace": "headers", "download": "url",
}


def validate_job(job):
    fields(job, "id source_key url events", "controls")
    key(job["id"])
    key(job["source_key"])
    url(job["url"])
    controls = rows(job.get("controls", []), "controls")
    require(all(name in ("year", "locale", "date") for name in controls)
            and len(controls) == len(set(controls)), "Invalid required control")
    require(len(rows(job["events"], "events")) <= 128, "Too many events")
    at = 0
    for event in job["events"]:
        require(isinstance(event, dict), "Invalid event")
        kind = key(event.get("kind"))
        require(kind in _EVENTS, "Unknown event")
        fields(event, "kind at_ms " + _EVENTS[kind])
        at = number(event["at_ms"], at, 86_400_000)
        for name in ("html", "url", "name", "method"):
            if name in event:
                require(isinstance(event[name], str), "Expected string")
        if kind == "memory":
            number(event["bytes"], 0, 2**63 - 1)
        if kind == "trace":
            require(isinstance(event["headers"], dict)
                    and all(isinstance(v, str) for v in event["headers"].values()), "Invalid trace")


def validate(panel):
    fields(panel, "reviews jobs", "release")
    rules = {}
    for rule in rows(panel["reviews"], "reviews"):
        review(rule)
        source = rule["source_key"]
        require(source not in rules, "Duplicate source")
        rules[source] = rule
    ids = set()
    require(0 < len(rows(panel["jobs"], "jobs")) <= 64, "Invalid job count")
    for job in panel["jobs"]:
        validate_job(job)
        require(job["id"] not in ids, "Duplicate job ID")
        ids.add(job["id"])
    if "release" in panel:
        release = panel["release"]
        fields(release, "source_key revision url feed approved samples")
        key(release["source_key"])
        key(release["revision"])
        url(release["url"])
        url(release["feed"])
        require(release["url"] != release["feed"] and type(release["approved"]) is bool
                and isinstance(release["samples"], dict), "Invalid feed review")
    return rules
