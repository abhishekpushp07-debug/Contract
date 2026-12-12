"""Deterministic checks of real local histories and deliberate faults."""
from copy import deepcopy
import json
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory

from identity.model import encode
from policy.model import require
from .fixtures import fixture
from .ledger import Ledger
from .model import digest


def _counts(audit):
    return [audit["revisions"], len(audit["deliveries"])]


def _read(ledger, target, data):
    when = data.get("effective_on", data["requests"][-1]["panel"]["as_of"][:10])
    known = data.get("known_at", data["requests"][-1]["panel"]["known_at"])
    return ledger.as_of(target, when, known)


def _crash(path, request):
    # No inherited SQLite connections. Exit without closing the child's
    # connection or running cleanup, immediately after publish commits.
    pid = os.fork()
    if not pid:
        try:
            ledger = Ledger(path)
            ledger.publish(request)
        except BaseException:
            os._exit(1)
        os._exit(73)
    require(os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1]) == 73, "Crash probe failed")


def _import(requests):
    with Ledger() as ledger:
        events = [ledger.publish(r) for r in requests]
        audits = [ledger.audit(r["scope"]) for r in requests]
    return dict(notices=len({e["scope"]["tender_id"] for e in events}),
                backfills=sum(e["suppressed"] == "silent_backfill" for e in events),
                intents=sum(len(a["deliveries"]) for a in audits),
                matching=sum(len(e["matches"]) for e in events))


def _results(data, ledger, recorded):
    action = data["action"]
    event = recorded[-1]
    target, eid = event["scope"], event["event_id"]
    result = {}
    if action == "lot":
        sibling = data["requests"][-1]["watches"][1]["scope"]
        result["sibling_deliveries"] = ledger.audit(sibling)["deliveries"]
    if action == "repeat":
        result["before"] = _counts(ledger.audit(target))
        result["resent"] = ledger.publish(data["requests"][-1])["event_id"]
    if action in ("compete", "uncertain", "remove", "audit"):
        at = data["at"]
        worker, other = data["workers"]
        for watcher in data.get("confirmed", ["ann"]):
            address = (target, eid, watcher, "inbox")
            if action == "remove":
                ledger.cancel(*address, at=at)
                result["after_cancel"] = ledger.claim(*address, at=at, worker=worker)
                continue
            lease = ledger.claim(*address, at=at, worker=worker)
            if action == "compete":
                result.update(first_lease=lease, competing=ledger.claim(*address, at=at, worker=other))
            else:
                ledger.record(*address, worker=worker, at=at, fence=lease["fence"],
                              outcome=data.get("receipt", "confirmed"))

    audit = ledger.audit(target)
    events = ledger.timeline(target)
    current = events[-1]
    deliveries = [d for d in audit["deliveries"] if d["event"] == eid]
    result.update(revision=current["revision"], prior=current["prior"], event_id=current["event_id"],
                  predecessor=current["predecessor"], correction_of=current["correction_of"],
                  material=current["material"], cosmetic=list(current["cosmetic"]),
                  events=[sorted(e["material"]) for e in events if e["source_event"] == event["source_event"]],
                  attribution=current["attribution"], effective_on=current["effective_on"],
                  first_seen=current["first_seen"], processed_at=current["processed_at"],
                  summary=current["summary"], suppressed=current["suppressed"], lot=target["lot"],
                  scope=target, document=current["material"].get("boq", {}).get("after"),
                  matching=current["matches"], deliveries=deliveries,
                  unresolved=[d["watcher"] for d in audit["unresolved"]],
                  eligible=audit["eligible"], confirmed=sum(d["state"] == "confirmed" for d in deliveries),
                  states=[d["state"] for d in deliveries], counts=_counts(audit),
                  evidence={k: c["receipt"] for k, c in current["citations"].items()
                            if c["id"] == current["source_event"]})
    if action == "correct_alert":
        result["prior_receipt"] = [v["state"] for v in audit["deliveries"]
                                   if v["event"] == current["correction_of"]]
    if action == "compete":
        result["owner"] = deliveries[0]["worker"]
    if action == "uncertain":
        result["attempt"] = deliveries[0]["attempt"]
    if action == "historical":
        read = _read(ledger, target, data)
        result.update(query_date=read["effective_on"], deadline=read["revision"]["facts"]["deadline"])
    if action == "rebuild":
        result.update(recorded_sha256=digest(recorded), rebuilt_sha256=digest(events),
                      timeline=[e["facts"]["deadline"] for e in events])
    if action == "hash":
        result.update(first_hash=audit["material_sha256"], second_hash=ledger.audit(target)["material_sha256"])
    if action == "crash":
        result["recovered"] = [d["watcher"] for d in deliveries if d["state"] == "pending"]
    return result


def exercise(data, *, fault=None):
    requests, action = data["requests"], data["action"]
    if action == "import":
        return _import(requests)
    last = requests[-1]
    target = last["scope"]
    with TemporaryDirectory() as directory:
        path = Path(directory) / "ledger.sqlite"
        with Ledger(path) as ledger:
            recorded = [ledger.publish(r) for r in requests[:-1]]
            if action == "correct_alert":
                address = target, recorded[-1]["event_id"], "ann", "inbox"
                lease = ledger.claim(*address, worker="east", at=data["at"])
                ledger.record(*address, worker="east", at=data["at"], fence=lease["fence"],
                              outcome=data["receipt"])
            if action == "rollback":
                ledger.db.execute("""CREATE TEMP TRIGGER interrupt AFTER INSERT ON outbox
                                    BEGIN SELECT RAISE(ABORT,'interrupt before commit'); END""")
                try:
                    ledger.publish(last)
                except sqlite3.IntegrityError as exc:
                    require(str(exc) == "interrupt before commit", "Wrong rollback reason")
                else:
                    raise AssertionError("Missing transaction failure")
            elif action != "crash":
                recorded.append(ledger.publish(last))
        if action == "crash":
            _crash(path, last)
        with Ledger(path) as ledger:
            if action == "rollback":
                return dict(counts=_counts(ledger.audit(target)),
                            visible=[e["id"] for e in ledger.timeline(target)])
            if action == "crash":
                recorded = ledger.timeline(target)
            if fault == "predecessor":
                _read(ledger, target, data)
                damaged = deepcopy(recorded[-1])
                del damaged["predecessor"]
                ledger.db.execute("UPDATE history SET projection=? WHERE event=?",
                                  (encode(damaged), recorded[-1]["event_id"]))
                _read(ledger, target, data)
                raise AssertionError("Broken history accepted")
            if fault == "lot":
                data = deepcopy(data)
                # The sibling lookup deliberately reuses the selected lot's key.
                data["requests"][-1]["watches"][1]["scope"] = target
            if fault == "clock":
                data = dict(data, effective_on=recorded[-1]["processed_at"][:10])
            return _results(data, ledger, recorded)


def _expected(n):
    # Independent, literal expectations for the original evidence. The first
    # key is the targeted fact where the control requests its removal.
    due = dict(before="2026-05-10T14:00", after="2026-05-17T14:00")
    return {
        1: dict(revision=5, prior=4, material=dict(deadline=due)),
        2: dict(prior=4, revision=5),
        3: dict(material=dict(deadline=due), cosmetic=["specification"]),
        4: dict(events=[["boq", "deadline"]], states=["pending"]),
        5: dict(effective_on="2026-03-12"),
        6: dict(first_seen="2026-03-14T08:00:00Z", effective_on="2026-03-12",
                processed_at="2026-03-14T09:00:00Z"),
        7: dict(summary="Submission deadline changed from 2026-05-10T14:00 to 2026-05-17T14:00."),
        8: dict(states=[], suppressed="cosmetic_only", material={}, cosmetic=["specification"]),
        9: dict(attribution="platform", material=dict(estimate=dict(before="INR 820000", after="INR 920000"))),
        10: dict(attribution="official_correction",
                 material=dict(estimate=dict(before="INR 820000", after="INR 745000"))),
        11: dict(document=dict(version="v2", url="https://board.example/east/v2.xlsx",
                               access="official_link_only")),
        12: dict(sibling_deliveries=[], lot="7", states=["pending"], matching=[dict(watcher="ann", channel="inbox")]),
        13: dict(resent="same_event", counts=[2, 1]),
        14: dict(counts=[1, 0], visible=["original"]),
        15: dict(owner="west", first_lease=dict(worker="west", fence=1, expires="2026-03-15T10:01:00Z"),
                 competing=None, states=["leased"]),
        16: dict(deliveries="single_ann_inbox", eligible=1),
        17: dict(states=["ambiguous"], unresolved=["ann"],
                 attempt=dict(outcome="ambiguous", worker="west", fence=1, at="2026-03-15T10:00:00Z")),
        18: dict(states=["suppressed"], after_cancel=None, unresolved=[]),
        19: dict(counts=[2, 1], before=[2, 1]),
        20: dict(intents=0, notices=100, backfills=100, matching=100),
        21: dict(correction_of="prior_public_event", material=dict(deadline=due),
                 prior_receipt=["confirmed"], states=["pending"]),
        22: dict(deadline="2026-05-10T14:00", query_date="2026-03-10"),
        23: dict(rebuilt_sha256="matches_recorded", timeline=["2026-05-10T14:00", "2026-05-17T14:00"]),
        24: dict(recovered=["ann"], counts=[2, 1]),
        25: dict(second_hash="matches_first"),
        26: dict(unresolved=["cyd"], eligible=3, confirmed=2)
    }[n]


def check(actual, expected):
    for name, required in expected.items():
        value = actual.get(name)
        if required == "single_ann_inbox":
            ok = len(value) == 1 and (value[0]["watcher"], value[0]["channel"]) == ("ann", "inbox")
        elif name in ("resent", "correction_of", "rebuilt_sha256", "second_hash"):
            related = {"resent": "event_id", "correction_of": "predecessor",
                       "rebuilt_sha256": "recorded_sha256", "second_hash": "first_hash"}[name]
            ok = bool(value) and value == actual[related]
        else:
            ok = value == required
        require(name in actual and ok, "Revision assertion failed for " + name)


def prove(n):
    data, expected = fixture(n), _expected(n)
    actual = exercise(data)
    check(actual, expected)
    name = next(iter(expected))
    special = {2: "predecessor", 6: "predecessor", 12: "lot", 22: "clock"}.get(n)
    reason = ("Broken revision predecessor" if special == "predecessor"
              else "Revision assertion failed for " + name)
    try:
        if special:
            bad = exercise(data, fault=special)
        else:
            bad = deepcopy(actual)
            if n in (4, 16, 26):
                bad[name].append(deepcopy(bad[name][0]))
            elif n in (19, 21):
                bad[name] = ""
            else:
                del bad[name]
        check(bad, expected)
    except ValueError as exc:
        require(str(exc) == reason, "Unexpected control error")
    else:
        raise AssertionError("Control accepted")
    replay = exercise(data)
    check(replay, expected)
    require(encode(replay) == encode(actual), "Replay mismatch")
    return dict(case=f"P040.{n:02}", pocket=f"C040.{n - int(n > 5):02}", fixture=data,
                input_sha256=digest(data), expected=expected, decision=actual,
                mutation_detected=reason, result="pass", replay="pass")
