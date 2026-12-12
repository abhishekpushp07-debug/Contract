"""Replay public examples, rejecting specific distortions of each decision."""

from copy import deepcopy
from hashlib import sha256
import json

from . import triage
from .expected import expected
from .fixtures import fixture


# Preserve the input and remove only the named result, unless an explicit
# substitution, duplication or pre-computation merge is required.
REMOVALS = {
    2: ("sources", 0, "roles", "maintainer"),
    3: ("incidents", 0, "observations", 0, "source"),
    4: ("incidents", 0, "alerts", 0, "recipient"),
    5: ("sources", 0, "help", "revised_on"),
    7: ("sources", 0, "channels", "discovery", "status"),
    8: ("sources", 0, "channels", "amendment", "status"),
    9: ("sources", 0, "channels", "document", "status"),
    12: ("sources", 0, "channels", "document", "suppressed_until"),
    13: ("incidents", 0, "urgency"),
    15: ("incidents", 0, "status"),
    16: ("incidents", 0, "retrieval_blocked"),
    17: ("incidents", 0, "sources", 4),
    18: ("sources", 0, "channels", "document", "intermittent"),
    20: ("incidents", 0, "evidence", "citation"),
    21: ("incidents", 0, "observations", 0, "revision"),
    22: ("incidents", 0, "status"),
    24: ("incidents", 1, "recurrence"),
    25: ("sources", 0, "handover", "pager", "reached"),
    26: ("sources", 0, "handover", "status"),
}
CONTROLS = {
    **{n: "Removed " + ".".join(map(str, path)) for n, path in REMOVALS.items()},
    1: "Assigned a default steward without evidence",
    6: "Combined the timeout and mapping failure by record before triage",
    10: "Displayed processing time as last success",
    11: "Cleared the idle state of a successful empty poll",
    14: "Duplicated the first worker observation",
    19: "Duplicated the coordinated retry assignment and its request references",
    23: "Substituted processing time for acknowledgement time",
}


def _freeze(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False)


def verify(n, decision):
    if _freeze(decision) != _freeze(expected(n)):
        raise AssertionError(f"Unexpected incident projection for P009.{n:02}")


def corrupt(n, decision, panel):
    if n == 6:
        changed = deepcopy(panel)
        channel = changed["sources"][0]["channels"]["document"]
        # A faulty deduplicator keeps just the final observation of each record.
        rows = channel["observations"]
        channel["observations"] = list({row.get("record", row["id"]): row for row in rows}.values())
        return triage(changed)
    damaged = deepcopy(decision)
    if n in REMOVALS:
        path = REMOVALS[n]
        node = damaged
        for component in path[:-1]:
            node = node[component]
        del node[path[-1]]
    elif n == 1:
        damaged["sources"][0]["roles"]["steward"] = "default"
    elif n == 10:
        damaged["sources"][0]["channels"]["discovery"]["last_success_at"] = panel["as_of"]
    elif n == 11:
        damaged["sources"][0]["channels"]["discovery"]["status"] = ""
    elif n in (14, 19):
        records = damaged["incidents"][0]["observations" if n == 14 else "retries"]
        records.append(deepcopy(records[0]))
    elif n == 23:
        damaged["incidents"][0]["timeline"][1]["at"] = panel["as_of"]
    else:
        raise ValueError("Unknown triage check")
    return damaged


def _reject(n, mutant):
    try:
        verify(n, mutant)
    except AssertionError:
        return
    raise AssertionError("Undetected incident mutation")


def phase_check(decision):
    verify(9, decision)
    changed = deepcopy(decision)
    health = changed["sources"][0]["channels"]
    # Exercise the false all-clear caused by the later listing success.
    health["document"] = deepcopy(health["discovery"])
    changed["incidents"].clear()
    _reject(9, changed)
    return dict(result="pass", mutation_detected="Cleared the document outage on listing success")


def prove(n):
    panel = fixture(n)
    frozen = _freeze(panel)
    decision = triage(panel)
    verify(n, decision)
    if frozen != _freeze(panel) or _freeze(triage(json.loads(frozen))) != _freeze(decision):
        raise AssertionError("Changed input or failed incident replay")
    _reject(n, corrupt(n, decision, panel))
    report = dict(kind="synthetic", case=f"P009.{n:02}", pocket=f"C009.{n - (n > 11):02}",
                  fixture=panel, input_sha256=sha256(frozen.encode()).hexdigest(),
                  expected=expected(n), decision=decision, replay="pass",
                  mutation_detected=CONTROLS[n], result="pass")
    if n == 9:
        report["phase_check"] = phase_check(decision)
    return report
