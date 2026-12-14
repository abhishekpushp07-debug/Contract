"""R31 Per-file grants on one synthetic origin, decided by the existing rights evaluator."""
from rights import evaluate

ORIGIN = "https://portal.invalid"
OWNER = "Synthetic Works Office"
START, END = "2026-11-01T00:00:00Z", "2027-06-01T00:00:00Z"
AT = "2026-12-01T09:00:00Z"
CAPTURED = "2026-12-01T08:00:00Z"


def rule(rid, action, path, effect="allow", **limits):
    return {"id": rid, "action": action, "path": path, "owner": OWNER, "class": "attachment",
            "effect": effect, "start": START, "end": END, **limits}


def resource(rid, path, **extra):
    return {"id": rid, "url": ORIGIN + path, "owner": OWNER, "class": "attachment", **extra}


def decide(rules, resources, asks, at=AT):
    """R31 Return {(resource id, action): decision}; robots resolved as no exclusions (synthetic)."""
    panel = {"snapshots": [{"id": "terms1", "origin": ORIGIN, "url": ORIGIN + "/terms",
                            "observed_at": START, "evidence": "Synthetic terms page, section 1",
                            "robots": {"url": ORIGIN + "/robots.txt", "disallow": []}, "rules": rules}],
             "resources": resources,
             "requests": [{"id": f"q{i}", "at": at, "resource": rid, "action": action}
                          for i, (rid, action) in enumerate(asks, 1)]}
    return {(d["resource"], d["action"]): d for d in evaluate(panel)["decisions"]}


def allowed(decision, action, resource_id=None):
    """R31 True only for a current allow on exactly this action (and resource when given)."""
    return (decision is not None and decision["action"] == action and decision["status"] == "allow"
            and (resource_id is None or decision["resource"] == resource_id))
