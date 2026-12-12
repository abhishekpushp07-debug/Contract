"""Prove replay and require the corresponding fault to violate each case."""
from copy import deepcopy
from hashlib import sha256
import json
from unittest.mock import patch

from . import history, simulate
from .expected import FACTS
from .fixtures import expand, fixture
from .trace import encode


OMIT = {1: "events.1.outcome", 2: "events.1.complete", 4: "events.1.outcome", 5: "events.1.due",
        7: "events.1.due", 10: "events.1.reinspect", 11: "events.2.admitted",
        12: "events.1.review", 13: "events.6.admitted", 16: "circuits.host.open",
        19: "events.14.circuits.host", 20: "events.2.pending.J", 24: "admitted",
        25: "metrics.amplification"}
CONTROLS = {
    3: "Forced publication of the interrupted PDF through simulate",
    6: "Scheduled the absolute wait from the later processing clock",
    8: "Detached maintenance evidence from the reported window",
    9: "Cleared the persisted unavailable state",
    14: "Forced dispatch before checking the elapsed budget",
    15: "Computed all worker retry timestamps on processing clocks",
    17: "Dispatched the blocked tenant before testing its circuit",
    18: "Duplicated the admitted recovery probe",
    21: "Detached the BOQ file from its review record",
    22: "Duplicated the retry owner's scheduled follow-up",
    23: "Emptied the retained redacted diagnostic",
    26: "Detached the predecessor and repeated the history read",
}


def _read(row, path):
    for part in path.split("."):
        row = row[int(part)] if isinstance(row, list) else row[part]
    return row


def verify(n, observed):
    for path, expected in FACTS[n].items():
        try:
            value = _read(observed, path)
        except (KeyError, IndexError, TypeError):
            raise AssertionError(f"Missing {path}") from None
        if encode(value) != encode(expected):
            raise AssertionError(f"Unexpected {path}")


def corrupt(n, panel, decision):
    bad = deepcopy(decision)
    if n in OMIT:
        path, _, key = OMIT[n].rpartition(".")
        row = _read(bad, path) if path else bad
        del row[key]
    elif n == 3:
        with patch("retry.scheduler._publishable", return_value=True):
            return simulate(panel)
    elif n in (6, 15):
        altered = deepcopy(panel)
        for step in altered["steps"]:
            if "processed_at" in step:
                step["at"] = step["processed_at"]
        return simulate(altered)
    elif n == 8:
        del bad["events"][1]["maintenance"][0]["evidence"]
    elif n == 9:
        bad["jobs"]["J"]["state"] = ""
    elif n in (14, 17):
        with patch("retry.scheduler.eligibility", return_value=None):
            try:
                return simulate(panel)
            except ValueError as error:
                # Even if an exhausted start bypasses the gate, the history read must reject it.
                if n == 14 and str(error) == "Unlinked approval":
                    return dict(rejected="unauthorized_attempt")
                raise
    elif n == 18:
        bad["admitted"].append(deepcopy(bad["admitted"][-1]))
    elif n == 21:
        del bad["events"][5]["review"]["file"]
    elif n == 22:
        bad["events"][1]["followups"] *= 2
    elif n == 23:
        bad["events"][1]["sample"]["body"] = ""
    elif n == 26:
        job = bad["jobs"]["J"]
        job["history"][-1]["previous"] = None
        try:
            history(job)
        except ValueError as error:
            if str(error) != "Missing predecessor":
                raise
        else:
            raise AssertionError("Read accepted detached history")
    else:
        raise AssertionError("Unspecified control")
    return bad


def prove(n):
    recipe = fixture(n)
    raw = encode(recipe)
    panel = expand(recipe)
    original = encode(panel)
    decision = simulate(panel)
    verify(n, decision)
    replay = simulate(expand(json.loads(raw)))
    if encode(replay) != encode(decision) or encode(panel) != original:
        raise AssertionError("Unstable retry replay")
    altered = corrupt(n, panel, decision)
    try:
        verify(n, altered)
    except AssertionError:
        reason = f"Removed {OMIT[n]}" if n in OMIT else CONTROLS[n]
    else:
        raise AssertionError("Undetected retry fault")
    return dict(kind="synthetic", case=f"P016.{n:02}", pocket=f"C016.{n - (n > 5):02}",
                fixture=recipe, input_sha256=sha256(raw).hexdigest(), decision=decision,
                expected=deepcopy(FACTS[n]), replay="pass", result="pass", mutation_detected=reason)
