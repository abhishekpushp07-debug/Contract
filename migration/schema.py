"""Check a pair of independently cited, tenant-scoped snapshots."""
from datetime import date

from network.rules import identifier
from policy.model import fields, require, rows, text
from rights.schema import canonical_origin
from validators.metadata import utc


def _label(value, name):
    require(text(value, name).isprintable() and len(value) <= 256, "Invalid label")


def _url(value):
    canonical_origin(value)
    require(len(value) <= 2048, "URL too long")


def _boolean(value):
    require(type(value) is bool, "Expected boolean")


def _limit(value, name, maximum):
    require(len(rows(value, name)) <= maximum, "Too many entries")
    return value


def _interval(item):
    fields(item, "start end evidence")
    identifier(item["evidence"])
    require(utc(item["start"]) < utc(item["end"]), "Empty interval")


def _review(portal):
    review = portal.get("review")
    if "review" not in portal:
        return
    fields(review, "source base ownership evidence terms start end collect metadata link mirror")
    require(review["source"] == portal["source"] and review["base"] == portal["base"],
            "Review belongs to a different route")
    require(review["ownership"] in ("publisher", "claim"), "Unknown basis of ownership")
    identifier(review["evidence"])
    identifier(review["terms"])
    require(utc(review["start"]) < utc(review["end"]), "Empty review")
    for key in ("collect", "metadata", "link", "mirror"):
        _boolean(review[key])


def _portal(portal, cutover):
    fields(portal, "source base mapping status snapshot notices", "review retired_on")
    source = portal["source"]
    fields(source, "buyer source_id tenant")
    for value in source.values():
        identifier(value)
    identifier(portal["mapping"])
    _url(portal["base"])
    require(portal["base"].endswith("/"), "The route must end with a slash")
    require(portal["status"] in ("up", "down", "unknown"), "Unknown route status")
    _review(portal)
    snapshot = portal["snapshot"]
    fields(snapshot, "at cursor evidence")
    identifier(snapshot["cursor"])
    identifier(snapshot["evidence"])
    require(utc(snapshot["at"]) <= cutover, "Snapshot after cutover")
    if "retired_on" in portal:
        day = text(portal["retired_on"], "retired_on")
        require(date.fromisoformat(day).isoformat() == day and snapshot["at"][:10] < day,
                "Expected a historical snapshot before retirement")

    references, urls, evidence = set(), set(), set()
    for notice in _limit(portal["notices"], "notices", 1000):
        fields(notice, "reference title url evidence issued_at seen_at amendments")
        _label(notice["reference"], "reference")
        _label(notice["title"], "title")
        _url(notice["url"])
        require(notice["url"].startswith(portal["base"]), "Notice outside tenant route")
        identifier(notice["evidence"])
        for key, used in (("reference", references), ("url", urls), ("evidence", evidence)):
            require(notice[key] not in used, "Repeated observation")
            used.add(notice[key])
        require(utc(notice["issued_at"]) <= utc(notice["seen_at"]) <= utc(snapshot["at"]),
                "Observation outside snapshot")
        events = _limit(notice["amendments"], "amendments", 64)
        for event in events:
            identifier(event)
        require(len(events) == len(set(events)), "Repeated amendment")
    return references


def _archives(files, old, references, now):
    urls = set()
    for item in _limit(files, "archives", 1000):
        fields(item, "reference url evidence checked_at reachable", "review")
        _label(item["reference"], "reference")
        require(item["reference"] in references, "Unknown old notice")
        _url(item["url"])
        require(item["url"] not in urls, "Repeated archive file")
        urls.add(item["url"])
        identifier(item["evidence"])
        _boolean(item["reachable"])
        require(utc(item["checked_at"]) <= now, "Future link check")
        if "review" in item:
            grant = item["review"]
            fields(grant, "source url evidence start end link")
            require(grant["source"] == old["source"] and grant["url"] == item["url"],
                    "Archive review belongs to another file")
            identifier(grant["evidence"])
            _boolean(grant["link"])
            require(utc(grant["start"]) < utc(grant["end"]), "Empty file review")


def validate(panel):
    fields(panel, "as_of cutover_at old new mode new_percent legacy_slots",
           "release maintenance gap archives")
    now = utc(panel["as_of"])
    cutover = utc(panel["cutover_at"])
    require(cutover <= now, "Future cutover snapshot")
    require(panel["mode"] in ("candidate", "shadow", "switch", "rollback"), "Unknown mode")
    for name, maximum in (("new_percent", 100), ("legacy_slots", 1000000)):
        value = panel[name]
        require(type(value) is int and 0 <= value <= maximum, "Invalid allocation")
    old, new = panel["old"], panel["new"]
    references = _portal(old, cutover)
    _portal(new, cutover)
    require(old["source"]["buyer"] == new["source"]["buyer"], "Different authorities")
    require(old["source"]["source_id"] != new["source"]["source_id"]
            and old["mapping"] != new["mapping"] and old["snapshot"]["evidence"] != new["snapshot"]["evidence"],
            "Expected two distinct source bindings")
    require(not old["base"].startswith(new["base"]) and not new["base"].startswith(old["base"]),
            "Overlapping route scopes")
    if "review" in old and "review" in new:
        require(old["review"]["evidence"] != new["review"]["evidence"], "Reused source review")
    _archives(panel.get("archives", []), old, references, now)
    if "release" in panel:
        note = panel["release"]
        fields(note, "at notice evidence")
        require(utc(note["at"]) <= now, "Future announcement")
        _label(note["notice"], "notice")
        identifier(note["evidence"])
    if "maintenance" in panel:
        _interval(panel["maintenance"])
    if "gap" in panel:
        gap = panel["gap"]
        _interval(gap)
        require(utc(gap["end"]) <= now, "Future backfill")
        require(not any(gap["start"] <= item["seen_at"] < gap["end"]
                        for portal in (old, new) for item in portal["notices"]),
                "Observation inside blind window")
