"""Offline onboarding cases for source identity, tenant isolation and agency links."""

from copy import deepcopy
from hashlib import sha256
import json

from .onboarding import evaluate
from .proofs import _check, _freeze


# Independent test vectors pin the identity bytes across profile edits.
_KEYS = {
    "north": "src-" + sha256(b'["harbour","exchange","north"]').hexdigest(),
    "south": "src-" + sha256(b'["harbour","exchange","south"]').hexdigest(),
}


def fixture(number):
    if type(number) is not int or number not in (1, 2, 3):
        raise ValueError("Expected onboarding case 1, 2 or 3")
    north = dict(buyer="harbour", source_id="exchange", tenant="north",
                 selector="north-quay", url="https://harbour.example/tenders")
    south = dict(north, tenant="south", selector="south-quay")
    evidence = dict(kind="official", source="Harbour directory, north quay",
                    observed_at="2026-08-04T07:10:00Z")
    candidates = [dict(north, display_name="North quay contracts")]
    links = [dict(north, evidence=evidence)]
    if number == 2:
        candidates.append(dict(south, display_name="South quay contracts"))
        links.append(dict(south, evidence=dict(evidence, source="Harbour directory, south quay")))
    elif number == 3:
        # The first candidate copies every detail except the destination.
        candidates.insert(0, dict(candidates[0], url="https://harbour-copy.example/tenders"))
    return dict(candidates=candidates, links=links)


def _expected(number, panel):
    candidates = panel["candidates"]
    rejected = []
    if number == 3:
        rejected = [dict(candidates[0], reason="official_link_required")]
        candidates = candidates[1:]
    profiles = [dict(row, source_key=_KEYS[row["tenant"]], evidence=deepcopy(link["evidence"]),
                     mode="shadow", active=False)
                for row, link in zip(candidates, panel["links"], strict=True)]
    return dict(profiles=profiles, rejected=rejected, fetch_allowed=False, onboarded=False)


def _run(number, panel):
    frozen = _freeze(panel)
    expected = _expected(number, panel)
    decision = evaluate(panel)
    _check(decision, expected)
    if _freeze(panel) != frozen or _freeze(evaluate(json.loads(frozen))) != _freeze(decision):
        raise AssertionError("Onboarding changed its input or failed replay")
    return dict(fixture=panel, input_sha256=sha256(frozen.encode()).hexdigest(),
                expected=expected, decision=decision, replay="pass")


def _control(number, run):
    panel = deepcopy(run["fixture"])
    if number == 1:
        del panel["links"][0]["evidence"]["source"]
        try:
            evaluate(panel)
        except ValueError as exc:
            return f"Detached agency citation rejected ({exc})"
        raise AssertionError("Undetected detached agency citation")
    if number == 2:
        # Collapse the two observations into one profile before evaluation.
        first, second = panel["candidates"]
        first["display_name"] += " + " + second["display_name"]
        panel["candidates"].pop()
        link, other = panel["links"]
        link["evidence"]["source"] += " + " + other["evidence"]["source"]
        panel["links"].pop()
        mutant = evaluate(panel)
        change = "Merged tenant observations"
    else:
        mutant = deepcopy(run["decision"])
        del mutant["profiles"][0]["url"]
        change = "Removed selected URL"
    try:
        _check(mutant, run["expected"])
    except AssertionError as exc:
        return f"{change} detected ({exc})"
    raise AssertionError(f"Undetected onboarding mutation in case {number}")


def prove(number):
    panel = fixture(number)
    report = {}
    if number == 1:
        before = deepcopy(panel)
        before["candidates"][0]["display_name"] = "North quay bids"
        report["historical"] = _run(number, before)
    report.update(_run(number, panel))
    report.update(case=f"P006.{number:02}", pocket=f"C006.{number:02}", kind="synthetic",
                  mutation_detected=_control(number, report), result="pass")
    return report
