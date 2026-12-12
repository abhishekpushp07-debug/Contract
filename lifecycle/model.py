"""Bind reviewed lifecycle extracts to the scoped, immutable identity ledger."""
from itertools import groupby

from identity import history, resolve
from identity.model import MAX_INPUT, encode, prepare
from network.rules import identifier
from policy.model import fields, require, rows
from validators.metadata import utc

from .window import effective_key, instant


_REQUIRED = {
    "published": set(),
    "clarification": set(),
    "closing": set(),
    "bid_opening": set(),
    "extension": {"predecessor", "previous_deadline", "deadline"},
    "cancelled": set(),
    "withdrawn": set(),
    "retender": {"predecessor"},
    "award": {"signed_award", "amount"},
    "award_correction": {"predecessor", "signed_award", "amount", "previous_amount"},
    "award_claim": set(),
    "status": {"native_state"},
}
_OPTIONAL = {
    "published": {"deadline"},
    "retender": {"deadline"},
    "clarification": {"predecessor"},
}
_RESERVED = set().union(*_REQUIRED.values())


def _channel(scope):
    return tuple(scope[name] for name in ("buyer", "source_id", "tenant", "selector"))


def _roles(panel):
    issuer = panel["issuer"]
    mirrors = rows(panel.get("mirrors", []), "mirrors")
    require(len(mirrors) <= 8, "Too many mirror scopes")
    roles = {}
    for i, scope in enumerate([issuer, *mirrors]):
        fields(scope, "buyer source_id tenant selector")
        key = _channel(scope)
        for label in key:
            identifier(label)
        require(scope["buyer"] == issuer["buyer"] and key[:3] not in roles,
                "Ambiguous publisher")
        roles[key[:3]] = (key[3], "mirror" if i else "issuer")
    return roles


def _event(entry, lots, roles, clock):
    profile = entry["profile"]
    channel = _channel(profile)
    selector, role = roles.get(channel[:3], (None, None))
    require(channel[3] == selector, "Unapproved source or selector")
    raw = {k: v["raw"] for k, v in entry["fields"].items()}
    required = {"reference", "extra_id", "extra_kind", "extra_scope",
                "extra_effective_at", "extra_assertion"}
    require(required <= raw.keys() and all(raw[k].strip() for k in required),
            "Missing evidence for lifecycle assertion")
    kind = raw["extra_kind"]
    require(kind in _REQUIRED and (role == "issuer" or kind in ("status", "award_claim")),
            "Unsupported event or publisher")
    event_id, scope = raw["extra_id"], raw["extra_scope"]
    identifier(event_id)
    targets = lots if scope == "package" else scope.split(",")
    require(set(targets) <= set(lots) and len(set(targets)) == len(targets),
            "Invalid lot scope")
    effective = raw["extra_effective_at"]
    instant(effective, clock, allow_day=True)
    event = dict(id=event_id, kind=kind, scope=scope, lots=sorted(targets),
                 assertion=raw["extra_assertion"], effective_at=effective,
                 tender_id=entry["tender_id"], round=entry["round"], role=role,
                 source_id=profile["source_id"], tenant=profile["tenant"],
                 evidence=entry["fields"]["extra_assertion"]["evidence"])
    metadata = entry["metadata"]
    event.update(observed_at=metadata["observed_at"], processed_at=metadata["processed_at"],
                 observation_ids=[entry["observation_id"]])

    data = {}
    for name in _RESERVED:
        field = name if name == "deadline" else "extra_" + name
        if field in raw:
            require(raw[field].strip(), "Empty event detail")
            data[name] = raw[field]
    if "predecessor" in _REQUIRED[kind]:
        require("predecessor" in data, "Missing " + kind + " predecessor")
    require(_REQUIRED[kind] <= data.keys() <= _REQUIRED[kind] | _OPTIONAL.get(kind, set()),
            "Missing or misplaced event details")
    if "predecessor" in data:
        identifier(data["predecessor"])
    if "deadline" in data:
        revised = instant(data["deadline"], clock)
        if kind == "extension":
            require(instant(data["previous_deadline"], clock) < revised,
                    "Extension must increase deadline")
    for key in ("signed_award", "amount"):
        if key in data:
            require(any(c.isalnum() for c in data[key])
                    and data[key].strip().casefold() not in
                    {"na", "n/a", "unknown", "null", "none", "pending", "tbd"},
                    "Unsupported signed award")
    if kind == "award_correction":
        require(data["amount"] != data["previous_amount"], "Unchanged award amount")
    event.update(data)
    return event


def _order(events, clock):
    # Predecessors at the same instant must precede their dependents.
    # Within the ready set, sort by event type then the immutable ID.
    def effective(event):
        return effective_key(event, clock)

    rank = {kind: i for i, kind in enumerate(_REQUIRED)}
    result = []
    for _, simultaneous in groupby(sorted(events.values(), key=effective), key=effective):
        group = {e["id"]: e for e in simultaneous}
        while group:
            ready = [e for e in group.values() if e.get("predecessor") not in group]
            require(ready, "Cyclic lifecycle binding")
            event = min(ready, key=lambda e: (rank[e["kind"]], e["id"]))
            del group[event["id"]]
            result.append(event)
    return result


def _check_binding(event, prior):
    if "predecessor" not in event:
        return
    parent = prior.get(event["predecessor"])
    require(parent and set(event["lots"]) <= set(parent["lots"]),
            "Missing applicable predecessor")
    if event["kind"] == "retender":
        require(parent["kind"] in ("closing", "cancelled", "withdrawn")
                and parent["round"] and event["round"] and parent["round"] != event["round"]
                and event["tender_id"] != parent["tender_id"], "Invalid previous round")
        event["predecessor_tender_id"] = parent["tender_id"]
        return
    allowed = {"extension": ("published", "retender", "extension"),
               "award_correction": ("award", "award_correction"),
               "clarification": ("clarification",)}
    require(event["tender_id"] == parent["tender_id"] and parent["kind"] in allowed[event["kind"]],
            "Unrelated predecessor")
    event["supersedes"] = parent["id"]


def bind(panel):
    """Resolve only eligible observations so later aliases cannot change earlier reads."""
    fields(panel, "issuer lots clock as_of known_at deliveries", "mirrors")
    require(len(encode(panel).encode()) <= MAX_INPUT, "Oversized input")
    clock, knowledge = panel["clock"], panel["known_at"]
    cutoff = instant(panel["as_of"], clock)
    utc(knowledge)
    lots = rows(panel["lots"], "lots")
    require(1 <= len(lots) <= 64, "Expected 1 to 64 lots")
    for label in lots:
        identifier(label)
    require(len(set(lots)) == len(lots) and "package" not in lots, "Ambiguous lot IDs")
    roles = _roles(panel)
    deliveries = rows(panel["deliveries"], "deliveries")
    eligible = []
    for item, entry in zip(deliveries, prepare(dict(deliveries=deliveries)), strict=True):
        require(entry["kind"] == "detail" and not entry["approval"],
                "Expected reviewed detail extracts")
        facts = entry["fields"]
        require("extra_effective_at" in facts, "Missing issuer effective time")
        when = instant(facts["extra_effective_at"]["raw"], clock, allow_day=True)
        seen = entry["metadata"]
        available = max(seen["processed_at"], entry["profile"]["evidence"]["observed_at"])
        if when <= cutoff and available <= knowledge:
            eligible.append((seen["observed_at"], entry["observation_id"], item))
    if not eligible:
        return [], [], []
    # Rebuild in observation order for C031. Effective ordering is a separate step.
    ordered = [row[-1] for row in sorted(eligible, key=lambda x: x[:2])]
    report = resolve(dict(deliveries=ordered))
    for identity in report["public_identity"]:
        history(report, identity["tender_id"])
    references = {(a["comparison"], a["financial_year"]) for a in report["aliases"]
                  if a["kind"] == "buyer"}
    require(len(references) == 1, "Expected one scoped issuer invitation")
    events, originals = {}, {}
    for entry in report["observations"]:
        event = _event(entry, lots, roles, clock)
        key = event["id"]
        original = (entry["record_id"], entry["fields"], entry["profile"]["selector"])
        require(originals.setdefault(key, original) == original, "Conflicting event ID")
        if key in events:
            events[key]["observation_ids"].extend(event["observation_ids"])
        else:
            events[key] = event
    timeline = _order(events, clock)
    prior = {}
    for event in timeline:
        _check_binding(event, prior)
        prior[event["id"]] = event
    warnings = [w for w in report["warnings"]
                if clock != "issuer_local" or w["code"] != "unresolved_deadline"]
    return timeline, report["observations"], warnings
