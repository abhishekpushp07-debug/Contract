"""Replay one order, its dated decisions and affected histories in memory."""
from copy import deepcopy
import json

from budget.model import digest
from identity.model import MAX_INPUT, encode, key
from lots import inspect
from lots.model import bounded, code, plain
from network.rules import identifier
from policy.model import fields, require
from validators.metadata import utc
from .evidence import invitation, parent_key, read_order
from .matching import decide


def _audit(rows, candidates):
    """Compare independent reviewed assignments with distinct logged associations."""
    seen, wrong = set(), []
    for row in bounded(rows, "audit rows", 512):
        fields(row, "id recorded verified citation")
        identifier(row["id"])
        require(row["id"] not in seen, "Repeated audit case")
        seen.add(row["id"])
        plain(row["citation"])
        for target in (row["recorded"], row["verified"]):
            fields(target, "parent lot")
            require(code(target["lot"]) in candidates[target["parent"]]["lots"], "Unbound audit lot")
        if row["recorded"] != row["verified"]:
            wrong.append(row["id"])
    return dict(total=len(rows), incorrect=wrong, false_fraction=f"{len(wrong)}/{len(rows)}" if rows else None,
                evidence_sha256=digest(rows))


def _rebuild(order, candidates, notices, previous, current):
    """Restore original events before projecting the current associations."""
    def targets(links):
        return {(link["parent"], link["lot"]) for link in links}

    before, after = targets(previous), targets(current)
    affected = before ^ after
    timelines = []
    for parent in sorted({name for name, _ in affected}):
        codes = sorted(lot for name, lot in affected if name == parent)
        active = sorted(lot for name, lot in after if name == parent)
        panel = notices[parent]
        event = None
        if active and "deadline" in order:
            candidate = candidates[parent]
            change = order["deadline"]
            rows = [dict(lot=lot, citation=order["citation"], predecessor=candidate["lots"][lot]["latest"],
                         before=dict(deadline=change["before"]), after=dict(deadline=change["after"]))
                    for lot in active]
            event = dict(id=order["event_id"], scope=candidate["scope"], issued_on=order["issued_on"],
                         evidence=order["observation"]["board"]["listing"]["receipt"],
                         predecessor=panel["events"][-1]["id"], targets=active, revise=rows)
            panel = dict(panel, events=panel["events"] + [event])
        tree = inspect(panel)
        for lot in tree["lots"]:
            if lot["id"] in codes:
                milestones = [dict(event=entry["event"], issued_on=entry["issued_on"],
                                   revision_id=entry["revision_id"], deadline=entry["after"]["deadline"])
                              for entry in lot["history"] if "deadline" in entry["after"]]
                timelines.append(dict(parent=parent, portal_id=candidates[parent]["portal_id"],
                                      lot=lot["id"], lot_id=lot["lot_id"], deadline=lot["deadline"],
                                      milestones=milestones, event=event,
                                      association=order["event_id"] if lot["id"] in active else None))
    return timelines


def _resolve(amendment, inputs):
    order = read_order(amendment)
    notices, candidates = {}, {}
    for item in bounded(inputs, "candidate notices", 16):
        candidate = invitation(item)
        parent = candidate["parent"]
        require(parent not in candidates, "Repeated founding observation")
        candidates[parent] = candidate
        notices[parent] = item

    as_of = amendment["discovery"]["as_of"]
    steps = amendment.get("steps", [dict(at=as_of, rule="r5")])
    require(bounded(steps, "assessments", 16), "No assessment supplied")
    require(len(steps) * sum(len(c["lots"]) for c in order["parents"]) <= 256,
            "Too many targets across assessments")
    decisions = []
    for step in steps:
        fields(step, "at rule", "review")
        at = step["at"]
        utc(at)
        require(step["rule"] in ("r4", "r5") and at >= as_of
                and (not decisions or at > decisions[-1]["at"]), "Invalid rule or assessment time")
        available = {name: c for name, c in candidates.items() if c["available_at"] <= at}
        prior = decisions[-1] if decisions else None
        decision = decide(order, available, step, prior)
        previous = prior["links"] if prior else []
        current = decision["links"]
        decision["rebuilt"] = _rebuild(order, available, notices, previous, current)
        if current:
            action = "replace" if previous and decision["rebuilt"] else (
                "confirm" if previous else "backfill" if prior else "link")
        elif previous:
            action = "revoke" if decision["status"] == "revoked" else "hold"
        else:
            action = "hold"
        decision.update(action=action, predecessor=prior["id"] if prior else None)
        decision["id"] = key("assessment", order["id"], order["body_sha256"], decision)
        decisions.append(decision)
    final = decisions[-1]
    require(len(available) == len(candidates), "Future invitation evidence")
    return dict(order, candidates=candidates, history=decisions, status=final["status"],
                links=final["links"], warnings=final["warnings"], decided_at=final["at"],
                audit=_audit(amendment.get("audit", []), candidates),
                fetch_allowed=False, publication_allowed=False, download_allowed=False,
                coverage_certified=False)


def resolve_parent(amendment, candidates):
    """Process one discovery and a bounded array of complete invitation panels."""
    try:
        raw = encode([amendment, candidates]).encode()
        require(len(raw) <= MAX_INPUT, "Oversize evidence")
        return json.loads(encode(_resolve(*json.loads(raw))))
    except (KeyError, IndexError, TypeError, AttributeError, StopIteration, RecursionError,
            OverflowError, AssertionError, OSError) as error:
        raise ValueError("Invalid linking panel") from error


def replay(panel):
    fields(panel, "amendment candidates")
    return resolve_parent(**panel)


def validate(panel, decision):
    expected = replay(panel)
    require(isinstance(decision, dict) and expected.keys() == decision.keys(), "Changed report sections")
    for name, value in expected.items():
        require(encode(value) == encode(decision[name]), "Changed " + name)
    return True


def apply_deadline(panel):
    """Return detached invitation panels with one fully linked deadline change."""
    decision = replay(panel)
    require(decision["status"] == "linked" and "deadline" in decision,
            "Expected a supported deadline amendment")
    notices = deepcopy(panel["candidates"])
    events = {}
    for assessment in decision["history"]:
        for timeline in assessment["rebuilt"]:
            events[timeline["parent"]] = timeline["event"]
    for notice in notices:
        parent = parent_key(notice)
        if events.get(parent):
            notice["events"].append(deepcopy(events[parent]))
    return notices
