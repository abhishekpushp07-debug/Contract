"""Replay offline imports and check discrepancies against independent observations."""

from copy import deepcopy
from hashlib import sha256
import json

from .onboard_proofs import _KEYS, _expected as identity_expected, fixture as identity_fixture
from .proofs import _check, _freeze
from .rehearsal import evaluate
from .sample_proofs import _expected as sample_expected, fixture as sample_fixture


_BOQ = dict(reference="NIT-1", lot="L1", source_path="https://files.example/boq.pdf")
_SIBLING = dict(reference="NIT-1", lot="L2", source_path="https://files.example/boq2.pdf")
_AMENDMENT = dict(reference="NIT-1", amendment_reference="A-1")


def _clean():
    panel = sample_fixture(11)
    panel["samples"][0]["evidence"]["source"] = "North quay listing, verified zero on page 'empty'"
    routes = {row["role"]: row for row in panel["navigation"]}
    routes["detail"]["evidence"].update(source="North quay NIT-1 listing row and detail",
                                         observed_at="2026-08-05T07:00:00Z")
    routes["document"]["evidence"].update(source="North quay NIT-1 lot 1 BOQ link",
                                           observed_at="2026-08-05T07:03:00Z")
    routes["amendment"]["evidence"].update(source="North quay NIT-1 addendum A-1",
                                            observed_at="2026-08-05T07:10:00Z")
    job = dict(source_key=_KEYS["north"], adapter_version="adapter-v1",
               sample_set="north-2026-08", reviewer="auditor", empty_page="empty",
               new_reference="NIT-1", listed_at="2026-08-05T07:00:00Z", notices=["NIT-1", "NIT-2"],
               attachments=[_BOQ.copy()], amendments=[_AMENDMENT.copy()],
               evidence=dict(kind="official", source="North quay shadow import capture",
                             observed_at="2026-08-05T07:15:00Z"))
    panel["rehearsals"] = [dict(source_key=_KEYS["north"], required_files=[_BOQ.copy()], job=job)]
    return panel


def fixture(number):
    if type(number) is not int or number not in (24, 25, 26):
        raise ValueError("Expected rehearsal case 24 through 26")
    panel = _clean()
    run, = panel["rehearsals"]
    job = run["job"]
    if number == 24:
        panel["samples"][0]["notices"].extend(
            dict(reference=f"NIT-{i}", language="English") for i in range(3, 21))
        job["notices"].extend(f"NIT-{i}" for i in range(3, 20))
    elif number == 25:
        document = panel["navigation"][-1]
        panel["navigation"].append(dict(document, url=_SIBLING["source_path"],
                                        evidence=dict(document["evidence"], source="Lot 2 BOQ link")))
        run["required_files"].append(_SIBLING.copy())
        job["attachments"] = [_SIBLING.copy()]
    else:
        job["source_key"] = _KEYS["south"]
    return panel


def _run(panel, expected, discrepancy=None, counts=(2, 2)):
    frozen = _freeze(panel)
    run, = deepcopy(panel["rehearsals"])
    expected["profiles"][0]["rehearsal"] = dict(
        source_key=_KEYS["north"], adapter_version="adapter-v1",
        sample_set="north-2026-08", reviewer="auditor",
        discrepancies=[discrepancy] if discrepancy else [],
        disposition="shadow" if discrepancy else "ready_for_review", activation_allowed=False,
        notice_count=counts[0], expected_notice_count=counts[1],
        required_files=run["required_files"], job=run["job"])
    decision = evaluate(panel)
    _check(decision, expected)
    if _freeze(decision) != _freeze(expected):
        raise AssertionError("Unexpected rehearsal fields")
    replay = json.loads(frozen)
    if (_freeze(evaluate(replay)) != _freeze(decision)
            or _freeze(panel) != frozen or _freeze(replay) != frozen):
        raise AssertionError("Rehearsal changed its input or failed replay")
    return dict(kind="synthetic", fixture=panel, input_sha256=sha256(frozen.encode()).hexdigest(),
                expected=expected, decision=decision, replay="pass")


def _detect(mutant, expected, change):
    try:
        _check(mutant, expected)
    except AssertionError as exc:
        return f"{change} detected ({exc})"
    raise AssertionError(f"Undetected mutation: {change}")


def _control(number, report):
    if number == 26:
        damaged = deepcopy(report["fixture"])
        del damaged["rehearsals"][0]["job"]["evidence"]["source"]
        try:
            evaluate(damaged)
        except ValueError as exc:
            return f"Detached import citation rejected ({exc})"
        raise AssertionError("Undetected detached import citation")
    mutant = deepcopy(report["decision"])
    run = mutant["profiles"][0]["rehearsal"]
    if number == 24:
        missing = run["discrepancies"].pop()
        run["job"]["notices"].append(missing["reference"])
        run["notice_count"] += 1
        change = "Filled the missing notice from the reference set"
    else:
        issue, = run["discrepancies"]
        # A lookup by invitation alone crosses lots on the same tender.
        issue.update(next(row for row in run["job"]["attachments"]
                          if row["reference"] == issue["reference"]))
        change = "Substituted the sibling lot and BOQ path"
    return _detect(mutant, report["expected"], change)


def phase_check():
    """Replay a complete tenant beside an unreviewed tenant on the same page."""
    panel = _clean()
    expected = sample_expected(panel)
    panel["identity"] = identity_fixture(2)
    south = identity_expected(2, panel["identity"])["profiles"][1]
    listing = dict(panel["navigation"][0], tenant=south["tenant"], selector=south["selector"],
                   evidence=dict(south["evidence"], source="South quay listing"))
    panel["navigation"].append(listing)
    south.update(navigation=dict(public_path=[south["url"], listing["url"]],
                                 routes=[deepcopy(listing)], archive_limit_years=None,
                                 document_hosts=[], downloader_active=False),
                 sample_review=None, rehearsal=None)
    expected["profiles"].append(south)
    report = _run(panel, deepcopy(expected))

    controls = []
    for kind, row in (("attachment", _BOQ), ("amendment", _AMENDMENT)):
        damaged = deepcopy(panel)
        damaged["rehearsals"][0]["job"][kind + "s"].clear()
        adverse = _run(damaged, deepcopy(expected), dict(row, reason="missing_" + kind))
        changes = []
        for field, value in (("disposition", "ready_for_review"), ("activation_allowed", True)):
            forced = deepcopy(adverse["decision"])
            forced["profiles"][0]["rehearsal"][field] = value
            changes.append(_detect(forced, adverse["expected"], f"Forced {field} after failed {kind}"))
        adverse.update(mutation_detected=" / ".join(changes), result="pass")
        controls.append(adverse["mutation_detected"])
        report["failed_" + kind] = adverse
    return dict(report, mutation_detected=" / ".join(controls), result="pass")


def prove(number):
    panel = fixture(number)
    discrepancy = {
        24: dict(reason="missing_notice", reference="NIT-20"),
        25: dict(_BOQ, reason="missing_attachment"),
        26: dict(reason="identity_mismatch", field="source_key",
                 expected=_KEYS["north"], observed=_KEYS["south"]),
    }[number]
    counts = (19, 20) if number == 24 else (2, 2)
    report = _run(panel, sample_expected(panel), discrepancy, counts)
    report.update(case=f"P006.{number:02}", pocket=f"C006.{number - 1:02}",
                  mutation_detected=_control(number, report), result="pass")
    if number == 26:
        report["phase_check"] = phase_check()
    return report
