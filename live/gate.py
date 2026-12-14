"""Publisher policy gate: every use of reviewed material needs its own rights decision.

Each dimension maps to one action in the offline rights evaluator. "unknown"
covers a missing, pending, conflicting or not yet effective decision and blocks
that use exactly like a denial. Permission for one dimension never implies another.
Bytes that passed through several resources (a redirect chain) carry the
strictest decision of every one of them.
"""
from hashlib import sha256

import rights
from policy.model import require


DIMENSIONS = {
    "access": "retrieve",            # automated retrieval of this exact resource
    "fields": "metadata",            # keep structured notice fields
    "retention": "retain",           # keep received bytes until a deadline
    "attachments": "mirror",         # keep a copy of an attached file
    "processing": "extract",         # internal parsing, OCR or extraction
    "redistribution": "derivative",  # publish derived material
    "cadence": "listing",            # repeated automated checks at an interval
}
KINDS = ("listing", "correction", "detail", "document")
LISTED = ("listing", "correction")
USES = ("fields", "retention", "attachments", "processing", "redistribution")
_STATUS = {"allow": "allow", "deny": "deny", "pending": "unknown"}
_RANK = {"allow": 0, "not_applicable": 0, "unknown": 1, "deny": 2}
_UNCATALOGUED = dict(status="unknown", reason="uncatalogued", snapshot=None, rules=[])


def _evaluate(panel, resource, at, requests):
    """Assess material captured at `at`. A prior copy receipt is out of scope here."""
    require(isinstance(panel, dict) and isinstance(panel.get("resources"), list), "Expected a panel")
    matches = [r for r in panel["resources"] if isinstance(r, dict) and r.get("id") == resource]
    require(len(matches) == 1, "Unknown resource")
    item = {k: v for k, v in matches[0].items() if k not in ("captured_at", "copy")}
    item["captured_at"] = at
    resources = [item if r is matches[0] else r for r in panel["resources"]]
    report = rights.evaluate(dict(snapshots=panel.get("snapshots"), resources=resources,
                                  requests=[dict(q, resource=resource, at=at) for q in requests]))
    return {d["id"]: d for d in report["decisions"]}


def _entry(decision):
    return dict(status=_STATUS[decision["status"]], reason=decision["reason"],
                snapshot=decision["snapshot"], rules=decision["active"])


def _strictest(entries):
    return max(entries, key=lambda entry: _RANK[entry["status"]])


def _summary(resources, kind, at, minutes, decisions, retain_until):
    refusal = None
    for name in ("access", "cadence"):
        status = decisions[name]["status"]
        if refusal is None and status not in ("allow", "not_applicable"):
            refusal = f"{name}_{status}"
    allowed = decisions["retention"]["status"] == "allow"
    return dict(resources=resources, kind=kind, at=at, interval_minutes=minutes,
                decisions=decisions, retrieval=refusal is None, refusal=refusal,
                retain_until=retain_until if allowed else None)


def decide(panel, resource, kind, at, interval_minutes):
    """Return one decision per dimension for retrieving `resource` at UTC second `at`."""
    require(kind in KINDS, "Unknown kind")
    require(type(interval_minutes) is int and interval_minutes > 0, "Expected whole minutes")
    requests = [dict(id=name, action=action) for name, action in DIMENSIONS.items()
                if name != "cadence"]
    if kind in LISTED:
        requests.append(dict(id="cadence", action="listing", interval_minutes=interval_minutes))
    if kind == "detail":
        requests.append(dict(id="detail", action="detail"))
    found = _evaluate(panel, resource, at, requests)
    decisions = {name: _entry(found[name]) for name in DIMENSIONS if name in found}
    if kind not in LISTED:
        decisions["cadence"] = dict(status="not_applicable", reason="not_listing",
                                    snapshot=None, rules=[])
    if kind == "detail":
        # Detail pages need both grants. The stricter outcome governs access.
        decisions["access"] = _strictest([decisions["access"], _entry(found["detail"])])
    return _summary([resource], kind, at, interval_minutes,
                    {name: decisions[name] for name in DIMENSIONS},
                    found["retention"]["retain_until"])


def combine(gates):
    """Strictest decision per dimension over every resource that served or forwarded bytes.

    `gates` lists one decide() result per request in order, starting with the
    entry. None stands for a hop with no catalogue resource: every decided
    dimension except access becomes unknown. The narrowest retention deadline wins.
    """
    require(isinstance(gates, list) and gates and gates[0] is not None, "Expected the entry first")
    first = gates[0]
    decisions = {}
    for name in DIMENSIONS:
        mine = first["decisions"][name]
        if mine["status"] == "not_applicable":  # Every gate shares the route's kind.
            decisions[name] = mine
            continue
        decisions[name] = _strictest([
            gate["decisions"][name] if gate is not None else
            (mine if name == "access" else _UNCATALOGUED) for gate in gates])
    deadlines = [g["retain_until"] for g in gates if g is not None and g["retain_until"]]
    return _summary([g["resources"][0] if g else None for g in gates], first["kind"], first["at"],
                    first["interval_minutes"], decisions, min(deadlines) if deadlines else None)


def admissible(gate):
    """Bytes may be held only under an access grant and without a denied cadence.

    An unknown cadence (for example a hop outside the catalogue) is reported in
    `held` instead. The worker checks cadence for the entry before any request.
    """
    decisions = gate["decisions"]
    return decisions["access"]["status"] == "allow" and decisions["cadence"]["status"] != "deny"


def hold(gate, body):
    """Describe received bytes and every use that is not allowed.

    Callers must not persist the bytes when `retain` is False. The B02-2
    observation record maps retain=False to link_only. Processing waits for
    process() and an allowed processing decision.
    """
    require(admissible(gate), "Retrieval was not permitted")
    require(isinstance(body, bytes) and body, "Expected received bytes")
    decisions = gate["decisions"]
    uses = {name: decisions[name]["status"] for name in USES}
    held = sorted(name for name, entry in decisions.items()
                  if entry["status"] not in ("allow", "not_applicable"))
    retain = all(decisions[name]["status"] == "allow" for name in ("access", "retention", "fields"))
    return dict(resources=list(gate["resources"]), kind=gate["kind"], received_at=gate["at"],
                sha256=sha256(body).hexdigest(), size=len(body), uses=uses, retain=retain,
                retain_until=gate["retain_until"] if retain else None, state="unprocessed",
                held=held)


def process(panel, material, body, at, processor):
    """Run `processor` once, only under processing grants current at `at` for every resource.

    Returns (material, result). Processed material comes back unchanged and the
    processor is not called again. Without an explicit grant for each resource
    the material stays unprocessed and the processor is never called.
    """
    require(isinstance(body, bytes) and sha256(body).hexdigest() == material["sha256"],
            "Bytes do not match the material")
    require(material["state"] in ("unprocessed", "processed"), "Unknown material state")
    if material["state"] == "processed":
        return dict(material), None
    statuses = ["unknown" if resource is None else _STATUS[_evaluate(
        panel, resource, at, [dict(id="processing", action="extract")])["processing"]["status"]]
        for resource in material["resources"]]
    allowed = bool(statuses) and all(status == "allow" for status in statuses)
    held = sorted(set(material["held"]) - {"processing"} | (set() if allowed else {"processing"}))
    if not allowed:
        return dict(material, held=held), None
    return dict(material, state="processed", held=held, processed_at=at), processor(body)
