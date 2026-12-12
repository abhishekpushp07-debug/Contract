"""Validation for cited, dated terms. Reject ambiguous names before matching paths."""

from datetime import datetime
import re
from urllib.parse import urlsplit

from policy.model import fields, require, rows, text


AUTOMATED = {"listing", "detail", "retrieve"}
ACTIONS = AUTOMATED | {
    "metadata", "link", "retain", "extract", "quote", "display_title", "display_text",
    "mirror", "derivative",
}
_LIMIT = {"listing": "min_minutes", "retain": "days", "quote": "max_chars"}


def _key(value):
    require(re.fullmatch(r"[A-Za-z0-9_-]+", text(value, "identifier")), "Invalid identifier")
    return value


def _label(value):
    require(text(value, "label").isprintable() and "://" not in value, "Expected a plain label")


def _timestamp(value):
    require(re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z",
                         text(value, "timestamp")), "Expected UTC with seconds")
    datetime.fromisoformat(value)
    return value


def _number(value):
    require(type(value) is int and value > 0, "Expected a positive integer limit")


def _path(value):
    # A deliberately small canonical subset. No second decode, folding or redirects.
    require(re.fullmatch(r"/[A-Za-z0-9._~/-]*", text(value, "path"))
            and "//" not in value and not {".", ".."}.intersection(value.split("/")),
            "Expected a canonical absolute path")


def canonical_origin(url):
    """Validate a static source URL and return its exact HTTPS origin."""
    require(re.fullmatch(r"https://[a-z0-9.-]+(?:/.*)?", text(url, "URL"))
            and url.isprintable() and "?" not in url and "#" not in url, "Invalid HTTPS URL")
    parts = urlsplit(url)
    host = parts.hostname
    labels = host.split(".")
    require(len(host) <= 253 and len(labels) >= 2 and labels[-1].isalpha()
            and labels[-1] not in {"localhost", "local"}
            and all(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", part)
                    for part in labels), "Expected a canonical HTTPS hostname")
    _path(parts.path or "/")
    return "https://" + host


def _indexed(records, name):
    seen = set()
    for item in rows(records, name):
        require(isinstance(item, dict), "Expected an object")
        key = _key(item.get("id"))
        require(key not in seen, f"Duplicate ID in {name}")
        seen.add(key)
        yield item


def _rule(rule):
    action = _key(rule.get("action"))
    require(action in ACTIONS, "Unknown rule action")
    effect = rule.get("effect")
    require(effect in ("allow", "deny") or (effect == "bidder_only" and action == "retrieve"),
            "Invalid effect for action")
    limit = _LIMIT.get(action) if effect == "allow" else None
    fields(rule, "id action path owner class effect start end " + (limit or ""),
           "contract withdrawn_at")
    if limit:
        _number(rule[limit])
    _path(rule["path"])
    _label(rule["owner"])
    _key(rule["class"])
    require(_timestamp(rule["start"]) < _timestamp(rule["end"]), "Empty rule interval")
    if "withdrawn_at" in rule:
        require(effect == "allow" and rule["start"] <= _timestamp(rule["withdrawn_at"])
                < rule["end"], "Withdrawal must fall within the grant")
    if "contract" in rule:
        _label(rule["contract"])


def _histories(snapshots):
    histories = {}
    for snapshot in _indexed(snapshots, "snapshots"):
        fields(snapshot, "id origin url observed_at evidence rules", "previous robots")
        origin = canonical_origin(snapshot["url"])
        require(origin == snapshot["origin"], "Policy must cite its own origin")
        _label(snapshot["evidence"])
        observed = _timestamp(snapshot["observed_at"])
        history = histories.setdefault(origin, [])
        if history:
            require(history[-1]["id"] == snapshot.get("previous")
                    and history[-1]["observed_at"] < observed, "Broken policy history")
        else:
            require("previous" not in snapshot, "Unexpected predecessor")
        if "robots" in snapshot:
            robots = snapshot["robots"]
            fields(robots, "url disallow")
            require(robots["url"] == origin + "/robots.txt", "Expected robots for this origin")
            for prefix in rows(robots["disallow"], "disallow"):
                _path(prefix)
        for rule in _indexed(snapshot["rules"], "rules"):
            _rule(rule)
        history.append(snapshot)
    return histories


def validate(panel):
    fields(panel, "snapshots resources requests")
    histories = _histories(panel["snapshots"])
    resources, copies, urls = {}, set(), set()
    for item in _indexed(panel["resources"], "resources"):
        fields(item, "id url owner class", "title text captured_at copy public")
        origin = canonical_origin(item["url"])
        url = origin + (urlsplit(item["url"]).path or "/")
        require(url not in urls, "Ambiguous resource URL")
        urls.add(url)
        _key(item["class"])
        _label(item["owner"])
        if "public" in item:
            require(type(item["public"]) is bool, "Expected boolean visibility")
        for field in ("title", "text"):
            if field in item:
                value = item[field]
                require(isinstance(value, str) and value.strip(), "Missing display material")
                value.encode("utf-8")
        if "captured_at" in item:
            _timestamp(item["captured_at"])
        if "copy" in item:
            copy = item["copy"]
            fields(copy, "id snapshot rule captured_at")
            for field in ("id", "snapshot", "rule"):
                _key(copy[field])
            require(copy["id"] not in copies, "Ambiguous copy ID")
            copies.add(copy["id"])
            require(item.get("captured_at", copy["captured_at"]) == _timestamp(copy["captured_at"]),
                    "Conflicting capture times")
        resources[item["id"]] = (item, histories.get(origin, []))
    for request in _indexed(panel["requests"], "requests"):
        action = _key(request.get("action"))
        fields(request, "id resource action at" + (" interval_minutes" if action == "listing" else ""))
        if action == "listing":
            _number(request["interval_minutes"])
        at = _timestamp(request["at"])
        require(_key(request["resource"]) in resources, "Unknown resource")
        item, _ = resources[request["resource"]]
        if action == "retain":
            require("captured_at" in item and item["captured_at"] <= at, "Expected prior capture")
        if action == "mirror" and "copy" in item:
            require(item["copy"]["captured_at"] <= at, "Copy does not yet exist")
    return resources
