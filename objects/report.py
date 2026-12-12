"""Replay a bounded, ordered private object lifecycle with no external I/O."""
from datetime import timedelta
import hmac
import json
from pathlib import Path
import secrets
import sqlite3
from tempfile import TemporaryDirectory
from threading import BrokenBarrierError

from budget.model import code, fields, number
from identity.model import MAX_INPUT, encode
from policy.model import require
from validators.metadata import stamp, utc
from .evidence import Evidence, checksum, object_key
from .store import Store

CACHE = "private, no-store"


class Delivery:
    """One replay's tickets. Never put a ticket, key or body on a public route."""

    def __init__(self, store, ttl):
        self.store = store
        self.ttl = timedelta(seconds=ttl)
        self.secret = secrets.token_bytes(32)
        self.tickets = {}
        self.audit = []
        self.outputs = []
        self.delivered = {}

    def manifest(self, source, now):
        state = self.store.state(source.ref)
        if state != "active":
            return dict(id=source.ref, status=state or "not_committed", downloadable=False)
        decision = source.access(now, "public")
        status = self.store.check(source.key)
        if status == "verified":
            status = "available" if decision["reason"] == "granted" else "withheld"
        return dict(id=source.ref, status=status, downloadable=status == "available")

    def _sign(self, claims):
        return hmac.digest(self.secret, encode(claims).encode(), "sha256")

    def request(self, step, now):
        op = step["op"]
        if op == "hash":
            fields(step, "op at key")
            object_key(step["key"])
            # Equal responses even for nonexistent hashes. No inventory lookup.
            result = dict(allowed=False, reason="reference_required", bytes=0, cache_control=CACHE)
            self.audit.append(dict(op=op, at=now, grant_version=None, **result))
            return result

        ticket = op in ("issue", "redeem")
        fields(step, "op at ref binding audience" + (" ticket" if ticket else ""), "via review")
        if ticket:
            code(step["ticket"])
        ref, binding, audience = code(step["ref"]), code(step["binding"]), step["audience"]
        require(audience in ("public", "operator"), "Unknown audience")
        via = step.get("via", "direct")
        require(via in ("direct", "intermediary"), "Unknown channel")
        review = code(step["review"]) if "review" in step else None
        source = self.store.sources.get(ref)
        policy = dict(reason="scope_denied", grant_version=None)
        expires = None
        if source and source.binding == binding:
            policy = source.access(now, audience, review)
            state = self.store.state(ref)
            if state != "active":
                policy["reason"] = state or "not_committed"
            elif policy["reason"] == "granted":
                status = self.store.check(source.key)
                if status != "verified":
                    policy["reason"] = status

        reason = policy["reason"]
        if op == "issue":
            require(step["ticket"] not in self.tickets, "Repeated ticket")
            if reason == "granted":
                expires = min(stamp(utc(now) + self.ttl), policy["limit"])
                claims = dict(ticket=step["ticket"], ref=ref, binding=binding, audience=audience,
                              key=source.key, version=policy["grant_version"], expires=expires, at=now)
                self.tickets[step["ticket"]] = claims, self._sign(claims)
        elif op == "redeem" and reason == "granted":
            saved = self.tickets.get(step["ticket"])
            if not saved or not hmac.compare_digest(self._sign(saved[0]), saved[1]):
                reason = "invalid_ticket"
            else:
                claims = saved[0]
                if (claims["ref"], claims["binding"], claims["audience"], claims["key"],
                    claims["version"]) != (ref, binding, audience, source.key, policy["grant_version"]):
                    reason = "ticket_scope"
                elif now >= claims["expires"]:
                    reason = "ticket_expired"
                else:
                    expires = claims["expires"]

        delivered = 0
        if reason == "granted" and op != "issue":
            data = self.store.path(source.key).read_bytes()
            if checksum(data) != source.expected or data != source.body:
                reason = "corrupt"
            else:
                self.outputs.append((ref, self.delivered.setdefault(source.key, data)))
                delivered = len(data)
        result = dict(allowed=reason == "granted", reason=reason, bytes=delivered,
                      cache_control=CACHE, signed=op == "issue" and reason == "granted",
                      expires=expires)
        self.audit.append(dict(policy, op=op, at=now, ref=ref, binding=binding,
                               audience=audience, via=via, **result))
        return result


def _apply(store, handler, step, now):
    op = step["op"]
    if op == "acquire":
        return store.acquire(step, now)
    if op in ("issue", "redeem", "hash", "download"):
        return handler.request(step, now)
    if op == "restore":
        return store.restore(step, now)
    if op == "storage":
        fields(step, "op at online")
        require(type(step["online"]) is bool, "Invalid storage status")
        store.offline = not step["online"]
        return dict(online=not store.offline)
    if op in ("withdraw", "abandon"):
        fields(step, "op at ref")
        if op == "withdraw":
            return store.withdraw(step["ref"])
        return store.abandon(step["ref"], now)
    if op in ("lose", "collect"):
        fields(step, "op at key")
        key = object_key(step["key"])
        if op == "collect":
            return store.collect(key, now)
        require(not store.offline, "Storage unavailable")
        store.path(key).unlink()
        return dict(lost=key)
    if op == "clean":
        fields(step, "op at")
        return store.clean(now)
    raise ValueError("Unexpected action")


def _run(panel, directory, db):
    fields(panel, "sources steps ttl_seconds grace_seconds")
    entries, steps = panel["sources"], panel["steps"]
    require(isinstance(entries, list) and 1 <= len(entries) <= 8
            and isinstance(steps, list) and 1 <= len(steps) <= 64, "Invalid replay size")
    sources = {}
    identities = set()
    warnings = []
    for row in entries:
        source = Evidence(row)
        identity = (source.binding, source.metadata["transfer_id"])
        require(source.ref not in sources and identity not in identities, "Duplicate reference")
        identities.add(identity)
        sources[source.ref] = source
        if not source.matches:
            warnings.append(dict(id=source.ref, reason="mime_unresolved"))
    store = Store(directory, db, sources, number(panel["grace_seconds"], 86400))
    handler = Delivery(store, number(panel["ttl_seconds"], 3600))
    clock = max(s.completed for s in sources.values())
    events = []
    for step in steps:
        now = step["at"]
        require(utc(now) >= clock, "Invalid replay order")
        clock = utc(now)
        result = _apply(store, handler, step, now)
        events.append(dict(op=step["op"], at=now, **result))
    manifest = [handler.manifest(s, now) for s in sources.values()]
    ledger = store.ledger()
    for row in ledger:
        source = sources[row["id"]]
        row["rights"] = source.access(now, "public")
        if row["state"] != "active":
            row["rights"]["reason"] = row["state"]
    report = dict(events=events, ledger=ledger, manifest=manifest,
                  inventory=store.inventory(now), audit=handler.audit, warnings=warnings,
                  deletions=store.deletions, staged=sorted(store.staged), as_of=now,
                  network_started=False, publication_allowed=False)
    return report, handler


def _evaluate(panel, finish):
    """Finish the bounded replay before disposing of its temporary files."""
    try:
        raw = encode(panel).encode()
        require(len(raw) <= MAX_INPUT, "Invalid input")
        with TemporaryDirectory() as directory:
            db = sqlite3.connect(":memory:", check_same_thread=False)
            try:
                return finish(*_run(json.loads(raw), Path(directory), db))
            finally:
                db.close()
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, AssertionError,
            OverflowError, OSError, RecursionError, sqlite3.Error, BrokenBarrierError):
        raise ValueError("Invalid object evidence or replay") from None


def reconcile(panel, *, deliver=None):
    """Replay, then optionally pass approved (reference, bytes) to a trusted offline sink."""
    require(deliver is None or callable(deliver), "Invalid sink")
    report, outputs = _evaluate(panel, lambda result, handler: (result, handler.outputs))
    if deliver is not None:
        for ref, body in outputs:
            deliver(ref, body)
    return report


def validate(panel, decision):
    """Check the complete private receipt and diagnose the first altered field."""
    def check(left, right, path):
        require(type(left) is type(right), "Incorrect " + path)
        if isinstance(left, dict):
            for name, value in left.items():
                location = path + "." + name
                require(name in right, "Incorrect " + location)
                check(value, right[name], location)
            require(left.keys() == right.keys(), "Incorrect " + path)
        elif isinstance(left, list):
            require(len(left) == len(right), "Incorrect " + path)
            for index, (a, b) in enumerate(zip(left, right)):
                check(a, b, path + "." + str(index))
        else:
            require(left == right, "Incorrect " + path)
    check(reconcile(panel), decision, "report")
    return True
