"""Replay a cited sample review and challenge the specific observation under test."""

from copy import deepcopy
from hashlib import sha256
import json

from .navigation_proofs import _expected as navigation_expected, fixture as navigation_fixture
from .proofs import _check, _freeze
from .samples import evaluate, sanitize


def fixture(number):
    if type(number) is not int or number not in range(11, 24):
        raise ValueError("Expected sample case 11 through 23")
    panel = navigation_fixture(10)
    profile, = navigation_expected(panel)["profiles"]

    def citation(source):
        return dict(profile["evidence"], source=source)

    def stamp(seconds):
        return f"2026-08-04T07:{seconds // 60:02}:{seconds % 60:02}Z"

    # The processor sees only six requests per minute, even during a burst.
    rate = 10 if number == 20 else 6
    requests = [dict(publisher_at=stamp(i * (60 // rate)), processed_at=stamp(10 * i + 1))
                for i in range(rate)]
    panel["samples"] = [dict(
        source_key=profile["source_key"], selector=profile["selector"],
        listing_url="https://harbour.example/list", adapter_version="adapter-v1",
        sample_set="north-2026-08", operator="collector", reviewer="auditor",
        approved=True, evidence=citation("North quay notice review"),
        notices=[dict(reference="NIT-1", language="English"),
                 dict(reference="NIT-2", language="Hindi")],
        closing="2026-09-15", display_total="about 100", default_status="open",
        separate_statuses=["canceled"], login_required=["drawings"],
        cadence=dict(minutes=15, evidence=citation("North quay update bulletin")),
        budget=dict(per_minute=6, evidence=citation("Harbour access policy"), requests=requests),
        pages=[dict(id="empty", success=True, count=0), dict(id="failure", success=False, count=None)],
        contact=dict(url="https://harbour.example/help", evidence=citation("Harbour help directory")),
        capture=dict(session_token_removed=True) if number == 23 else {})]
    return panel


def _expected(panel, number=11):
    expected = navigation_expected(panel)
    profile, = expected["profiles"]
    sample, = deepcopy(panel["samples"])
    profile["sample_review"] = dict(
        source_key=profile["source_key"], adapter_version="adapter-v1",
        sample_set=sample["sample_set"], operator=sample["operator"], reviewer=sample["reviewer"],
        approved=True, evidence=sample["evidence"],
        languages=["English", "Hindi"], notices=sample["notices"],
        closing=dict(value="2026-09-15", precision="day"), timezone=None,
        total=dict(value=100, precision="approximate", exact_coverage=False),
        default_status="open", status_partitions=["open", "canceled"],
        emd=dict(value=None, reason="unavailable"),
        boundaries=[dict(resource="drawings", reason="login_required", public_flow="stop")],
        cadence=dict(minutes=15, evidence=sample["cadence"]["evidence"]),
        budget=dict(per_minute=6, evidence=sample["budget"]["evidence"], clock="publisher_at",
                    accepted=number != 20, peak_per_minute=10 if number == 20 else 6),
        pages=[dict(id="empty", count=0, outcome="zero"), dict(id="failure", count=None, outcome="failure")],
        contact=dict(url="https://harbour.example/help", evidence=sample["contact"]["evidence"], verified=True),
        capture=dict(session_token_removed=number == 23), ready=number != 20)
    return expected


def _redaction_run(panel):
    # Expand the safe replay descriptor in memory. Never retain or log the marker.
    raw = deepcopy(panel)
    sample, = raw["samples"]
    marker = sha256(("capture:" + sample["sample_set"]).encode()).hexdigest()
    sample["capture"] = dict(session_token=marker)
    before = _freeze(raw)
    safe = sanitize(raw)
    decision = evaluate(raw)
    if _freeze(raw) != before or _freeze(safe) != _freeze(panel) or marker in _freeze(decision):
        raise AssertionError("Capture redaction failed")
    return decision


def _control(number, panel, decision, expected):
    if number in (19, 20, 21, 22):
        damaged = deepcopy(panel)
        sample, = damaged["samples"]
        if number in (19, 22):
            field = "cadence" if number == 19 else "contact"
            del sample[field]["evidence"]["source"]
            try:
                evaluate(damaged)
            except ValueError as exc:
                return f"Detached {field} citation rejected ({exc})"
            raise AssertionError(f"Undetected detached {field} citation")
        if number == 20:
            for request in sample["budget"]["requests"]:
                request["publisher_at"] = request["processed_at"]
            change = "Substituted processing clock for publisher clock"
        else:
            pages = sample["pages"]
            pages[0]["id"] += " + " + pages.pop()["id"]
            change = "Merged failed and empty pages"
        mutant = evaluate(damaged)
    else:
        mutant = deepcopy(decision)
        review = mutant["profiles"][0]["sample_review"]
        change = "Removed observation"
        if number == 11:
            review["languages"].remove("Hindi")
        elif number == 12:
            del review["closing"]["precision"]
        elif number == 13:
            review["timezone"] = "Asia/Kolkata"
            change = "Assumed display timezone"
        elif number == 14:
            del review["total"]["exact_coverage"]
        elif number == 15:
            del review["default_status"]
        elif number == 16:
            review["status_partitions"].remove("canceled")
        elif number == 17:
            review["emd"]["value"] = 0
            change = "Assumed zero EMD"
        elif number == 18:
            del review["boundaries"][0]["public_flow"]
        else:
            del review["capture"]["session_token_removed"]
    try:
        _check(mutant, expected)
    except AssertionError as exc:
        return f"{change} detected ({exc})"
    raise AssertionError(f"Undetected sample mutation in case {number}")


def prove(number):
    panel = fixture(number)
    frozen = _freeze(panel)
    expected = _expected(panel, number)
    decision = _redaction_run(panel) if number == 23 else evaluate(panel)
    _check(decision, expected)
    if _freeze(decision) != _freeze(expected):
        raise AssertionError("Unexpected sample fields")
    replay = json.loads(frozen)
    if (_freeze(evaluate(replay)) != _freeze(decision)
            or _freeze(panel) != frozen or _freeze(replay) != frozen):
        raise AssertionError("Sample review changed its input or failed replay")
    pocket = number if number <= 12 else number - 1
    return dict(case=f"P006.{number:02}", pocket=f"C006.{pocket:02}", kind="synthetic",
                fixture=panel, input_sha256=sha256(frozen.encode()).hexdigest(),
                expected=expected, decision=decision, replay="pass",
                mutation_detected=_control(number, panel, decision, expected), result="pass")
