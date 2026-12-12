"""A bounded-lifetime offline validator session. No transport or implicit clock."""
from copy import deepcopy
from dataclasses import dataclass, field
from hashlib import sha256
import json

from network.rules import identifier
from policy.model import fields, require, rows
from rights.schema import canonical_origin
from . import metadata as http
from .diagnostics import annotate


@dataclass
class Representation:
    source_key: str
    url: str
    request: dict
    key: str
    current: dict | None = None
    versions: list = field(default_factory=list)
    bodies: dict = field(default_factory=dict, repr=False)
    recovery: bool = False

    def plan(self, at, permitted):
        current = self.current
        condition = {}
        mode = "full"
        due = True
        if not permitted:
            mode, reason = "blocked", "not_permitted"
        elif self.recovery:
            reason = "recovery"
        elif not current:
            reason = "missing_body"
        elif at >= current["full_due"]:
            reason = "periodic"
        else:
            due = at >= current["fresh_until"]
            if current["etag"]:
                condition["If-None-Match"] = current["etag"]
            if current["last_modified"]:
                condition["If-Modified-Since"] = current["last_modified"]
            reason = "missing_validator"
            if condition:
                mode, reason = "conditional", "validated_body"
        return dict(key=self.key, mode=mode, reason=reason, conditional=condition, due=due)

    def read(self, digest):
        body = self.bodies.get(digest)
        require(body is not None and sha256(body).hexdigest() == digest,
                "Missing or corrupt representation")
        return body

    def accept(self, event, meta, now, limits, body=None, published=None):
        prior = self.current or {}
        digest = event["previous_sha256"] if body is None else sha256(body).hexdigest()
        same = digest == event["previous_sha256"]
        if body is None:
            # Only a verified full response can restart the periodic full-check timer.
            full_at = http.utc(prior["full_at"])
            event["result"] = "reused"
        else:
            full_at = now
            event["result"] = "unchanged" if same else ("changed" if prior else "stored")
        if published is None and same:
            published = prior["published_at"]
        times = http.deadlines(meta, now, full_at, *limits)
        current = dict(meta, sha256=digest, checked_at=event["checked_at"],
                       full_at=http.stamp(full_at), published_at=published, **times)
        if body is not None:
            if digest not in self.bodies:
                self.versions.append(dict(sha256=digest, first_seen=event["checked_at"],
                                          mime=meta["mime"], size=len(body)))
            self.bodies[digest] = body
        self.current = current
        event.update(current_sha256=digest, accepted=current)


class ValidatorStore:
    """Keep approved bytes in memory for one serial sequence of supplied exchanges."""

    def __init__(self, resources, *, freshness_seconds=3600, full_seconds=86400):
        self._limits = freshness_seconds, full_seconds
        require(all(type(n) is int and 0 < n <= 30 * 86400 for n in self._limits),
                "Expected positive whole seconds up to 30 days")
        self._resources = {}
        for item in rows(resources, "resources"):
            fields(item, "source_key url mime recheck retain")
            identifier(item["source_key"])
            canonical_origin(item["url"])
            identity = item["source_key"], item["url"]
            require(identity not in self._resources and isinstance(item["mime"], str)
                    and item["mime"] in http.MIMES and type(item["recheck"]) is bool
                    and type(item["retain"]) is bool, "Invalid or duplicate review")
            self._resources[identity] = item.copy()
        require(self._resources, "No reviewed resources")
        self._variants = {}
        self._checks = []

    def _time(self, at):
        now = http.utc(at)
        require(not self._checks or at >= self._checks[-1]["checked_at"], "Clock regressed")
        return now

    def _select(self, source_key, url, request):
        require(isinstance(source_key, str) and isinstance(url, str)
                and (source_key, url) in self._resources, "Unreviewed resource")
        resource = self._resources[source_key, url]
        # Include all supplied dimensions even if Vary is missing or later changes.
        selection = http.headers(request if request is not None else {}, http.NEGOTIATION)
        scope = json.dumps([source_key, url, selection], sort_keys=True).encode()
        key = sha256(scope).hexdigest()
        return resource, self._variants.get(key) or Representation(source_key, url, selection, key)

    def plan(self, source_key, url, at, request=None):
        self._time(at)
        resource, variant = self._select(source_key, url, request)
        return variant.plan(at, resource["recheck"])

    def read(self, key, digest=None):
        variant = self._variants.get(key)
        require(variant and variant.current, "Unknown representation")
        return variant.read(variant.current["sha256"] if digest is None else digest)

    def observe(self, *, source_key, url, checked_at, status, headers, body=b"",
                request=None, conditional=None, published_at=None):
        now = self._time(checked_at)
        resource, variant = self._select(source_key, url, request)
        require(type(status) is int and 100 <= status <= 599 and type(body) is bytes
                and len(body) <= http.MAX_BODY, "Invalid status or body")
        response = http.headers(headers)
        sent = http.headers(conditional if conditional is not None else {}, http.CONDITIONS)
        if published_at is not None:
            require(status == 200 and http.utc(published_at) <= now, "Invalid publication time")
        planned = variant.plan(checked_at, resource["recheck"])
        digest = variant.current["sha256"] if variant.current else None
        event = dict(key=variant.key, checked_at=checked_at, status=status,
                     previous_sha256=digest, current_sha256=digest)
        try:
            self._apply(variant, resource, event, planned, sent, response, now, body, published_at)
        except ValueError:
            # Ambiguous metadata never advances the current observation or its clocks.
            event["result"] = "invalid_metadata"
        variant.recovery = "accepted" not in event
        if status == 304 and variant.recovery:
            event["recheck"] = variant.plan(checked_at, resource["recheck"])["mode"]
        # A change to the selection contract invalidates siblings as well. Do
        # not carry a shared entry through a restriction or ambiguous metadata.
        if event["result"] in ("stored", "changed", "unchanged", "excluded", "invalid_metadata"):
            for sibling in self._variants.values():
                if ((sibling.source_key, sibling.url) == (source_key, url)
                        and sibling is not variant and sibling.current
                        and (variant.recovery or sibling.current["vary"] != variant.current["vary"])):
                    sibling.recovery = True
        if event["result"] == "excluded":
            # Retain no selector, content fingerprint, or request / response
            # metadata from the excluded exchange. Existing history stays stale.
            event = dict(status=status, checked_at=checked_at, result="excluded")
        elif event["result"] != "invalid_metadata" or variant.current:
            self._variants[variant.key] = variant
        self._checks.append(event)
        return deepcopy(event)

    def _apply(self, variant, resource, event, planned, sent, response, now, body, published):
        status = event["status"]
        if not resource["retain"]:
            event["result"] = "excluded"
            return
        try:
            rules = http.directives(response)
        except ValueError:
            # An ambiguous storage policy cannot authorize retaining even a selector.
            event["result"] = "excluded"
            return
        if not http.storable(response, rules):
            event["result"] = "excluded"
            return
        event["plan_reason"] = planned["reason"]
        if status not in (200, 304):
            event["result"] = "http_error"
            return
        if status == 304 and not variant.current:
            event["result"] = "orphan"
            return
        if planned["mode"] == "blocked":
            event["result"] = "blocked"
            return
        # An unconditional 200 is safe. Never trust a 304 for a different request.
        if (sent or status == 304) and (not sent or sent != http.headers(planned["conditional"])):
            event["result"] = "invalid_conditional"
            return
        if status == 304:
            require(not body, "Unexpected 304 body")
            variant.read(event["previous_sha256"])
            meta = http.metadata(response, rules, now, variant.current)
            meta["size"] = variant.current["size"]
            event["conditional"] = planned["conditional"]
            variant.accept(event, meta, now, self._limits)
            return

        meta = http.metadata(response, rules, now)
        event.update(conditional=planned["conditional"] if sent else {},
                     expected_size=meta["size"], received_size=len(body))
        if not body:
            event["result"] = "empty"
        elif len(body) != meta["size"]:
            event["result"] = "incomplete"
        else:
            observed = http.content_class(body)
            if observed != resource["mime"] or meta["mime"] != resource["mime"]:
                event["result"] = "content_class_mismatch"
                event.update(expected_mime=resource["mime"], inspected_mime=observed)
                return
            variant.accept(event, meta, now, self._limits, body, published)

    def report(self, as_of, *, diagnostics=False):
        require(type(diagnostics) is bool, "Expected a diagnostics flag")
        now = self._time(as_of)
        summaries = []
        for item in self._variants.values():
            current = item.current
            record = dict(key=item.key, source_key=item.source_key, url=item.url,
                          request=item.request, current=current, versions=item.versions,
                          next=self.plan(item.source_key, item.url, as_of, item.request))
            if current:
                record["check_age_seconds"] = int((now - http.utc(current["checked_at"])).total_seconds())
                if current["published_at"]:
                    record["publication_age_seconds"] = int(
                        (now - http.utc(current["published_at"])).total_seconds())
            summaries.append(record)
        report = deepcopy(dict(as_of=as_of, checks=self._checks, representations=summaries))
        if diagnostics:
            annotate(report, now)
        return report
