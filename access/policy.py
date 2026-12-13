"""One authorization decision per trusted identity and server-resolved target."""
from datetime import timedelta
from hashlib import sha256
import re

from identity.model import encode
from policy.model import require
from rights import evaluate
from rights.schema import canonical_origin

from .checks import array, bounded, code, integer, keys, time
from .privacy import account_review, counts, deletion, role_review

# Exact action -> (resource class, eligible roles). No wildcard or implied superuser.
RULES = {
    "notice.read": ("notice", ("visitor", "source-maintainer", "document-reviewer")),
    "document.read": ("document", ("document-reviewer",)),
    "extraction.annotate": ("extraction", ("document-reviewer",)),
    "source.parser": ("source", ("source-maintainer",)),
    "source.schedule": ("source", ("source-maintainer",)),
    "source.pause": ("source", ("incident-responder",)),
    "source.reset": ("source", ("source-admin",)),
    "invoice.read": ("invoice", ("billing",)),
    "preference.read": ("preference", ()),
    "contact.export": ("contacts", ()),
    "credential.read": ("connector", ()),
    "connector.configure": ("connector", ("key-custodian",)),
    "connector.rotate": ("connector", ("key-custodian",)),
    "diagnostic.record": ("diagnostic", ("source-maintainer",)),
    "actions.inventory": ("policy", ("access-reviewer",)),
    "override.issue": ("document", ("access-reviewer",)),
    "account.review": ("account", ("access-reviewer",)),
    "roles.review": ("policy", ("access-reviewer",)),
    "counts.export": ("analytics", ("vendor", "privacy-officer")),
    "contact.expire": ("subscriber", ("privacy-officer",)),
    "subscriber.delete": ("subscriber", ("privacy-officer",)),
    "deletion.verify": ("subscriber", ("privacy-officer",)),
}
ROLES = frozenset(role for _, roles in RULES.values() for role in roles)
VISIBILITY = {"notice": "public", "document": "restricted", "preference": "private",
              "contacts": "private", "subscriber": "private", "connector": "secret"}
SCOPE = ("tenant", "source", "id")


def _terms(target, data):
    """Construct the requests here. Never accept a caller's precomputed 'allow'."""
    notice = target["kind"] == "notice"
    if "terms" not in data:
        return "missing-terms", {}
    keys(data, "terms" if notice else "terms sha256")
    terms = data["terms"]
    keys(terms, "tenant source origin snapshots resource")
    resource, history = terms["resource"], array(terms["snapshots"], 16)
    keys(resource, "id url owner class public" + ("" if notice else " copy captured_at"))
    for snapshot in history:
        require(isinstance(snapshot, dict) and snapshot.get("origin") == terms["origin"], "Other source")
        array(snapshot.get("rules"), 64)
    if (any(target[k] != terms[k] for k in ("tenant", "source"))
            or terms["origin"] != canonical_origin(resource["url"])
            or resource["id"] != target["id"] or resource["class"] != target["kind"]
            or resource["public"] is not notice):
        return "wrong-resource", {}
    actions = ("metadata",) if notice else ("retain", "mirror")
    checks = evaluate(dict(snapshots=history, resources=[resource], requests=[
        dict(id=a, action=a, resource=target["id"], at=target["at"]) for a in actions
    ]))["decisions"]
    evidence = dict(terms_sha256=sha256(encode(terms).encode()).hexdigest(),
                    checks=[dict(action=c["action"], reason=c["reason"]) for c in checks])
    if any(c["status"] != "allow" for c in checks):
        return "source-rights", evidence
    if notice:
        return "granted", evidence
    copy = code(resource["copy"]["id"])
    require(checks[-1]["manifest"]["local_url"] == "/copies/" + copy
            and type(data["sha256"]) is str and re.fullmatch("[a-f0-9]{64}", data["sha256"]),
            "No bound local copy")
    return "granted", dict(evidence, copy=copy)


def _grant(actor, target, grant, issuing):
    keys(grant, "tenant source id copy reviewer approver start end sha256", "reason revoked_at")
    if not grant.get("reason"):
        return "reason-required"
    require(grant["reason"] in ("extraction-review", "appeal-review"), "Unknown review purpose")
    reviewer, approver = code(grant["reviewer"]), code(grant["approver"])
    start, end, at = time(grant["start"]), time(grant["end"]), time(target["at"])
    require(start < end and end - start <= timedelta(days=1), "Invalid temporary grant window")
    code(grant["copy"])
    require(type(grant["sha256"]) is str and re.fullmatch("[a-f0-9]{64}", grant["sha256"]),
            "Invalid grant digest")
    if (any(grant[k] != target[k] for k in SCOPE) or reviewer == approver
            or actor["id"] != (approver if issuing else reviewer)):
        return "grant-scope"
    if "revoked_at" in grant and time(grant["revoked_at"]) <= at:
        return "revoked"
    if at < start or at >= end:
        return "grant-expired" if at >= end else "grant-pending"
    return "granted"


def _review(actor, action, target, data, audit):
    if action == "notice.read":
        return _terms(target, data)
    if action in ("document.read", "override.issue"):
        issuing = action == "override.issue"
        if issuing:
            keys(data, "grant")
        grant = data.get("grant") if issuing else actor.get("grant")
        if grant is None:
            return "missing-grant", {}
        reason = _grant(actor, target, grant, issuing)
        if reason != "granted":
            return reason, {}
        if issuing:
            require("revoked_at" not in grant, "Cannot reissue a revoked grant")
            audit.update(approver=grant["approver"], purpose=grant["reason"], expires=grant["end"])
            return reason, dict(grant=grant.copy())
        reason, effect = _terms(target, data)
        if reason == "granted":
            if effect["copy"] != grant["copy"] or data["sha256"] != grant["sha256"]:
                return "grant-scope", {}
            audit.update(copy=grant["copy"], approver=grant["approver"], purpose=grant["reason"],
                         expires=grant["end"])
        return reason, effect
    if action == "actions.inventory":
        keys(data, "actions")
        verbs = array(data["actions"], len(RULES))
        require(verbs and all(type(v) is str and v in RULES for v in verbs)
                and len(set(verbs)) == len(verbs), "Unknown or duplicate action")
        effect = dict(actions=[dict(action=v, kind=RULES[v][0], roles=list(RULES[v][1])) for v in verbs])
    elif action == "source.schedule":
        keys(data, "before after")
        audit.update(before=integer(data["before"], 1, 10080), after=integer(data["after"], 1, 10080))
        effect = dict(interval_minutes=data["after"])
    elif action == "source.pause":
        keys(data, "incident affected")
        if data["affected"] is not True:
            return "unaffected", {}
        audit.update(incident=code(data["incident"]))
        effect = dict(paused=True)
    elif action == "invoice.read":
        keys(data, "amount_paise status", "bidder_files")
        require(data["status"] in ("paid", "due", "void"), "Unknown billing status")
        effect = dict(amount_paise=integer(data["amount_paise"], 0, 10**13), status=data["status"])
    elif action == "diagnostic.record":
        keys(data, "contact")
        require(type(data["contact"]) is str and 0 < len(data["contact"]) <= 128, "Invalid contact field")
        audit.update(contact="[masked]")
        effect = dict(recorded=True)
    elif action in ("connector.configure", "connector.rotate"):
        rotate = action == "connector.rotate"
        keys(data, "manager slot version" + (" previous start retire" if rotate else ""))
        require(data["manager"] == "vault", "Unknown key manager")
        effect = dict(reference=dict(manager="vault", slot=code(data["slot"]), version=code(data["version"])))
        if rotate:
            start, retire = time(data["start"]), time(data["retire"])
            require(start <= time(target["at"]) < retire <= start + timedelta(days=1)
                    and code(data["previous"]) != data["version"], "Invalid rotation window")
            audit.update(before=data["previous"], after=data["version"], start=data["start"], retire=data["retire"])
            effect.update(active=data["version"], previous_valid_until=data["retire"])
    elif action in ("contact.expire", "subscriber.delete", "deletion.verify"):
        return deletion(action, target, data)
    elif action == "counts.export":
        effect = counts(data)
    elif action == "account.review":
        effect = account_review(target, data, ROLES)
    elif action == "roles.review":
        effect = role_review(target["at"], data, ROLES)
    else:
        require(action in ("source.parser", "source.reset", "extraction.annotate"), "Unsupported action")
        keys(data, "")
        effect = dict(permission=action)
    return "granted", effect


def authorize(actor, action, target):
    """Evaluate a trusted offline snapshot. Malformed evidence raises ValueError."""
    bounded([actor, action, target])
    keys(actor, "id tenant source role active start end", "grant")
    keys(target, "id tenant source kind at", "details")
    for field in SCOPE:
        code(actor[field])
        code(target[field])
    role, kind = code(actor["role"]), code(target["kind"])
    require(type(action) is str and len(action) <= 48 and isinstance(target.get("details", {}), dict),
            "Invalid action or metadata")
    now, start = time(target["at"]), time(actor["start"])
    end = time(actor["end"]) if actor["end"] is not None else None
    require(type(actor["active"]) is bool and (end is None or start < end), "Invalid assignment")
    audit = dict(actor=actor["id"], action=action if action in RULES else "unknown", at=target["at"],
                 tenant=target["tenant"], source=target["source"], target=target["id"], kind=kind)
    effect = {}
    if not actor["active"] or now < start or (end is not None and now >= end):
        reason = "inactive"
    elif actor["tenant"] != target["tenant"]:
        reason = "tenant-scope"
    elif actor["source"] != target["source"]:
        reason = "source-scope"
    elif action not in RULES or RULES[action][0] != kind:
        reason = "unsupported"
    elif role not in RULES[action][1]:
        reason = "role-denied"
    else:
        reason, effect = _review(actor, action, target, target.get("details", {}), audit)
    audit.update(reason=reason)
    visibility = VISIBILITY.get(kind, "internal")
    if visibility == "public" and reason != "granted":
        visibility = "unconfirmed"
    return dict(allowed=reason == "granted", reason=reason, visibility=visibility, audit=audit, effect=effect)
