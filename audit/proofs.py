"""Check preserved input bindings and independent expected outcomes, then replay."""

from copy import deepcopy
from hashlib import sha256
import json

from . import baseline
from .fixtures import fixture


# Keep scope, citations and expected observations independent of the fixture factory.
FACTS = {
    1: [
        dict(source="river", stratum="municipality", label="Pump replacements",
             start="2026-04-01", end="2026-04-30",
             reference_citation="river bulletin ending 2026-04-30",
             collector_citation="river export ending 2026-04-30",
             reference_status="observed", reference_count=1,
             invitations=[dict(id="R7", lots=["east", "north", "west"])],
             collector_ids=["R7"], matched=["R7"], missing=[], collector_only=[]),
    ],
    2: [
        dict(source="upland", stratum="state portal", label="Works board",
             start="2026-05-01", end="2026-05-31",
             reference_citation="upland bulletin ending 2026-05-31",
             collector_citation="upland export ending 2026-05-31",
             reference_status="observed", reference_count=5,
             invitations=[dict(id=k, lots=[]) for k in ("A", "B", "C", "D", "E")],
             collector_ids=["A", "B", "D", "E"], matched=["A", "B", "D", "E"], missing=["C"],
             collector_only=[]),
        dict(source="oak", stratum="district site", label="District register",
             start="2026-05-01", end="2026-05-31",
             reference_citation="oak bulletin ending 2026-05-31",
             collector_citation="oak export ending 2026-05-31",
             reference_status="observed", reference_count=1, invitations=[dict(id="C", lots=[])],
             collector_ids=["C"], matched=["C"], missing=[], collector_only=[]),
    ],
    3: [
        dict(source="upland", stratum="state portal", label="Peak  week · road works",
             start="2026-06-08", end="2026-06-14",
             reference_citation="upland bulletin ending 2026-06-14",
             collector_citation="upland export ending 2026-06-14",
             reference_status="observed", reference_count=6,
             invitations=[dict(id=k, lots=[]) for k in ("W1", "W2", "W3", "W4", "W5", "W6")],
             collector_ids=["W1", "W3", "W4", "W5", "W6", "W8"],
             matched=["W1", "W3", "W4", "W5", "W6"], missing=["W2"], collector_only=["W8"]),
    ],
    4: [
        dict(source="river", stratum="municipality", label="Quiet month",
             start="2026-07-01", end="2026-07-31",
             reference_citation="river bulletin ending 2026-07-31",
             collector_citation="river export ending 2026-07-31",
             reference_status="confirmed_zero", reference_count=0, invitations=[],
             collector_ids=[], matched=[], missing=[], collector_only=[]),
        dict(source="river", stratum="municipality", label="Unreviewed month",
             start="2026-08-01", end="2026-08-31",
             reference_citation=None, collector_citation="river export ending 2026-08-31",
             reference_status="missing", reference_count=None, invitations=None,
             collector_ids=[], matched=None, missing=None, collector_only=None),
    ],
    5: [
        dict(source="oak", stratum="district site", label="Friday",
             start="2026-08-07", end="2026-08-07",
             reference_citation="Oak register 7–9 August", collector_citation="Oak export 7–9 August",
             reference_status="unconfirmed", reference_count=None, invitations=None,
             collector_ids=[], matched=None, missing=None, collector_only=None,
             reference_publications=[], collector_publications=[]),
        dict(source="oak", stratum="district site", label="Weekend",
             start="2026-08-08", end="2026-08-09",
             reference_citation="Oak register 7–9 August", collector_citation="Oak export 7–9 August",
             reference_status="observed", reference_count=1, invitations=[dict(id="S8", lots=[])],
             collector_ids=[], matched=[], missing=["S8"], collector_only=[],
             reference_publications=[dict(id="S8", published_at="2026-08-07T18:30:00Z")],
             collector_publications=[]),
    ],
    6: [
        dict(source="river", stratum="municipality", label="August",
             start="2026-08-01", end="2026-08-31",
             reference_citation="River register August–September", collector_citation="River export August–September",
             reference_status="observed", reference_count=1, invitations=[dict(id="M1", lots=[])],
             collector_ids=["M1"], matched=["M1"], missing=[], collector_only=[],
             reference_publications=[dict(id="M1", published_at="2026-08-31T18:29:59.999999Z")],
             collector_publications=[dict(id="M1", published_at="2026-08-31T23:59:59.999999+05:30")]),
        dict(source="river", stratum="municipality", label="September",
             start="2026-09-01", end="2026-09-30",
             reference_citation="River register August–September", collector_citation="River export August–September",
             reference_status="observed", reference_count=1, invitations=[dict(id="M2", lots=[])],
             collector_ids=["M2"], matched=["M2"], missing=[], collector_only=[],
             reference_publications=[dict(id="M2", published_at="2026-08-31T18:30:00Z")],
             collector_publications=[dict(id="M2", published_at="2026-09-01T00:00:00+05:30")]),
    ],
}


def _expected(number):
    return dict(unit="invitation", coverage="unknown", windows=deepcopy(FACTS[number]))


def _freeze(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False)


def verify(number, decision):
    expected = _expected(number)
    if _freeze(decision) != _freeze(expected):
        raise AssertionError(f"Unexpected baseline for P007.{number:02}")


def corrupt(number, decision):
    changed = deepcopy(decision)
    windows = changed["windows"]
    if number == 1:
        invitations = windows[0]["invitations"]
        invitations.append(deepcopy(invitations[0]))
    elif number == 2:
        del windows[1]
    elif number == 3:
        windows[0]["label"] = " ".join(windows[0]["label"].split())
    elif number == 4:
        del windows[0]
    elif number == 5:
        windows[1].update(reference_status="unconfirmed", reference_count=None, invitations=None,
                          reference_publications=[], matched=None, missing=None, collector_only=None)
    elif number == 6:
        windows[1]["reference_publications"][0]["published_at"] = ""
    else:
        raise ValueError("Unknown baseline case")
    return changed


CONTROLS = {
    1: "Duplicated invitation in the reference projection",
    2: "Omitted the district window from the report",
    3: "Collapsed whitespace in the busy week label",
    4: "Dropped the independently confirmed zero window",
    5: "Removed the Saturday invitation from the weekend report",
    6: "Emptied the preserved publication time at the September boundary",
}


def prove(number):
    panel = fixture(number)
    frozen = _freeze(panel)
    decision = baseline(panel)
    verify(number, decision)
    if _freeze(panel) != frozen or _freeze(baseline(json.loads(frozen))) != _freeze(decision):
        raise AssertionError("Changed input or failed baseline replay")
    mutant = corrupt(number, decision)
    try:
        verify(number, mutant)
    except AssertionError:
        detected = CONTROLS[number]
    else:
        raise AssertionError("Undetected baseline mutation")
    return dict(kind="synthetic", case=f"P007.{number:02}", pocket=f"C007.{number - (number > 3):02}",
                fixture=panel, input_sha256=sha256(frozen.encode()).hexdigest(),
                expected=_expected(number), decision=decision, replay="pass",
                mutation_detected=detected, result="pass")
