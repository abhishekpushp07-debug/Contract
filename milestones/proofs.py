"""Known outcomes and examples of wrong decisions that must fail validation."""
from hashlib import sha256
import json

from identity.model import encode
from .fixtures import fixture
from .projector import apply_schedule_change, validate

LOT = "lots.A."
CLOSE = LOT + "submission_close."
END = CLOSE + "effective."
CHAIN = CLOSE + "history."
INTENT = LOT + "intents."
FIRST = "2026-06-05T15:00"
NINTH = "2026-06-09T15:00"

# The first assertion in each case is also the targeted mutation check.
EXPECTED = {
    1: {CHAIN+"0.role": "submission_close", LOT+"technical_opening.state": "absent",
        END+"raw": "2026-06-12T15:00"},
    2: {LOT+"technical_opening.effective.time": "15:30", END+"raw": FIRST,
        LOT+"technical_opening.effective.utc": None},
    3: {LOT+"financial_opening.effective.reason": "not_announced",
        LOT+"financial_opening.state": "unknown", LOT+"financial_opening.effective.utc": None, END+"raw": FIRST},
    4: {LOT+"pre_bid.effective.month_day": "05-05", LOT+"pre_bid.effective.date": None, END+"raw": FIRST},
    5: {CHAIN+"0.previous.raw": "7 June", END+"raw": "9 June", CHAIN+"0.previous.month_day": "06-07"},
    6: {END+"raw": "9 June 15:00", END+"time": "15:00", END+"date": None,
        END+"reason": "missing_year", LOT+"technical_opening.state": "absent"},
    7: {END+"utc_time": "10:30", END+"timezone": "Asia/Kolkata", END+"zone_text": "IST",
        END+"utc": None, END+"zone_origin": "explicit"},
    8: {END+"precision": "second", END+"time": "15:00:30", END+"utc": None},
    9: {END+"time": None, END+"precision": "day", END+"month_day": "07-08", END+"utc": None},
    10: {END+"order": "C2", END+"raw": NINTH, CHAIN+"2.replaces": "C1",
         "orders.C2.citation": "Page 1, C2 explicitly replaces C1"},
    11: {END+"raw": FIRST, CLOSE+"pending.0.reading.raw": NINTH,
         CLOSE+"warnings": ["awaiting_activation"], LOT+"intents": []},
    12: {CHAIN+"1.urgent": True, CHAIN+"1.delta_seconds": -172800, END+"date": "2026-06-18",
         INTENT+"0.urgent": True},
    13: {CHAIN+"1.delta_minutes": 120, END+"time": "16:00", CHAIN+"1.previous.time": "14:00"},
    14: {END+"date": "2026-06-09", CHAIN+"count": 3, CHAIN+"1.reading.date": "2026-06-06",
         CHAIN+"2.previous.date": "2026-06-06", CHAIN+"2.replaces": "C1"},
    15: {CLOSE+"effective": None, CLOSE+"state": "unresolved_order", CLOSE+"unresolved.count": 2,
         LOT+"status": "unknown", LOT+"intents": []},
    16: {END+"raw": NINTH, END+"order": "C1", "orders.C1.rank": 4, LOT+"comparisons.0.rank": 1,
         LOT+"comparisons.0.value": FIRST, CLOSE+"warnings": ["secondary_disagreement"]},
    17: {CLOSE+"effective": None, CLOSE+"state": "conflict", CLOSE+"unresolved.count": 2,
         CLOSE+"unresolved.0.reading.date": "2026-06-07", CLOSE+"unresolved.1.reading.date": "2026-06-09"},
    18: {"lots.B.submission_close.effective.raw": FIRST, END+"raw": NINTH, "orders.C1.links.0.lot": "A",
         "lots.B.submission_close.history.count": 1},
    19: {CLOSE+"original.reading.raw": FIRST, CHAIN+"count": 4, CHAIN+"0.reading.raw": FIRST,
         END+"order": "C3", END+"date": "2026-06-14"},
    20: {LOT+"status": "active_under_extension", END+"raw": NINTH, CLOSE+"original.reading.raw": FIRST},
    21: {INTENT+"0.after": "2026-04-06T12:02:00Z", INTENT+"count": 1, INTENT+"0.kind": "amendment",
         INTENT+"0.commit": "stored-C1", "orders.C1.commit.at": "2026-04-06T12:02:00Z"},
    22: {INTENT+"count": 1, "orders.C1.feeds": ["changes", "index", "notice"], "notifications_sent": 0,
         CHAIN+"count": 2},
    23: {LOT+"reminders.0.state": "invalidated", LOT+"reminders.1.state": "scheduled",
         LOT+"reminders.0.at": "2026-05-07T09:30:00Z", LOT+"reminders.1.at": "2026-05-09T09:30:00Z",
         LOT+"reminders.count": 2},
    24: {INTENT+"0.late_discovery": True, CHAIN+"1.late_discovery": True, END+"raw": NINTH,
         CLOSE+"warnings": ["late_discovery"]},
    25: {CHAIN+"2.correction.revoked": "C1", CHAIN+"2.correction.restored": "original",
         CHAIN+"2.correction.withdrawn_value": "2026-06-05T18:00", END+"raw": FIRST,
         INTENT+"0.kind": "correction"},
    26: {END+"raw": FIRST, END+"order": "original", CHAIN+"count": 1, "orders": {}, "deferred": 1},
}


def _damage(n, result):
    lot = result["lots"]["A"]
    close = lot["submission_close"]
    last = close["history"][-1]
    end = close["effective"]
    if n in (1, 6):
        lot["technical_opening"], lot["submission_close"] = close, lot["technical_opening"]
    elif n in (2, 3, 4):
        field = {2: "technical_opening", 3: "financial_opening", 4: "pre_bid"}[n]
        lot["submission_close"], lot[field] = lot[field], close
    elif n == 5:
        last["previous"] = last["reading"]
    elif n == 7:
        end["utc_time"] = "16:00"
    elif n == 8:
        end.update(precision="minute", time="15:00")
    elif n == 9:
        end["time"] = "23:59"
    elif n == 10:
        del end["order"]
    elif n == 11:
        close["effective"] = close["pending"][0]["reading"]
    elif n == 12:
        close["history"].pop()
        close["effective"] = close["original"]["reading"]
        lot["intents"] = []
    elif n == 13:
        last["delta_minutes"] = 0
    elif n == 14:
        close["effective"] = close["history"][1]["reading"]
    elif n == 15:
        close["effective"] = max(close["unresolved"], key=lambda row: row["discovered_at"])["reading"]
    elif n == 16:
        end.update(raw=lot["comparisons"][0]["value"], order="echo")
    elif n == 17:
        close["effective"] = dict(raw="2026-06-08T15:00")
    elif n == 18:
        result["lots"]["B"]["submission_close"] = close
    elif n == 19:
        close["original"] = last
    elif n == 20:
        lot["status"] = "closed"
    elif n == 21:
        lot["intents"][0]["after"] = "2026-04-06T12:01:59Z"
    elif n == 22:
        lot["intents"] *= 3
        result["notifications_sent"] = 3
    elif n == 23:
        lot["reminders"][0]["state"] = "scheduled"
    elif n == 24:
        lot["intents"][0]["late_discovery"] = False
    elif n == 25:
        del last["correction"]
        lot["intents"] = []
    elif n == 26:
        end.update(raw=NINTH, order="C1")


def _check(expected, decision):
    for path, wanted in expected.items():
        value = decision
        try:
            for field in path.split("."):
                if field == "count":
                    value = len(value)
                else:
                    value = value[int(field) if isinstance(value, list) else field]
            matched = encode(value) == encode(wanted)
        except (KeyError, IndexError, TypeError):
            matched = False
        if not matched:
            raise AssertionError("Incorrect " + path)


def prove(n):
    event = fixture(n)
    saved = encode(event)
    expected = EXPECTED[n]
    decision = apply_schedule_change(event)
    _check(expected, decision)
    altered = json.loads(encode(decision))
    _damage(n, altered)
    error = "Incorrect " + next(iter(expected))
    try:
        _check(expected, altered)
    except AssertionError as exc:
        if str(exc) != error:
            raise
    else:
        raise AssertionError("Missed incorrect schedule")
    try:
        validate(event, altered)
    except ValueError as exc:
        if str(exc) != "Changed lots":
            raise
    else:
        raise AssertionError("Accepted altered schedule")
    if encode(apply_schedule_change(json.loads(saved))) != encode(decision):
        raise AssertionError("Unstable projection")
    return dict(case=f"P063.{n:02}", pocket=f"C063.{n-int(n > 5):02}", fixture=event,
                expected=expected, decision=decision, mutation_detected=error,
                input_sha256=sha256(saved.encode()).hexdigest(), result="pass", replay="pass")
