"""Synthetic public changes, independent predicates and targeted faulty decisions."""
from copy import deepcopy
from hashlib import sha256
import json

from identity.model import encode
from policy.model import require
from .model import replay


def fixture(n):
    route = dict(channel="local", consent_at="2026-01-01T10:04:00Z", offset=330)
    rule = dict(tenant="state", subscriber="R1", sources=["board"], route=route, watch="W3",
                label="Drain works", revision=1, since="2026-01-02T00:00:00Z", version=1,
                filters=dict(tender="T1"), kinds=["revision", "notice"], paused=False)
    before = dict(title="Main drain", categories=["civil works"], sites=["D3"], estimate=1_000_000,
                  submission="2026-04-10T11:00:00Z")
    after = dict(before, submission="2026-04-15T11:00:00Z")
    event = dict(tenant="state", source="board", evidence="C2", access="public", origin="publication",
                 tender="T1", lot="A", at="2026-03-01T11:00:00Z", before=before, after=after)
    panel = dict(rules=[rule], events=[event], as_of="2026-03-01T11:02:00Z")
    if n == 1:
        rule["filters"] = dict(tender="T8")
        event["tender"] = "T9"
    elif n == 2:
        rule["filters"] = dict(sites=["D3"])
        panel["events"].append(dict(event, tender="T2", after=dict(after, sites=["D1"], issuer_site="D3")))
    elif n == 3:
        rule["filters"] = dict(keyword="Drain", category="civil works")
        panel["events"].extend([dict(event, tender="T2", after=dict(after, categories=["supplies"])),
                                dict(event, tender="T3", after=dict(after, title="Bridge works"))])
    elif n == 4:
        rule["kinds"] = ["revision"]
        event.update(before=None, evidence="N1")
    elif n == 5:
        route.update(channel="email", offset=0)
    elif n in (6, 7):
        rule["filters"] = dict(min_lakh=10, sites=["D3"])
        if n == 7:
            after["estimate"] = None
            panel["rules"].append(dict(rule, version=2, watch="W4"))
    elif n == 8:
        rule["filters"] = dict(sites=["V2", "V1"])
        after["sites"] = ["V1", "V2"]
    elif n == 9:
        rule["kinds"] = ["boq_available"]
        event.update(before=dict(before, boq=False), after=dict(before, boq=True))
    elif n == 10:
        rule["kinds"] = ["submission"]
        event.update(before=dict(before, opening="2026-04-11T11:00:00Z"),
                     after=dict(before, opening="2026-04-12T11:00:00Z"))
    elif n == 11:
        rule.update(filters=dict(tender="T1", lot="A"), kinds=["cancelled"])
        event.update(lot="B", before=dict(before, cancelled=False), after=dict(before, cancelled=True))
    elif n in (12, 14):
        route.update(digest="18:00")
        if n == 14:
            event["at"] = "2026-03-01T19:00:00Z"
            panel["as_of"] = "2026-03-01T19:01:00Z"
    elif n == 13:
        route.update(quiet=["22:00", "07:00"])
        event["at"] = "2026-03-01T20:30:00Z"
        panel["as_of"] = "2026-03-01T20:31:00Z"
    elif n == 15:
        rule["filters"] = dict(keyword="drain")
        panel["rules"].append(dict(rule, watch="W4", filters=dict(category="civil works")))
    elif n == 16:
        rule["filters"] = dict(sites=["D3"], category="7")
        after["categories"] = ["7"]
    elif n == 17:
        rule["paused"] = True
    elif n == 18:
        route.update(channel="email", revoked_at="2026-03-01T11:01:00Z")
    elif n == 19:
        rule.update(filters=dict(sites=["D3"]), kinds=["notice"])
        panel["events"] = [dict(event, tender=f"T{i}", before=None, origin="repair",
                                evidence=f"R{i}") for i in range(1000)]
    elif n == 20:
        rule.update(filters=dict(category="streetlighting"), kinds=["category"])
        event["after"] = dict(before, categories=["civil works", "streetlighting"])
    elif n == 21:
        panel["events"].insert(0, dict(event, at="2026-02-01T11:00:00Z", evidence="N1",
                                      before=None, after=before))
    elif n == 22:
        panel.update(preview=True)
        panel["events"].append(dict(event, tender="T2"))
    elif n == 23:
        route.update(channel="sms", invalid_at="2026-03-01T11:01:00Z")
    elif n == 24:
        rule.update(filters=dict(sites=["D1"]))
        panel["rules"].append(dict(rule, revision=2, since="2026-02-04T00:00:00Z", filters=dict(sites=["D2"])))
        first = dict(before, sites=["D1"])
        panel["events"].insert(0, dict(event, at="2026-02-01T11:00:00Z", evidence="N1", before=None, after=first))
        event.update(before=first, after=dict(after, sites=["D2"]))
    elif n == 25:
        panel.update(metrics=dict(start="2026-02-01T00:00:00Z", end="2026-03-01T00:00:00Z",
                                  recipients=[f"R{i}" for i in range(100)],
                                  opt_outs=[dict(recipient=f"R{i}", at="2026-02-14T12:00:00Z") for i in range(5)]))
    elif n == 26:
        panel["rules"].append(dict(rule, watch="W4"))
        panel.update(delete="W3")
    return panel


CHECKS = {
    1: ("T8 only", "related buyer substituted for T8"),
    2: ("D3 performance only", "issuer alone matched D3"),
    3: ("drain and civil works", "category lost from keyword watch"),
    4: ("revision only", "initial notice alerted"),
    5: ("email opt-in at 10:04 UTC", "implicit consent"),
    6: ("INR 1000000 minimum and D3", "district dropped"),
    7: ("version 1 still excludes unknown", "unknown included on rollout"),
    8: ("one alert covering two villages", "duplicate village alert"),
    9: ("BOQ became available", "BOQ treated as a new tender"),
    10: ("opening only", "spurious submission extension"),
    11: ("B cancellation excluded by A", "whole tender cancellation"),
    12: ("daily digest pending until 18:00", "instant digest"),
    13: ("02:00 held until 07:00 IST", "routine alert released at 02:00"),
    14: ("subscriber day 2 March", "UTC bucket"),
    15: ("one item with both reasons", "identical alert duplicated"),
    16: ("worksite D3 and category 7 recorded", "missing match evidence"),
    17: ("paused rule suppressed", "paused watch alerted"),
    18: ("consent withdrawn after match", "stale consent used"),
    19: ("1000 repairs suppressed", "repair flood"),
    20: ("streetlighting newly classified", "corrigendum treated as new tender"),
    21: ("C2 revises N1", "revision counted as first notice"),
    22: ("preview one hit, no alerts", "preview dispatched"),
    23: ("permanently invalid route expired", "unlimited retries"),
    24: ("D1 then D2 with dated revisions", "current rule applied retrospectively"),
    25: ("5 of 100 recipients during February", "platform denominator"),
    26: ("only W3 deleted", "duplicate label deleted both"),
}


def validate(n, result):
    alerts, decisions, watches = (result[k] for k in ("alerts", "decisions", "watches"))
    first = decisions[0]
    statuses = [d["status"] for d in decisions]
    one = len(alerts) == 1
    if n == 1:
        valid = not alerts and statuses == ["filter_excluded"] and first["tender"] == "T9"
    elif n in (2, 3):
        valid = one and alerts[0]["tender"] == "T1" and statuses == ["matched"] + ["filter_excluded"] * (n - 1)
        if n == 3:
            valid = valid and watches[0]["filters"] == dict(keyword="drain", category="civil works")
    elif n == 4:
        valid = not alerts and statuses == ["event_excluded"] and first["kinds"] == ["notice"]
    elif n == 5:
        valid = one and watches[0]["route"] == dict(channel="email", consent_at="2026-01-01T10:04:00Z", offset=0)
    elif n == 6:
        valid = one and watches[0]["filters"] == dict(min_rupees=1_000_000, sites=["D3"], unknown="exclude")
    elif n == 7:
        valid = (one and statuses == ["filter_excluded", "matched"] and watches[0]["version"] == 1
                 and watches[0]["filters"]["unknown"] == "exclude" and
                 [m["watch"] for m in alerts[0]["matches"]] == ["W4"])
    elif n == 8:
        valid = one and alerts[0]["matches"][0]["reason"] == dict(worksites=["V1", "V2"])
    elif n == 9:
        valid = one and alerts[0]["kinds"] == ["revision", "boq_available"] and first["selected"] == ["boq_available"]
    elif n == 10:
        valid = not alerts and first["changed"] == ["opening"] and statuses == ["event_excluded"]
    elif n == 11:
        valid = not alerts and first["lot"] == "B" and "cancelled" in first["kinds"] and statuses == ["filter_excluded"]
    elif n in (12, 13, 14):
        date = "2026-03-01" if n == 12 else "2026-03-02"
        clock = "07:00" if n == 13 else "18:00"
        valid = (one and alerts[0]["due_local"] == f"{date}T{clock}:00+05:30"
                 and alerts[0]["local_day"] == date and alerts[0]["status"] == "pending"
                 and alerts[0]["holds"] == (["quiet"] if n == 13 else ["digest"]))
    elif n == 15:
        valid = one and [m["watch"] for m in alerts[0]["matches"]] == ["W3", "W4"]
    elif n == 16:
        valid = one and alerts[0]["matches"][0]["reason"] == dict(worksites=["D3"], category="7")
    elif n == 17:
        valid = not alerts and statuses == ["paused"]
    elif n == 18:
        valid = not alerts and first["matched"] and statuses == ["unsubscribed"]
    elif n == 19:
        valid = not alerts and statuses == ["repair"] * 1000 and result["match_count"] == 0
    elif n == 20:
        valid = (one and alerts[0]["kinds"] == ["revision", "category"]
                 and alerts[0]["matches"][0]["reason"] == dict(category="streetlighting")
                 and alerts[0]["changes"]["categories"]["from"] == ["civil works"])
    elif n == 21:
        valid = (len(alerts) == 2 and alerts[0]["kinds"] == ["notice"] and decisions[1]["evidence"] == "C2"
                 and alerts[1]["kinds"] == ["revision", "submission"])
    elif n == 22:
        valid = not alerts and result["preview"] and result["match_count"] == 1 and result["outgoing"] == 0
    elif n == 23:
        valid = not alerts and result["route"] == "expired" and result["retries"] == 0
    elif n == 24:
        valid = [(d["revision"], d["reason"]["worksites"]) for d in decisions] == [(1, ["D1"]), (2, ["D2"])]
    elif n == 25:
        valid = result["metrics"] == dict(opt_outs=5, recipients=100, rate="5/100",
                                          start="2026-02-01T00:00:00Z", end="2026-03-01T00:00:00Z")
    else:
        valid = [r["watch"] for r in watches] == ["W4"] and [d["watch"] for d in decisions] == ["W4"]
    require(valid and result["outgoing"] == 0, CHECKS[n][1])


def mutate(n, result):
    alerts, decisions, watches = (result[k] for k in ("alerts", "decisions", "watches"))
    if n in (1, 2, 4, 10, 11, 17, 18):
        bad = {1: ("T9", "revision"), 2: ("T2", "issuer"), 4: ("T1", "notice"),
               10: ("T1", "submission"), 11: ("T1", "cancelled"), 17: ("T1", "revision"),
               18: ("T1", "revision")}[n]
        alerts.append(dict(tender=bad[0], kinds=[bad[1]], status="ready"))
    elif n == 3:
        del watches[0]["filters"]["category"]
    elif n == 5:
        del watches[0]["route"]["consent_at"]
    elif n == 6:
        del watches[0]["filters"]["sites"]
    elif n == 7:
        decisions[0]["status"] = "matched"
        alerts[0]["matches"].append(dict(watch="W3"))
    elif n in (8, 15):
        alerts.append(deepcopy(alerts[0]))
    elif n in (9, 20, 21):
        alerts[-1]["kinds"] = ["notice"]
    elif n in (12, 13):
        alerts[0].update(status="ready", due_local="2026-03-02T02:00:00+05:30" if n == 13 else "2026-03-01T16:30:00+05:30")
    elif n == 14:
        alerts[0]["local_day"] = "2026-03-01"
    elif n == 16:
        alerts[0]["matches"][0]["reason"] = {}
    elif n == 19:
        alerts.extend(dict(tender=f"T{i}", kinds=["notice"]) for i in range(1000))
    elif n == 22:
        result["outgoing"] = 1
    elif n == 23:
        result.update(route="active", retries="unlimited")
    elif n == 24:
        decisions[0].update(revision=2, reason=dict(worksites=["D2"]))
    elif n == 25:
        result["metrics"].update(recipients=10000, rate="5% of all users")
    else:
        watches.clear()


def prove(n):
    request = fixture(n)
    data = encode(request).encode()
    decision = replay(request)
    validate(n, decision)
    require(encode(replay(json.loads(data))) == encode(decision), "Decision changed on reload")
    faulty = deepcopy(decision)
    mutate(n, faulty)
    expected, error = CHECKS[n]
    try:
        validate(n, faulty)
    except ValueError as exc:
        require(str(exc) == error, "Unexpected failure")
    else:
        raise AssertionError("Faulty match accepted")
    return dict(case=f"P078.{n:02}", pocket=f"C078.{n - (n > 6):02}", fixture=request, expected=expected,
                input_sha256=sha256(data).hexdigest(), decision=decision, mutation_detected=error,
                replay="pass", result="pass")
