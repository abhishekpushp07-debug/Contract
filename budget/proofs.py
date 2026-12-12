"""Independent observations, deliberate faults, and deterministic dispatch replays."""
from collections import Counter
from copy import deepcopy
from hashlib import sha256
import json

from .fixtures import fixture
from .model import digest, encode
from .scenarios import exercise


# Expected observations are literal, independent of accounting and fixture creation.
FACTS = {
    1: dict(sent=12, sources={"roads": 6, "port": 6}, blocked=["host_minute"] * 2),
    2: dict(transfers=["active", "active", "concurrent"]),
    3: dict(port=6, other=1, evidence=["permit-port-north"], blocked=["source_minute"]),
    4: dict(tenants={"north": 2, "south": 2}, blocked=["tenant_minute"] * 2),
    5: dict(sent=0, blocked=["bytes_day"], pending=1),
    6: dict(window=dict(utc_minute=0, duration_minutes=30, evidence="publisher-hours"),
            attempts=[[0, "maintenance"], [1800, "active"]]),
    7: dict(classes={"listing": 2, "file": 2}, blocked=["class_minute"]),
    8: dict(classes={"listing": 4, "amendment": 2}, reserved=2, blocked=["amendment_reserve"]),
    9: dict(after_idle=4, blocked=["burst", "burst"]),
    10: dict(winners=["pool-0"], participants=2, blocked=["host_minute"]),
    11: dict(balances=[1] + [0] * 8, sent=2, blocked=["host_minute"] * 7),
    12: dict(attempts=[[0, "held"], [4, "host_minute"], [5, "active"]], expired=["r0"]),
    13: dict(completed_at=3, attempts=[[0, "held"], [1, "active"], [2, "concurrent"], [3, "active"]]),
    14: dict(navigation={"visit-8": 4}, remaining=0, blocked=["host_minute"]),
    15: dict(charges=[["docs.example", 2], ["relay.example", 2], ["docs.example", 1]]),
    16: dict(attempts=[["direct", 1], ["retry", 0]], outcome="transient"),
    17: dict(actual=3_000_000, next_bytes=1_000_000, exceeded=False),
    18: dict(hosts={"docs.example": 1}, tenants=["north", "south"], blocked=["concurrent"]),
    19: dict(paths={"/list": 3, "/detail": 1}, blocked=["path_minute"], remaining=16),
    20: dict(attempts=[[0, "active"], [59, "retry_after"], [60, "active"]], resume_at=60),
    21: dict(pending=1, blocked=["host_day"], sent=1),
    22: dict(due=100, sent=50, suppressed=50, pending=50),
    23: dict(urgent=["host_minute"], sent=1),
    24: dict(workers=5, tenants={"north": 3}, blocked=["tenant_minute"] * 2),
    25: dict(oldest_us=129_600_000_000, pending=2),
    26: dict(limits=[4, 1, 4], previous=[None, 1, 2], actors=["system", "duty-lead", "system"],
             reasons=["plan", "slowdown", "expired"], attempts=[[0, "active"], [29, "host_minute"], [30, "active"]]),
}


def observe(n, panel, trace):
    attempts = [r for r in trace if r["op"] in ("admit", "reserve", "start")]
    charged = [r for r in attempts if r["state"] == "active"]
    blocked = [r["reason"] for r in attempts if r["state"] == "pending"]
    finished = [r for r in trace if r["op"] == "finish"]
    summary = trace[-1]["result"]
    pending = sum(v["count"] for v in summary["pending"].values())

    def by(field):
        return dict(Counter(r["job"][field] for r in charged))

    def offset(us):
        return (us - panel["epoch_us"]) // 1_000_000

    times = [[offset(r["at_us"]), r["reason"] or r["state"]] for r in attempts]
    if n == 1:
        return dict(sent=len(charged), sources=by("source_id"), blocked=blocked)
    if n == 2:
        return dict(transfers=[state for _, state in times])
    if n == 3:
        port = [r for r in charged if r["job"]["source_id"] == "port"]
        return dict(port=len(port), other=len(charged) - len(port),
                    evidence=sorted({r["evidence"] for r in port if "evidence" in r}), blocked=blocked)
    if n == 4:
        return dict(tenants=by("tenant"), blocked=blocked)
    if n in (5, 21):
        return dict(sent=len(charged), blocked=blocked, pending=pending)
    if n == 6:
        return dict(window=panel["plan"]["hosts"][attempts[0]["host"]]["maintenance"], attempts=times)
    if n == 7:
        return dict(classes=by("kind"), blocked=blocked)
    if n == 8:
        return dict(classes=by("kind"), reserved=attempts[4]["remaining"], blocked=blocked)
    if n == 9:
        return dict(after_idle=sum(r["at_us"] > finished[0]["at_us"] for r in charged), blocked=blocked)
    if n == 10:
        return dict(winners=[r["worker"] for r in charged], participants=len(attempts), blocked=blocked)
    if n == 11:
        return dict(balances=[r["remaining"] for r in attempts], sent=len(charged), blocked=blocked)
    if n == 12:
        return dict(attempts=times, expired=[r["id"] for r in trace if r["op"] == "expire"])
    if n == 13:
        return dict(completed_at=offset(finished[0]["at_us"]), attempts=times)
    if n == 14:
        return dict(navigation=by("navigation"), remaining=charged[-1]["remaining"], blocked=blocked)
    if n == 15:
        return dict(charges=[[r["host"], r["remaining"]] for r in charged])
    if n == 16:
        return dict(attempts=[[r["job"].get("via", "direct"), r["remaining"]] for r in charged],
                    outcome=finished[0]["outcome"])
    if n == 17:
        return dict(actual=finished[0]["actual_bytes"], exceeded=finished[0]["exceeded"],
                    next_bytes=charged[-1]["job"]["max_bytes"])
    if n == 18:
        return dict(hosts=dict(Counter(r["host"] for r in charged)),
                    tenants=[r["job"]["tenant"] for r in attempts], blocked=blocked)
    if n == 19:
        return dict(paths=dict(Counter(r["path"] for r in charged)),
                    blocked=blocked, remaining=charged[-1]["remaining"])
    if n == 20:
        return dict(attempts=times, resume_at=offset(finished[0]["cooling_until_us"]))
    if n == 22:
        return dict(due=len(attempts), sent=len(charged), suppressed=summary["suppressed"], pending=pending)
    if n == 23:
        return dict(urgent=[r["reason"] or r["state"] for r in attempts if r["job"].get("urgent")],
                    sent=len(charged))
    if n == 24:
        return dict(workers=len({r["worker"] for r in attempts}), tenants=by("tenant"), blocked=blocked)
    if n == 25:
        return dict(oldest_us=summary["pending"]["archive"]["oldest_us"], pending=pending)
    if n == 26:
        changes = trace[-2]["result"]
        return dict(limits=[r["per_minute"] for r in changes], previous=[r["previous"] for r in changes],
                    actors=[r["actor"] for r in changes], reasons=[r["reason"] for r in changes], attempts=times)
    raise ValueError("Unknown example")


_OMIT = {
    1: "sent", 7: "classes", 9: "after_idle", 11: "balances", 13: "attempts",
    15: "charges", 16: "attempts", 17: "actual", 18: "hosts", 19: "paths", 20: "attempts",
    21: "blocked", 22: "suppressed", 24: "tenants",
}


def corrupt(n, panel, trace, decision):
    if n in _OMIT:
        field = _OMIT[n]
        del decision[field]
        return f"Omitted {field} while retaining the original requests", decision
    if n in (2, 5, 6, 12, 14, 23):
        i = next(i for i, row in enumerate(trace) if row.get("state") == "pending")
        trace.insert(i, dict(trace[i], state="active", reason=None))
        return "Inserted a dispatch before the eligibility check", observe(n, panel, trace)
    if n == 3:
        for row in trace:
            if row.get("job", {}).get("source_id") == "port":
                del row["evidence"]
        return "Detached port policy evidence from its requests", observe(n, panel, trace)
    if n in (4, 8, 25):
        for step in panel["steps"]:
            if n == 4:
                step["job"]["tenant"] = "north"
            elif n == 8:
                step["job"]["kind"] = "listing"
            elif "due_us" in step["job"]:
                step["job"]["due_us"] = panel["epoch_us"] + step["at"] * 1_000_000
        message = {4: "Combined both tenants", 8: "Merged amendments into listing traffic",
                   25: "Replaced archive due time with processing time"}[n]
        return message, observe(n, panel, exercise(panel))
    if n == 10:
        decision["winners"].append(decision["winners"][0])
        return "Duplicated the successful grant", decision
    if n == 26:
        try:
            rows = exercise(panel, detach=True)
        except ValueError as exc:
            if str(exc) != "Broken limit history":
                raise
            return "Removed predecessor and rejected the historical read", dict(history="broken")
        raise AssertionError(f"Accepted a detached restore in {len(rows)} events")
    raise AssertionError("Missing control")


def verify(n, decision):
    if encode(decision) != encode(FACTS[n]):
        raise AssertionError(f"Unexpected P013.{n:02} result")


def ledger_bytes(trace):
    return "".join(encode(row) + "\n" for row in trace).encode()


def verify_trace(folder, report):
    path = folder / "dispatch-ledger.jsonl"
    if folder.is_symlink() or path.is_symlink() or not path.is_file():
        raise ValueError("Missing regular dispatch ledger")
    data = path.read_bytes()
    if sha256(data).hexdigest() != report.get("ledger_sha256"):
        raise ValueError("Dispatch ledger changed")
    trace = [json.loads(line) for line in data.splitlines()]
    n = int(report["case"][-2:])
    decision = observe(n, report["fixture"], trace)
    if encode(report["decision"]) != encode(decision):
        raise ValueError("Decision detached from dispatch ledger")
    verify(n, decision)


def prove(n):
    panel = fixture(n)
    frozen = encode(panel)
    trace = exercise(panel)
    decision = observe(n, panel, trace)
    verify(n, decision)
    data = ledger_bytes(trace)
    replay = exercise(json.loads(frozen))
    if encode(panel) != frozen or ledger_bytes(replay) != data:
        raise AssertionError("Input changed or dispatch ledger did not replay")
    verify(n, observe(n, panel, replay))
    mutation, broken = corrupt(n, json.loads(frozen), deepcopy(trace), deepcopy(decision))
    try:
        verify(n, broken)
    except AssertionError:
        detected = mutation
    else:
        raise AssertionError("Undetected budget mutation")
    report = dict(kind="synthetic", case=f"P013.{n:02}", pocket=f"C013.{n - (n > 10):02}",
                  fixture=panel, input_sha256=digest(panel), ledger_sha256=sha256(data).hexdigest(),
                  expected=deepcopy(FACTS[n]), decision=decision, replay="pass",
                  mutation_detected=detected, result="pass")
    return report, data
