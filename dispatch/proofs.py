"""Independent expectations for the offline dispatch examples."""
from copy import deepcopy
from hashlib import sha256
import json

from identity.model import encode
from policy.model import require
from .fixtures import fixture
from .model import deliver


CHECKS = {
    1: ("Two attempts retain one canonical key", "Retry changed the event key"),
    2: ("District Office and its order link appear in the body", "Incorrect issuing authority"),
    3: ("Only a stable internal tender and lot reference", "Expiring session in notification"),
    4: ("Both 6 March closing times in UTC+05:30", "Prior closing time missing"),
    5: ("Subject identifies only Lot G", "Subject incorrectly covers all lots"),
    6: ("Zero attempts after revocation", "Attempt after opt-out"),
    7: ("Complete single-line SMS within 320 characters", "Critical deadline truncated"),
    8: ("Earlier close follows configured urgent route", "Unsupported urgency override"),
    9: ("Ten recorder attempts and four waiting", "Rolling provider budget exceeded"),
    10: ("First accepted attempt persists receipt reference X", "Missing attempt evidence"),
    11: ("Unavailable service retries after 60 seconds", "Temporary failure treated as opt-out"),
    12: ("Invalid recipient permanently stops retries", "Unbounded retry after rejection"),
    13: ("Timeout remains unresolved with one attempt", "Blind retry before reconciliation"),
    14: ("One confirmation for X and one delivered alert", "Delivery counted twice"),
    15: ("Ten-minute delay cannot fit five-minute lifetime", "Delivery after expiry"),
    16: ("No attempt for a past closing reminder", "Obsolete reminder sent"),
    17: ("Revision 4 suppresses draft 3", "Obsolete version attempted"),
    18: ("Correction names original receipt X and corrects 14:00 to 15:00", "Detached correction"),
    19: ("Only district-board documents service unavailable", "Outage scope expanded"),
    20: ("Cutoff at 18:00 starts next daily interval", "Boundary event counted twice"),
    21: ("Acceptance without confirmation counts zero deliveries", "Acceptance counted as delivery"),
    22: ("10:01 to 10:07 takes 360 seconds", "Incorrect delivery delay"),
    23: ("Ten bounces in fifty attempted alerts is 20%", "Cohort bounce rate lost"),
    24: ("One local recording and zero external sends", "Production traffic in sandbox"),
    25: ("Digest and urgent workers both enforce revocation", "Digest ignored unsubscribe"),
    26: ("₹12 divided by 40 deliveries yields ₹0.30", "Cost divided by active users"),
}


def replay(intent):
    return deliver(intent)


def reversed_input(intent):
    data = deepcopy(intent)
    for name in ("jobs", "subscriptions", "receipts", "updates"):
        data.get(name, []).reverse()
    for job in data["jobs"]:
        job["runs"].reverse()
    return data


def validate(n, result):
    records, stats = result["messages"], result["metrics"]
    first, last = records[0], records[-1]
    attempts = first["attempts"]
    msg = attempts[0].get("message", {}) if attempts else {}
    body = msg.get("body", "")
    status = first["status"]
    old = "Old 2026-03-06 15:00+05:30"
    new = "New 2026-03-06 16:00+05:30"
    if n == 1:
        valid = (len(attempts) == 2 and first["key"].startswith("alert-")
                 and all(a["key"] == first["key"] for a in attempts))
    elif n == 2:
        valid = (msg.get("issuer") == "District Office" and "District Office" in body
                 and "https://board.example/orders/3" in body)
    elif n == 3:
        valid = (msg.get("internal") == "/?tender=T7&lot=G" and "/?tender=T7&lot=G" in body
                 and "session" not in encode(result))
    elif n == 4:
        valid = old + " / " + new in body
    elif n == 5:
        valid = msg.get("subject") == "T7 Lot G closing change"
    elif n == 6:
        valid = status == "unsubscribed" and not attempts and first["checks"][0]["consent_checked"]
    elif n == 7:
        valid = (msg.get("channel") == "sms" and len(body) == msg["characters"] <= 320
                 and "\n" not in body and old in body and new in body and msg["official"] in body)
    elif n == 8:
        valid = (first["schedule"] == dict(queue="urgent", advance=True, advance_rule="urgent",
                                           due_at="2026-03-01T09:30:00Z") and status == "accepted")
    elif n == 9:
        valid = (stats["attempts"] == sum(len(r["attempts"]) for r in records) == 10
                 and stats["queued"] == sum(r["status"] == "queued" for r in records) == 4)
    elif n == 10:
        valid = (len(attempts) == 1 and attempts[0]["attempt"] == 1 and attempts[0]["outcome"] == "accepted"
                 and attempts[0]["provider_id"] == first["provider_id"] == "X")
    elif n == 11:
        valid = status == "retry" and first.get("retry_at") == "2026-03-01T10:02:00Z"
    elif n == 12:
        valid = status == "failed" and first["reason"] == "permanent" and len(attempts) == 1 and "retry_at" not in first
    elif n == 13:
        valid = status == "reconcile" and result["reconcile"] == [first["key"]] and len(attempts) == 1
    elif n == 14:
        valid = (stats["delivered"] == len(records) == len(first["receipts"]) == 1 and status == "delivered"
                 and first["provider_id"] == "X" and not result["reconcile"])
    elif n == 15:
        valid = status == "expired" and first["reason"] == "retry_outside_window" and len(attempts) == 1
    elif n == 16:
        valid = status == "expired" and not attempts
    elif n == 17:
        valid = status == "superseded" and first["version"] == 3 and not attempts
    elif n == 18:
        correction = last["attempts"][0]["message"]["body"]
        valid = (status == "delivered" and last.get("original") == first["key"]
                 and "Corrects " + first["key"] + " (receipt X)" in correction
                 and "14:00+05:30" in correction and old in correction and new in correction)
    elif n == 19:
        valid = body.split("\n")[0] == "district-board documents service unavailable"
    elif n == 20:
        closed, upcoming = result["digest"]["closed"], result["digest"]["next"]
        valid = (closed["start"] == "2026-02-28T18:00:00+05:30" and closed["end"] == upcoming["start"]
                 == "2026-03-01T18:00:00+05:30" and upcoming["end"] == "2026-03-02T18:00:00+05:30"
                 and closed["keys"] == [first["key"]] and upcoming["keys"] == [last["key"]]
                 and last["status"] == "held")
    elif n == 21:
        valid = status == "accepted" and stats["accepted"] == 1 and stats["delivered"] == 0
    elif n == 22:
        valid = (status == "delivered" and first["delay_seconds"] == 360
                 and first["accepted_at"] == "2026-03-01T10:01:00Z" and first["received_at"] == "2026-03-01T10:07:00Z")
    elif n == 23:
        valid = stats["bounce_denominator"] == 50 and stats["bounced"] == 10 and stats["bounce_percent"] == "20.00"
    elif n == 24:
        valid = result["production_sends"] == 0 and result["transport"] == attempts[0]["transport"] == "recorder"
    elif n == 25:
        valid = ({m["schedule"]["queue"] for m in records} == {"urgent", "digest"}
                 and all(not m["attempts"] and m["checks"][0]["consent_checked"]
                         and m["status"] == "unsubscribed" for m in records))
    elif n == 26:
        valid = (stats["delivered"] == 40 and stats["cost"] ==
                 dict(spend_paise=1200, unit="delivered message", denominator=40, inr_per_delivery="0.30"))
    else:
        raise ValueError("Unknown example")
    require(valid, CHECKS[n][1])


def mutate(n, result):
    records, stats = result["messages"], result["metrics"]
    first, last = records[0], records[-1]
    attempts = first["attempts"]
    msg = attempts[0]["message"] if attempts else {}
    if n == 1:
        attempts[-1]["key"] = "35918d92-186d-4719-8ed6-7fe8b02ef4a7"
    elif n == 2:
        msg["issuer"] = "Platform"
        msg["body"] = msg["body"].replace("District Office", "Platform")
    elif n == 3:
        msg["body"] += "?session=placeholder"
    elif n == 4:
        msg["body"] = msg["body"].split(" / ")[1]
    elif n == 5:
        msg["subject"] = "T7 all lots extended"
    elif n in (6, 16, 17, 25):
        target = next((m for m in records if m["schedule"]["queue"] == "digest"), first)
        target["attempts"].append(dict(outcome="accepted", message=dict(subject="Upcoming deadline")))
        target.update(status="accepted")
    elif n == 7:
        msg["body"] = msg["body"].split("16:00")[0]
        msg["characters"] = len(msg["body"])
    elif n == 8:
        first["schedule"]["advance_rule"] = "arbitrary"
    elif n == 9:
        for m in records:
            if not m["attempts"]:
                m["attempts"].append(dict(outcome="accepted"))
                m["status"] = "accepted"
        stats.update(attempts=14, queued=0)
    elif n == 10:
        attempts.clear()
        del first["provider_id"]
        first["sent"] = True
    elif n == 11:
        first.update(status="unsubscribed")
    elif n == 12:
        first.update(status="retry", retry_at="unbounded")
    elif n == 13:
        attempts.append(dict(attempt=2, outcome="accepted"))
    elif n == 14:
        records.append(dict(first, subscriber="R2"))
        stats["delivered"] = 2
    elif n == 15:
        first.update(status="delivered", received_at="2026-03-01T10:11:00Z")
    elif n == 18:
        del last["original"]
        text = last["attempts"][0]["message"]
        text["body"] = text["body"].split("\n", 1)[1]
    elif n == 19:
        msg["body"] = "All portals down"
    elif n == 20:
        result["digest"]["closed"]["keys"].append(last["key"])
    elif n == 21:
        first.update(status="delivered")
        stats["delivered"] = 1
    elif n == 22:
        first["delay_seconds"] = 0
    elif n == 23:
        stats.update(bounce_percent="0.00", bounce_denominator="global")
    elif n == 24:
        result.update(transport="production", production_sends=1)
    elif n == 26:
        stats["cost"]["unit"] = "active user"


def prove(n):
    intent = fixture(n)
    encoded = encode(intent).encode()
    decision = replay(intent)
    validate(n, decision)
    restored = json.loads(encoded)
    for panel in (restored, reversed_input(restored)):
        require(encode(replay(panel)) == encode(decision), "Unstable replay")
    faulty = deepcopy(decision)
    mutate(n, faulty)
    expected, reason = CHECKS[n]
    try:
        validate(n, faulty)
    except ValueError as exc:
        require(str(exc) == reason, "Unrelated failure")
    else:
        raise AssertionError("Mutation escaped")
    return dict(case=f"P079.{n:02}", pocket=f"C079.{n - (n > 11):02}", fixture=intent,
                input_sha256=sha256(encoded).hexdigest(), expected=expected, decision=decision,
                result="pass", replay="pass", mutation_detected=reason)
