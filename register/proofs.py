"""Use real projections and compare targeted assertions before and after a fault."""
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
import json

from .engine import operator_contacts, publish, reconcile
from .fixtures import directory, fixture
from .history import approve, read
from .refresh import rehearse


def _freeze(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False)


def evaluate(n, sample, *, break_link=False):
    catalogue, panel = directory(), sample["panel"]
    if n == 24:
        return reconcile(panel)
    if n in (18, 22, 26):
        first = approve((), catalogue, panel)
        both = approve(first, catalogue, sample["next"])
        if break_link:
            both = (*first, replace(both[-1], previous=None))
        if n == 22:
            return dict(first=read(first), second=read(both))
        return dict(historical=read(both, **sample["lookup"]), latest=read(both))
    snapshot = publish(catalogue, panel, **sample.get("query", {}))
    if n == 2:
        detail = operator_contacts(panel, "works", authorize=lambda key: key == "works")
        return dict(public=snapshot, operator=detail)
    return snapshot


# Handwritten assertions independent of the fixture generator and publisher.
# A path checks a specific output field. Lists also check cardinality and order.
CHECKED = "2026-04-02T10:00:00Z"
FROM = "2026-03-01T00:00:00Z"
TO = "2026-04-01T00:00:00Z"
EXPECTED = {
    1: {"rows.0.state": "Bihar", "rows.0.lastSuccess": CHECKED, "rows.0.lastAttempt": CHECKED},
    2: {"operator.owner": "steward@example.invalid", "public.rows.0.sourceId": "roads"},
    3: {"rows.*.sourceId": ["roads"], "rows.*.state": ["Bihar"], "regions.*.state": ["Bihar"]},
    4: {"rows.*.buyerId": ["engineering"], "rows.0.buyer": "District engineering office"},
    5: {"rows.0.roles": ["awards", "notices"], "sourceCount": 1},
    6: {"rows.0.stage": "candidate", "rows.0.lastAttempt": None},
    7: {"sourceCount": 2, "rows.*.sourceId": ["council", "roads"]},
    8: {"authorityCount": 1, "buyerCount": 3, "rows.*.authorityId": ["works-dept"] * 3},
    9: {"rows.0.audit.total": 7, "rows.0.audit.matched": 7},
    10: {"rows.0.audit.from": FROM, "rows.0.audit.to": TO, "rows.0.audit.matched": 18,
         "rows.0.audit.total": 20, "rows.0.audit.auditRole": "notices",
         "rows.0.gaps": ["Unmatched reference invitations (2)"]},
    11: {"rows.0.audit.accessible": 7},
    12: {"rows.0.audit.sourceLagMinutes": 10.0},
    13: {"rows.0.audit.amendmentLagMinutes": 45.0, "rows.0.audit.sourceLagMinutes": 10.0},
    14: {"rows.0.freshness": "stale", "rows.0.audit.sampled": "2026-04-01T10:00:00Z"},
    15: {"rows.0.freshness": "unmeasured", "rows.0.audit": None},
    16: {"rows.0.permission": "link-only"},
    17: {"rows.0.official": "https://roads.example.org/board/"},
    18: {"historical.revision": "r1", "historical.rows.*.sourceId": ["roads"], "latest.sourceCount": 2},
    19: {"sourceCount": 1, "rows.*.sourceId": ["roads"], "regions.0.sourceCount": 1},
    20: {"regions.0.state": "Bihar", "regions.0.status": "mixed", "rows.0.stage": "unavailable",
         "rows.*.freshness": ["unmeasured", "current"]},
    21: {"regions": [dict(state="Ladakh", kind="ut", status="empty", sourceCount=0)],
         "rows": [], "authorityCount": None},
    22: {"first.asOf": "2026-04-15T10:00:00Z", "second.asOf": "2026-04-16T10:00:00Z"},
    23: {"rows.0.buyerId": "engineering", "rows.0.sourceId": "roads"},
    24: {"claimed": 3, "approved": 2, "excess": 1, "missing": 0},
    25: {"rows.*.freshness": ["stale", "current"]},
    26: {"historical.revision": "r1", "historical.sourceCount": 1, "latest.revision": "r2",
         "latest.sourceCount": 2},
}


def _read(node, parts):
    if not parts:
        return node
    first, *rest = parts
    if first == "*":
        return [_read(item, rest) for item in node]
    return _read(node[int(first) if first.isdigit() else first], rest)


def verify(n, result):
    try:
        for path, expected in EXPECTED[n].items():
            if _freeze(_read(result, path.split("."))) != _freeze(expected):
                raise AssertionError(f"Unexpected {path}")
        public = _freeze(result["public"] if n == 2 else result)
        if any(token in public for token in ("@", '"owner"', '"internal"', '"escalation"')):
            raise AssertionError("Contact leaked to the public register")
    except (KeyError, TypeError, IndexError) as error:
        raise AssertionError("Missing coverage assertion") from error


REMOVED = {
    1: "rows.0.lastSuccess", 2: "operator.owner", 3: "rows.0", 4: "rows.0", 6: "rows.0.stage",
    9: "rows.0.audit.total", 11: "rows.0.audit.accessible", 13: "rows.0.audit.amendmentLagMinutes",
    14: "rows.0.audit.sampled", 16: "rows.0.permission", 20: "regions.0.status", 21: "regions.0",
    24: "excess", 25: "rows.0.freshness",
}
FAULTS = {
    **{n: "Removed " + path for n, path in REMOVED.items()},
    5: "Merged the two channel roles",
    7: "Merged portals by vendor before counting",
    8: "Collapsed three offices to one buyer before counting",
    10: "Used matched invitations as the reference population",
    12: "Used processing time as the observation clock",
    15: "Substituted a numeric default for an unmeasured channel",
    17: "Detached issuer verification",
    18: "Removed the prior binding before the as-of lookup",
    19: "Duplicated a sector observation in the published rows",
    22: "Substituted processing time for the second export date",
    23: "Disclosed the private escalation contact",
    26: "Removed the prior binding before the revision lookup",
}


def corrupt(n, sample, result):
    changed = deepcopy(sample)
    panel = changed["panel"]
    first = panel["dossiers"][0]
    if n in (18, 26):
        try:
            return evaluate(n, changed, break_link=True)
        except ValueError:
            return {"rejected": "broken predecessor"}
    if n in (5, 7, 8, 10, 12, 17):
        if n == 5:
            first["roles"] = first["roles"][:1]
            panel["claims"] = panel["claims"][:1]
        elif n in (7, 8):
            scopes = directory().scopes
            merged = {}
            for item in panel["dossiers"]:
                group = item["vendor"] if n == 7 else scopes[item["id"]].authority_id
                merged.setdefault(group, item)
            panel["dossiers"] = list(merged.values())
            kept = {row["id"] for row in merged.values()}
            panel["claims"] = [item for item in panel["claims"] if item["id"] in kept]
        elif n == 10:
            first["audit"]["reference"] = first["audit"]["observed"]
        elif n == 12:
            event = first["audit"]["notice"]
            event["observed"] = event["processed"]
        else:
            del first["issuerProof"]
        return evaluate(n, changed)
    damaged = deepcopy(result)
    if n in REMOVED:
        *path, key = REMOVED[n].split(".")
        del _read(damaged, path)[int(key) if key.isdigit() else key]
    elif n == 15:
        damaged["rows"][0]["audit"] = dict(matched=0, total=0)
    elif n == 19:
        damaged["rows"].append(deepcopy(damaged["rows"][0]))
    elif n == 22:
        damaged["second"]["asOf"] = sample["processed"]
    elif n == 23:
        damaged["rows"][0]["escalation"] = first["internal"]["escalation"]
    else:
        raise ValueError("No fault specified")
    return damaged


def _exit_check():
    landing = directory().scopes["works"].official
    observations = [dict(id=f"notice-{i}", primary_type="invitation", collector_id="roads",
                         source_url=landing, source_body_sha256="a" * 64, last_checked=CHECKED)
                    for i in range(7)]
    visits = [dict(url=landing, kind="resource", at=CHECKED, status=200, sha256="a" * 64),
              dict(url=landing, kind="resource", at="2026-04-02T10:05:00Z", status=503)]
    report = rehearse(directory(), "roads", landing, {"notices": observations}, visits)
    after = report["after"]
    if (after["retainedCount"] != 7 or after["httpStatus"] != 503
            or after["lastSuccess"] != CHECKED or after["result"] != "failed"):
        raise AssertionError("Failed listing retention check")
    return report


def prove(n):
    sample = fixture(n)
    frozen = _freeze(sample)
    result = evaluate(n, sample)
    verify(n, result)
    replay = evaluate(n, json.loads(frozen))
    if _freeze(result) != _freeze(replay) or _freeze(sample) != frozen:
        raise AssertionError("Changed input or unstable replay")
    fault = corrupt(n, sample, result)
    try:
        verify(n, fault)
    except AssertionError:
        pass
    else:
        raise AssertionError("Undetected fault")
    record = dict(kind="synthetic", case=f"P010.{n:02}", pocket=f"C010.{max(1, n-1):02}",
                  fixture=sample, input_sha256=sha256(frozen.encode()).hexdigest(),
                  expected=EXPECTED[n], decision=result, mutation_detected=FAULTS[n],
                  replay="pass", result="pass")
    if n == 1:
        record["phase_check"] = _exit_check()
    return record
