"""Publisher policy gate: every use of reviewed material needs its own rights decision.

Each dimension maps to one action in the offline rights evaluator. "unknown"
covers a missing, pending, conflicting or not yet effective decision and blocks
that use exactly like a denial. Permission for one dimension never implies another.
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
_RANK = {"allow": 0, "unknown": 1, "deny": 2}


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
        detail = _entry(found["detail"])
        if _RANK[detail["status"]] > _RANK[decisions["access"]["status"]]:
            decisions["access"] = detail
    refusal = None
    for name in ("access", "cadence"):
        status = decisions[name]["status"]
        if refusal is None and status not in ("allow", "not_applicable"):
            refusal = f"{name}_{status}"
    retain = found["retention"]
    return dict(resource=resource, kind=kind, at=at, interval_minutes=interval_minutes,
                decisions={name: decisions[name] for name in DIMENSIONS},
                retrieval=refusal is None, refusal=refusal,
                retain_until=retain["retain_until"] if retain["status"] == "allow" else None)


def hold(gate, body):
    """Describe received bytes. Every later use waits for its own allowed decision."""
    require(gate["retrieval"] is True, "Retrieval was not permitted")
    require(isinstance(body, bytes) and body, "Expected received bytes")
    uses = {name: gate["decisions"][name]["status"] for name in USES}
    processing = uses["processing"]
    return dict(resource=gate["resource"], kind=gate["kind"], received_at=gate["at"],
                sha256=sha256(body).hexdigest(), size=len(body), uses=uses,
                retain_until=gate["retain_until"], state="unprocessed",
                held=None if processing == "allow" else "processing_" + processing)


def process(panel, material, body, at, processor):
    """Run `processor` once, only under a processing grant current at `at`.

    Returns (material, result). Without an explicit grant the material stays
    unprocessed and the processor is never called.
    """
    require(isinstance(body, bytes) and sha256(body).hexdigest() == material["sha256"],
            "Bytes do not match the material")
    require(material["state"] in ("unprocessed", "processed"), "Unknown material state")
    if material["state"] == "processed":
        return dict(material), None
    found = _evaluate(panel, material["resource"], at, [dict(id="processing", action="extract")])
    status = _STATUS[found["processing"]["status"]]
    if status != "allow":
        return dict(material, held="processing_" + status), None
    return dict(material, state="processed", held=None, processed_at=at), processor(body)
