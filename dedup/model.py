"""Bind caller extracts to source histories before considering cross-source aliases."""
from base64 import b64decode, b64encode
from collections import defaultdict
from datetime import date
from hashlib import sha256
import json
import re

from identity import resolve
from identity.model import ALIAS_FIELDS, MAX_INPUT, comparison, encode
from network.rules import identifier
from policy.model import fields, require, rows
from sources.graph import _host
from validators.metadata import utc


QUALIFIERS = ("financial_year", "round", "extra_package", "extra_lot")
_IDENTIFIERS = (*ALIAS_FIELDS.values(), "bulletin")
_TARGET = ("extra_target_source", "extra_target_tenant", "extra_target_bid")
_UNKNOWN = {"unknown", "n/a", "na", "not available", "nil", "none", "pending", "null", "tbd"}


def canonical_bid(value):
    """Only a complete GeM number can gain spacing equivalence."""
    if value:
        code = comparison(value)
        if re.fullmatch(r"GEM/[0-9]{4}/B/[0-9]+", code):
            return code
    return value


def raw(event, field):
    return event["fields"].get(field, {}).get("raw")


def portal(event):
    profile = event["profile"]
    return profile["source_id"], profile["tenant"]


def target(event):
    if raw(event, "extra_target_bid"):
        return (raw(event, "extra_target_source"), raw(event, "extra_target_tenant"),
                canonical_bid(raw(event, "extra_target_bid")))


def scope(event):
    return (event["profile"]["buyer"], *(raw(event, k) for k in QUALIFIERS))


def _check(event, body):
    facts = event["fields"]
    for field in (*QUALIFIERS, *_TARGET, "extra_city", "extra_category"):
        if field in facts:
            value = raw(event, field)
            require(0 < len(value) <= 256 and (field == "extra_target_bid" or value.strip() == value)
                    and comparison(value).casefold() not in _UNKNOWN
                    and any(c.isalnum() for c in value), "Invalid scope or comparison field")
    require(sum(k in facts for k in _TARGET) in (0, 3), "Incomplete target namespace")
    if target(event):
        for k in _TARGET[:2]:
            identifier(raw(event, k))
    if "extra_official_url" in facts:
        _host(raw(event, "extra_official_url"))
    # Avoid turning a substring of a longer reference into a strong identifier.
    # Decoded table and page coordinates must be verified by the provider.
    for k in (*_IDENTIFIERS, *_TARGET, "extra_official_url", *QUALIFIERS):
        if k in facts and not {"cell", "page"}.intersection(facts[k]["evidence"]):
            literal = raw(event, k).encode()
            require(b"\n" not in literal and b"\r" not in literal and
                    any(line in (literal, k.encode() + b" = " + literal)
                        for line in body.splitlines()), "Incomplete identifier line")
    if "extra_issued" in facts:
        issued = raw(event, "extra_issued")
        require(date.fromisoformat(issued).isoformat() == issued, "Invalid source issue date")
    if "extra_amount" in facts:
        require(re.fullmatch(r"[0-9]{1,15}(?:\.[0-9]{1,2})?", raw(event, "extra_amount")),
                "Invalid amount")
    if "extra_currency" in facts:
        require(re.fullmatch("[A-Z]{3}", raw(event, "extra_currency"))
                and raw(event, "extra_currency") not in ("XXX", "UNK"), "Invalid currency")
    if "extra_file_sha256" in facts:
        require(re.fullmatch("[0-9a-f]{64}", raw(event, "extra_file_sha256")), "Invalid digest")


def _notice(deliveries):
    # A shared C031 buyer alias can cover many lots. Resolve source records
    # independently so that binding does not decide a lot-level comparison.
    report = resolve(dict(deliveries=deliveries))
    require(len(report["records"]) == 1, "One source record per notice")
    events = report["observations"]
    by_id = {e["observation_id"]: e for e in events}
    previous = {}
    for receipt, delivery in zip(report["receipts"], deliveries):
        if receipt["result"] == "retry":
            continue
        event = by_id[receipt["observation_id"]]
        _check(event, b64decode(delivery["observation"]["body_b64"], validate=True))
        for field in ("extra_package", "extra_lot"):
            value = raw(event, field)
            if value:
                require(previous.setdefault(field, value) == value, "Scope changed within record")
    latest = events[-1]
    if latest["kind"] != "removed":
        for field in (*_IDENTIFIERS, *_TARGET, "extra_official_url"):
            if any(raw(e, field) for e in events[:-1]) and not raw(latest, field):
                report["warnings"].append(dict(observation_id=latest["observation_id"],
                                               code="missing_prior_identifier", field=field))
        if None in scope(latest):
            report["warnings"].append(dict(observation_id=latest["observation_id"],
                                           code="incomplete_match_scope"))
    return report


def review(item, clock):
    identifier(item["operator"])
    require(utc(item["at"]) >= utc(clock), "Review before evidence")


def _support(panel, active):
    files = panel.get("files", {})
    require(isinstance(files, dict) and files.keys() <= active.keys(), "Unbound attachment")
    for name, event in active.items():
        require(("extra_file_sha256" in event["fields"]) == (name in files),
                "Missing document or fingerprint")
        if name in files:
            data = files[name]
            require(isinstance(data, str) and data, "Missing file")
            body = b64decode(data, validate=True)
            require(b64encode(body).decode() == data
                    and sha256(body).hexdigest() == raw(event, "extra_file_sha256"),
                    "Attachment digest mismatch")
    signatures = panel.get("attestations", {})
    require(isinstance(signatures, dict) and signatures.keys() <= active.keys(),
            "Unbound signature review")
    for name, entry in signatures.items():
        fields(entry, "operator at signed_sha256")
        event = active[name]
        review(entry, event["metadata"]["processed_at"])
        require(target(event) and entry["signed_sha256"] == event["metadata"]["sha256"],
                "Signature review does not bind named bid")


def pair(value, active):
    require(isinstance(value, list) and len(value) == 2
            and all(isinstance(name, str) and name in active for name in value)
            and value[0] != value[1], "Unknown or repeated notice")
    return tuple(sorted(value))


def prepare(value):
    fields(value, "notices", "pairs tolerance_days watches actions sample files attestations")
    serialized = encode(value)
    require(len(serialized.encode()) <= MAX_INPUT, "Panel too large")
    panel = json.loads(serialized)
    notices = panel["notices"]
    require(isinstance(notices, dict) and 1 <= len(notices) <= 256, "Invalid notice count")
    count = sum(len(rows(batch, "deliveries")) for batch in notices.values())
    require(count <= 512, "Too many deliveries")
    tolerance = panel.setdefault("tolerance_days", 3)
    require(type(tolerance) is int and 0 <= tolerance <= 365, "Invalid issue tolerance")
    reports, active, records, events = {}, {}, set(), set()
    for name, batch in notices.items():
        identifier(name)
        report = reports[name] = _notice(batch)
        current = report["observations"][-1]
        rid = current["record_id"]
        require(rid not in records, "Repeated source record")
        records.add(rid)
        for event in report["observations"]:
            require(event["observation_id"] not in events, "Repeated observation")
            events.add(event["observation_id"])
        if current["kind"] != "removed":
            active[name] = current
    _support(panel, active)
    for name, maximum in (("pairs", 1024), ("actions", 128), ("sample", 1024)):
        require(len(rows(panel.get(name, []), name)) <= maximum, "Excessive " + name)
    watches = panel.get("watches", {})
    require(isinstance(watches, dict) and len(watches) <= 256, "Invalid watches")
    for watch, anchor in watches.items():
        identifier(watch)
        require(isinstance(anchor, str) and anchor in reports, "Unknown watch anchor")
    return panel, reports, active


class Candidates:
    """Index issuer references separately from portal numbers and exact URLs."""

    def __init__(self, active):
        self.by_bid, self.by_url, references = defaultdict(set), defaultdict(set), defaultdict(set)
        for name, event in active.items():
            if code := raw(event, "portal_id"):
                self.by_bid[(*portal(event), canonical_bid(code))].add(name)
            self.by_url[event["metadata"]["url"]].add(name)
            if ref := raw(event, "reference"):
                references[(*scope(event), comparison(ref))].add(name)

        self.peers = {name: set() for name in active}
        for name, event in active.items():
            base = scope(event)
            if None in base:
                continue
            hits = set()
            if ref := raw(event, "reference"):
                hits.update(references[(*base, comparison(ref))])
            if code := raw(event, "portal_id"):
                hits.update(self.by_bid[(*portal(event), canonical_bid(code))])
            if bid := target(event):
                hits.update(self.by_bid.get(bid, ()))
            if url := raw(event, "extra_official_url"):
                hits.update(self.by_url.get(url, ()))
            for other in hits - {name}:
                if scope(active[other]) == base:
                    self.peers[name].add(other)
                    self.peers[other].add(name)
        self.pairs = {(a, b) for a in active for b in self.peers[a] if a < b}
