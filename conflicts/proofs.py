"""Replay the fictional register and require each intentional error to fail precisely."""
from copy import deepcopy
from hashlib import sha256

from identity.model import encode
from provenance import parse_time

from .fixtures import fixture
from .oracle import EXPECTED, field_name, verify
from .resolution import audit, read, resolve


def _run(n, panel):
    decision = resolve(panel)
    tender = decision["scope"]["tender_id"]
    if n == 5:
        later = resolve(dict(panel, as_of="2026-06-15T00:00"))
        decision["next_day"] = read(later, tender, "2", "deadline")
    elif n == 22:
        earlier = resolve(dict(panel, known_at="2026-06-15T15:59:59Z"))
        decision["before_expiry"] = read(earlier, tender, "2", "deadline")
    verify(n, decision)
    if n in (6, 12, 21, 26):
        audit(panel, decision, "2", field_name(n))
    return decision


def _control(n, panel, decision):
    broken = deepcopy(decision)
    field = field_name(n)
    target = broken["lots"]["2"]["fields"][field]
    compare = target["comparison"]
    lookup = read
    if n == 2:
        compare[0]["value"] = " ".join(compare[0]["value"].split())
        defect, wanted = "collapsed agency wording", "Incorrect comparison.0.value"
    elif n == 3:
        del compare[1]["predecessor"]
        defect, wanted = "lost clause history", "Broken field predecessor"
    elif n == 4:
        def lookup(report, tender, lot, name):
            return read(report, tender, "2", name)
        defect, wanted = "ignored sibling lot", "Incorrect sibling"
    elif n in (6, 12, 21, 26):
        if n == 6:
            del compare[1]["receipt"]
            wanted = "Detached comparison evidence"
        elif n == 21:
            del target["notes"][0]["url"]
            wanted = "Detached operator citation"
        else:
            del target["primary"]["receipt"]
            wanted = "Detached primary citation"
        defect = "removed cited link before audit"
    elif n == 8:
        target["clock"] = parse_time(target["value"] + "T" + compare[1]["processed_at"][11:16],
                                     default_zone=panel["timezone"])
        defect, wanted = "borrowed processing hour", "Incorrect clock.time"
    elif n == 11:
        compare[0]["published_on"] = ""
        defect, wanted = "cleared publication date", "Incorrect comparison.0.published_on"
    elif n == 25:
        changed = deepcopy(panel)
        log = changed["disputes"][0]
        log["resolved_at"] = log["processed_at"]
        broken = resolve(changed)
        defect, wanted = "used log processing time", "Incorrect disputes.0.duration_seconds"
    else:
        path = {1: "value", 5: "value", 7: "value", 9: "warnings", 10: "clock.utc",
                13: "reason.basis", 14: "primary.id", 15: "comparison.1.value",
                16: "reason.clause", 17: "policy", 18: "state", 19: "definitive_alert_eligible",
                20: "comparison.1.issued_on", 22: "preference", 23: "value", 24: "state"}[n]
        keys = path.split(".")
        for key in keys[:-1]:
            target = target[int(key)] if isinstance(target, list) else target[key]
        del target[keys[-1]]
        defect, wanted = "removed " + path, "Missing " + path
        if n == 15:
            wanted = "Missing assertion value"
    try:
        if n in (6, 12, 21, 26):
            audit(panel, broken, "2", field)
        else:
            verify(n, broken, lookup)
    except (AssertionError, ValueError) as error:
        if str(error) != wanted:
            raise
        return f"{defect} ({wanted})"
    raise AssertionError("Negative control escaped")


def prove(n):
    panel = fixture(n)
    digest = sha256(encode(panel).encode()).hexdigest()
    decision = _run(n, deepcopy(panel))
    detected = _control(n, panel, decision)
    replay = deepcopy(panel)
    for label in ("orders", "sources", "claims"):
        replay[label].reverse()
    second = _run(n, replay)
    if encode(decision) != encode(second):
        raise AssertionError("Unstable replay")
    return dict(case=f"P037.{n:02}", pocket=f"C037.{n - int(n > 14):02}",
                fixture=panel, input_sha256=digest, expected=EXPECTED[n],
                decision=decision, mutation_detected=detected, result="pass", replay="pass")
