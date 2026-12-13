"""Independent facts for saved examples and their targeted negative controls."""
from hashlib import sha256
import json

from identity.model import encode
from .evidence import parent_key
from .fixtures import fixture
from .resolution import replay, validate

FIRST = "history.0.matches.0."
RANK = FIRST + "ranked."
REVIEW = "history.0.review."


def _facts(n, panel):
    first = panel["candidates"][0]
    if n == 2:
        a, b = [notice["events"][0]["scope"]["source_key"] for notice in panel["candidates"]]
        return {"links.0.scope.source_key": a, "links.0.portal_id": "33", "identity.source_id": "a",
                "candidates." + parent_key(panel["candidates"][1]) + ".scope.source_key": b,
                "candidates.count": 2, RANK + "1.conflicts": ["portal_conflict"]}
    if n == 17:
        return {RANK+"count": 2, RANK+"0.score": 1.0, RANK+"1.score": 0.95,
                RANK+"0.evidence": "obs-" + _observation_hash(first),
                RANK+"1.evidence": "obs-" + _observation_hash(panel["candidates"][1]),
                RANK+"1.portal_id": "T13", RANK+"1.conflicts": ["no_exact_identifier", "portal_id_conflict"]}
    if n == 21:
        return {FIRST + "sample": [parent_key(panel["candidates"][1])], FIRST + "threshold": 0.75,
                RANK + "1.score": 0.775, RANK + "0.exact": ["portal_id"]}
    if n == 24:
        return {"history.1.rebuilt.count": 2, "history.1.rebuilt.by_portal": {
            "T2": ["2026-06-10T15:00"], "T3": ["2026-06-10T15:00", "2026-06-15T15:00"]},
                "history.0.rebuilt.by_portal": {"T2": ["2026-06-10T15:00", "2026-06-15T15:00"]},
                "history.1.action": "replace", "candidates.count": 3}
    return {
        1: {"parents.0.reference": "NIT/7-A", "links.0.scope.reference": "NIT/7-A"},
        3: {"links.0.division": "North", "links.0.scope.reference": "NIT-9",
            RANK+"1.title_score": 1.0, RANK+"1.conflicts": ["issuer_conflict"]},
        4: {"links.0.financial_year": "2026-27", "links.count": 1, RANK+"1.conflicts": ["financial_year_conflict"]},
        5: {"links.count": 1, "links.0.lot": "lot-2", "parents.0.package": "07/lot-2"},
        6: {"links.0.portal_id": "T12", "links.0.basis": ["href"], RANK+"1.title_score": 1.0,
            "parents.0.href": first["events"][0]["evidence"]["url"]},
        7: {"parents.0.portal_id": "X8", "parents.0.alias.portal_id": "Y9",
            "identity.tender": "X8", "identity.source_id": "catalog", "links.0.portal_id": "Y9",
            "links.0.basis": ["portal_id", "alias"]},
        8: {"links.0.portal_id": "T12", RANK+"0.title_score": 0.0, RANK+"1.title_score": 1.0,
            RANK+"0.exact": ["portal_id"], RANK+"1.eligible": False},
        9: {"links.0.basis": ["worksheet"], "links.0.portal_id": "T21", "parents.0.worksheet.sheet": "BOQ",
            "parents.0.worksheet.cell": "B3", "parents.0.worksheet.value": "T21"},
        10: {"links": [], "status": "review", RANK+"count": 2, RANK+"0.score": 0.775,
             RANK+"1.score": 0.775, "warnings": ["ambiguous_text", "no_exact_identifier"]},
        11: {"links": [], "warnings": ["ambiguous_identifier", "repeated_reference"],
             FIRST+"eligible.count": 2, "status": "review"},
        12: {"links": [], "status": "review", "warnings": ["issuer_conflict"]},
        13: {"links": [], "status": "review", "warnings": ["chronology_conflict"]},
        14: {"links.count": 2, "links.0.lot": "B", "links.1.lot": "D"},
        15: {"links.count": 2, "links.0.portal_id": "T2", "links.1.portal_id": "T5"},
        16: {"history.1.rebuilt.count": 1, "links.count": 1, "links.0.portal_id": "T77", "history.0.status": "unresolved",
             "history.1.action": "backfill", "history.1.status": "linked", "history.count": 2},
        18: {REVIEW+"operator": "reviewer-8", REVIEW+"case": "44",
             REVIEW+"reason": "Signed annex confirms the portal record", REVIEW+"action": "approve",
             REVIEW+"parent": parent_key(first), "links.0.portal_id": "T9", "links.0.reviewed": True},
        19: {"history.0.rule": "r4", "history.1.rule": "r5", "history.1.action": "confirm"},
        20: {"audit.false_fraction": "1/50", "audit.total": 50, "audit.incorrect": ["association-23"]},
        22: {"history.0.links.0.portal_id": "T2", "history.1.links.0.portal_id": "T3",
             "history.1.action": "replace", "links.0.portal_id": "T3"},
        23: {"history.1.action": "revoke", "history.0.links.0.portal_id": "T2", "links": [],
             "status": "revoked", "history.1.review.reason": "Erroneous selection"},
        25: {"links": [], "status": "unresolved", "warnings": ["no_exact_identifier"]},
        26: {"history.1.at": "2026-04-14T10:12:00Z", "history.0.at": "2026-04-07T10:12:00Z",
             "history.0.status": "unresolved", "history.1.status": "linked", "history.1.action": "backfill",
             "discovered_at": "2026-04-07T10:12:00Z"},
    }[n]


def _observation_hash(notice):
    delivery = notice["delivery"]
    source = delivery["observation"]["source_key"]
    return sha256(encode([source, delivery["record"], delivery["envelope"]]).encode()).hexdigest()


def _at(result, path):
    value = result
    for name in path.split("."):
        if name == "count":
            value = len(value)
        elif name == "by_portal":
            value = {v["portal_id"]: [m["deadline"] for m in v["milestones"]] for v in value}
        else:
            value = value[int(name) if isinstance(value, list) else name]
    return value


def _check(expected, result):
    for path, wanted in expected.items():
        try:
            matched = encode(_at(result, path)) == encode(wanted)
        except (KeyError, TypeError, IndexError):
            matched = False
        if not matched:
            raise AssertionError("Incorrect " + path)


def _damage(n, decision):
    links, history = decision["links"], decision["history"]
    match = history[0]["matches"][0]
    ranked = match["ranked"]
    if n == 1:
        decision["parents"][0]["reference"] = "NIT7"
    elif n == 2:
        links[0] = dict(portal_id="33")
    elif n in (3, 4, 6, 8, 10, 11, 12, 13, 25):
        parent = ranked[1 if n in (3, 4, 6, 8) else 0]["parent"]
        candidate = decision["candidates"][parent]
        links[:] = [dict(parent=parent, scope=candidate["scope"], division=candidate["division"],
                         lot="01", portal_id=candidate["portal_id"], financial_year=candidate["financial_year"],
                         basis=["title" if n in (3, 6, 8) else "assumed"])]
    elif n in (5, 14):
        links.extend(dict(links[0], lot=lot) for lot in (["lot-3"] if n == 5 else ["A", "C"]))
    elif n == 7:
        decision["parents"][0]["portal_id"] = "Y9"
    elif n == 9:
        links[0].update(basis=["filename"], portal_id="T13")
    elif n == 15:
        links.pop(0)
    elif n == 16:
        links.append(links[0].copy())
        history[-1]["rebuilt"].append(history[-1]["rebuilt"][0].copy())
    elif n == 17:
        match["ranked"] = [ranked[0]["parent"]]
    elif n == 18:
        history[0]["review"] = dict(action="approve")
    elif n == 19:
        history[0]["rule"] = "r5"
    elif n == 20:
        decision["audit"].update(false_fraction="0/50", incorrect=[])
    elif n == 21:
        match["sample"] = [ranked[0]["parent"]]
    elif n == 22:
        history[0] = history[1]
    elif n == 23:
        history.clear()
    elif n == 24:
        history[1]["rebuilt"].append(dict(portal_id="T4", milestones=[]))
    elif n == 26:
        history[1]["at"] = history[0]["at"]


def prove(n):
    panel = fixture(n)
    saved = encode(panel)
    expected = _facts(n, panel)
    result = replay(panel)
    _check(expected, result)
    damaged = json.loads(encode(result))
    _damage(n, damaged)
    target = next(iter(expected))
    try:
        _check(expected, damaged)
    except AssertionError as exc:
        if str(exc) != "Incorrect " + target:
            raise
    else:
        raise AssertionError("Missed " + target)
    try:
        validate(panel, damaged)
    except ValueError as exc:
        if str(exc) != "Changed " + target.split(".")[0]:
            raise
    else:
        raise AssertionError("Accepted corrupted decision")
    if encode(replay(json.loads(saved))) != encode(result):
        raise AssertionError("Unstable decision")
    return dict(case=f"P062.{n:02}", pocket=f"C062.{n-int(n>23):02}", fixture=panel,
                expected=expected, decision=result, mutation_detected="Incorrect " + target,
                input_sha256=sha256(saved.encode()).hexdigest(), result="pass", replay="pass")
