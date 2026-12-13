"""Compare independent observations, try a specific defect, then replay saved input."""
from base64 import b64decode
from copy import deepcopy
from hashlib import sha256
import json

from budget.model import digest, encode
from .discovery import discover_amendments, validate
from .fixtures import fixture

CURRENT_ROW = "checks.0.current.pages.0.rows.0"
PREVIOUS_ROW = "checks.0.previous.pages.0.rows.0"


def _hash(text):
    return sha256(text.encode()).hexdigest()


def _expected(n, panel):
    if n == 5:
        before, after = [sha256(b64decode(r["source"]["body_b64"])).hexdigest()
                         for r in panel["files"]["observations"]]
        return {"candidates.0.after_sha256": after, "candidates.0.before_sha256": before,
                "candidates.0.same_url": True, "candidates.0.trigger": "file_hash",
                "files.0.versions.1.digest": after, "files.0.current": None}
    return {
        1: {"candidates.count": 1, "candidates.0.identity.native": "C-8",
            "checks.0.channel": "notices", "checks.1.channel": "corrections",
            "checks.1.current.pages.0.rows.0.board.native": "C-8"},
        2: {"queue.0.action": "inspect", "queue.0.target.tender": "T42",
            "candidates.0.changes.0.after": "2026-04-07T10:00:00Z",
            "candidates.0.trigger": "changed_by", CURRENT_ROW+".title": "Harbour repairs",
            PREVIOUS_ROW+".title": "Harbour repairs"},
        3: {"candidates.0.changes.0.after": _hash("Due 23 April"),
            "candidates.0.changes.0.before": _hash("Due 20 April"), "candidates.0.trigger": "body_hash"},
        4: {"candidates.0.changes.0.added": ["SBD"], "candidates.0.changes.0.missing": [],
            "candidates.0.changes.0.moved": [], "candidates.0.trigger": "manifest"},
        6: {"candidates.0.identity.native": "C-8", "candidates.0.trigger": "new_id",
            PREVIOUS_ROW+".identity.native": "C-7", "candidates.count": 1},
        7: {"checks.0.inspected_pages": [1, 2], "queue.0.target.tender": "T05",
            "queue.0.reason": "late_insertion", "queue.0.page": 2, "checks.0.current.pages.1.rows.0.published_at":
            "2026-04-07T08:00:00Z"},
        8: {"external.0.authoritative": False, "external.0.citation": "Harbour Daily, page 4, cites NIT 17",
            "external.0.identity.tender": "17", "candidates": []},
        9: {"candidates.0.lifecycle_action": None, "candidates.0.applied": False,
            "candidates.0.label": "Correction", CURRENT_ROW+".body": "Tender cancelled"},
        10: {"deleted_blobs": [], "candidates.0.changes.0.missing": ["BOQ"],
             CURRENT_ROW+".manifest.extent": "complete", PREVIOUS_ROW+".manifest.entries.1.name": "BOQ"},
        11: {PREVIOUS_ROW+".manifest.entries.2.name": "SBD", CURRENT_ROW+".manifest.entries.count": 2,
             "candidates.0.changes.0.missing": ["SBD"]},
        12: {"candidates.count": 1, "candidates.0.observations.count": 2,
             "candidates.0.syndication.citation": "Joint issue 8, page 3"},
        13: {"checks.0.overlap.count": 4, "checks.0.overlap.1.previous_page": 1,
             "checks.0.overlap.1.current_page": 2, "checks.0.current.pages.1.rows.0.identity.native": "C-6",
             "checks.0.current.cursor.page": 3, "checks.0.resumed_from.page": 2,
             "candidates.count": 1, "candidates.0.identity.native": "C-8"},
        14: {"queue.0.target.tender": "T31", "queue.0.action": "check_parent", "queue.0.sent": False,
             "candidates.0.identity.native": "C-11"},
        15: {"queue.0.action": "recheck", "queue.0.target.tender": "T42",
             "candidates.0.changes.0.added": ["Drawings"]},
        16: {"candidates.0.published_at": "2026-04-07T10:00:00Z",
             "candidates.0.first_seen": "2026-04-07T10:12:00Z"},
        17: {CURRENT_ROW+".timezone": dict(raw="IST", cell=dict(table="register", row=2, column=9)),
             "candidates.0.published_at": "2026-04-07T04:30:00Z"},
        18: {"candidates": [], "cosmetic.0.before": _hash("Due 20 April"),
             "cosmetic.0.after": _hash("Due  20 April"), "cosmetic.count": 1},
        19: {"candidates.0.trigger": "body_hash", "candidates.0.identity.native": None,
             "candidates.0.changes.0.after": _hash("Due 20 May")},
        20: {"candidates.0.status": "incomplete", "candidates.0.missing": ["BOQ"],
             "queue.0.action": "retry", "queue.0.component": "BOQ"},
        21: {"reconciliation.0.identity.native": "C8", "reconciliation.0.reason": "missing_from_daily",
             "reconciliation.count": 1, "coverage_certified": False, CURRENT_ROW+".identity.native": "C7"},
        22: {"outages.0.amendments_during_outage": None, "outages.0.duration_seconds": 1200,
             "outages.0.start": "2026-04-07T09:00:00Z", "outages.0.end": "2026-04-07T09:20:00Z",
             "coverage_certified": False},
        23: {"checks.0.inspected_pages": [3, 2, 1], "checks.0.resumed_from.page": 3,
             "checks.0.resumed_from.timestamp": "2026-04-07T09:30:00Z",
             "candidates.0.identity.native": "C-5"},
        24: {"candidates.0.lag_seconds": 360, CURRENT_ROW+".board.delay_minutes": 6,
             CURRENT_ROW+".visible_at": "2026-04-07T10:02:00Z",
             "candidates.0.first_seen": "2026-04-07T10:08:00Z"},
        25: {"checks.0.last_checked": "2026-04-07T10:12:00Z", "checks.0.current.pages.0.status": "parsed",
             "checks.0.previous.cursor.timestamp": "2026-04-07T09:30:00Z", "candidates": [], "queue": []},
        26: {"candidates.0.discovery": "late_backfill", "candidates.0.identity.native": "C9",
             CURRENT_ROW+".age_seconds": 172800},
    }[n]


def _at(obj, path):
    for token in path.split("."):
        if isinstance(obj, list):
            obj = len(obj) if token == "count" else obj[int(token)]
        else:
            obj = obj[token]
    return obj


def _check(facts, result):
    for path, value in facts.items():
        try:
            matched = encode(_at(result, path)) == encode(value)
        except (KeyError, IndexError, TypeError):
            matched = False
        if not matched:
            raise AssertionError("Incorrect " + path)


def _damage(n, result):
    checks, changes = result["checks"], result["candidates"]
    if n in (1, 3):
        changes.clear()
    elif n in (2, 14, 15):
        result["queue"].clear()
    elif n == 4:
        changes[0]["changes"][0]["added"] = ["NIT", "BOQ", "SBD"]
    elif n == 5:
        changes[0]["after_sha256"] = changes[0]["before_sha256"]
    elif n == 6:
        changes[0]["identity"]["native"] = "C-7"
    elif n == 7:
        checks[0]["inspected_pages"] = [1]
        result["queue"].clear()
    elif n == 8:
        result["external"][0]["authoritative"] = True
    elif n == 9:
        changes[0]["lifecycle_action"] = "reopen"
    elif n == 10:
        result["deleted_blobs"].append(_at(result, PREVIOUS_ROW + ".manifest.entries.1"))
    elif n == 11:
        _at(result, PREVIOUS_ROW)["manifest"] = _at(result, CURRENT_ROW + ".manifest")
    elif n == 12:
        second = deepcopy(changes[0])
        second["observations"] = [changes[0]["observations"].pop()]
        second["identity"] = _at(result, "checks.1.current.pages.0.rows.0.identity")
        changes.append(second)
    elif n == 13:
        checks[0]["overlap"].pop(1)
        checks[0]["current"]["pages"][1]["rows"].pop(0)
    elif n == 16:
        changes[0]["published_at"] = changes[0]["first_seen"]
    elif n == 17:
        _at(result, CURRENT_ROW + ".timezone")["raw"] = "UTC"
        changes[0]["published_at"] = "2026-04-07T10:00:00Z"
    elif n == 18:
        changes.append(dict(result["cosmetic"][0], priority="critical"))
    elif n == 19:
        changes[0]["trigger"] = "new_id"
    elif n == 20:
        changes[0]["status"] = "complete"
        result["queue"].pop(0)
    elif n == 21:
        result["reconciliation"].clear()
        result["coverage_certified"] = True
    elif n == 22:
        result["outages"][0]["amendments_during_outage"] = 0
        result["coverage_certified"] = True
    elif n == 23:
        checks[0].update(resumed_from=None, inspected_pages=[1])
    elif n == 24:
        changes[0]["lag_seconds"] = 6 * 3600
    elif n == 25:
        checks[0]["last_checked"] = checks[0]["previous"]["cursor"]["timestamp"]
    elif n == 26:
        changes[0]["discovery"] = "timely_alert"


def prove(n):
    panel = fixture(n)
    expected = _expected(n, panel)
    saved = encode(panel)
    decision = discover_amendments(panel)
    _check(expected, decision)
    damaged = json.loads(encode(decision))
    _damage(n, damaged)
    target = next(iter(expected))
    try:
        _check(expected, damaged)
    except AssertionError as defect:
        if str(defect) != "Incorrect " + target:
            raise
    else:
        raise AssertionError("Missed " + target)
    try:
        validate(panel, damaged)
    except ValueError as exc:
        if str(exc) != "Changed " + target.split(".")[0]:
            raise
    else:
        raise AssertionError("Accepted changed decision")
    replay = discover_amendments(json.loads(saved))
    if encode(replay) != encode(decision):
        raise AssertionError("Unstable discovery")
    return dict(case=f"P061.{n:02}", pocket=f"C061.{n-int(n>10):02}",
                input_sha256=digest(panel), fixture=panel, expected=expected, decision=decision,
                mutation_detected="Incorrect " + target, result="pass", replay="pass")
