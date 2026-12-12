"""Independent checks of the emitted operator report and deliberate single-case defects."""
from copy import deepcopy
from hashlib import sha256
import json
from unittest.mock import patch

from .diagnosis import diagnose
from .fixtures import expand, stored_fixture
from .reader import digest

_OLD = "2026-06-01 15:00 IST"
_NEW = "2026-06-03 16:00 IST"
_DELTAS = [dict(reference=f"BR-{n:03}", field="deadline", before=_OLD, after=_NEW) for n in range(1, 7)]
_DAYS = ["2026-05-04", "2026-05-05", "2026-05-06"]
_EXPECT = {
    1: {"current.source.sha256": "dd0a82b9090b1318db5950e770c7ecf060fb96d5776557cd7ce46a2fddfdac4c",
        "current.source.evidence.source": "Roads directory p. 6", "current.state": "missing_landmark"},
    2: {"current.issues.0": dict(code="missing_column", field="reference"),
        "current.columns": ["title", "deadline", "documents", "language", "status", "estimate", "emd"]},
    3: {"current.issues.0": dict(code="cardinality", field="reference", row=2, count=6)},
    4: {"current.statistics.missing_reference": dict(count=15, total=20, percent=75.0),
        "baseline.statistics.missing_reference": dict(count=0, total=20, percent=0.0),
        "current.records.0.reference": None},
    5: {"current.statistics.missing_deadline": dict(count=12, total=12, percent=100.0),
        "baseline.statistics.missing_deadline": dict(count=0, total=12, percent=0.0),
        "current.issues.0": dict(code="missing_value", field="deadline", row=2),
        "current.issues.12": dict(code="deadline_null", field="deadline", tenant="upland"),
        "current.records.0.deadline": None, "ticket.tenant": "upland"},
    6: {"current.statistics.file_links": dict(count=2, total=20, percent=10.0),
        "current.issues.0.code": "link_drop"},
    7: {"current.issues.0": dict(code="language_shift", new_labels=["fr"]),
        "baseline.statistics.language": {"hi": 3}, "current.statistics.language": {"fr": 3}},
    8: {"current.issues.3": dict(code="status_shift", new_labels=["Queued"]),
        "current.statistics.status": {"Queued": 3}},
    9: {"current.issues.0": dict(code="all_money_zero", fields=["estimate", "emd"])},
    10: {"current.state": "access_boundary", "current.statistics.rows": None},
    11: {"current.state": "maintenance", "current.http_status": 200, "current.statistics.rows": None},
    12: {"current.structure": "0fd709a93ca8b34587b67cd1496ebb92c4f30f3f8785d8b5da9f8d0391cd1bfd",
         "baseline.structure": "68995bb06d60a998299ec94f56559379b301fc4912c081a995b47006619ea415",
         "current.issues.0.code": "layout_changed"},
    13: {"current.accepted": False, "current.state": "class_mismatch",
         "current.declared": "application/pdf", "current.observed": "text/html"},
    14: {"current.accepted": False, "current.source.tenant": "upland",
         "peer.current.source.tenant": "coast", "peer.disposition": "accept", "peer.ticket": None},
    15: {"current.header_diff": [dict(column=8, before="EMD", after="Tender Fee")],
         "baseline.columns.7": "emd", "current.columns.7": "tender_fee"},
    16: {"current.issues.0": dict(code="missing_value", field="title", row=3)},
    17: {"current.source.sha256": "2aae496603c35a6f6ac789de366aa99d4d39fa61af46d328fd4aea07662a4c64",
         "current.statistics.rows": 3, "retention": "summary"},
    18: {"public.withdrawals": [], "public.suppressed": 20, "current.state": "unconfirmed_empty",
         "baseline.statistics.rows": 20},
    19: {"ticket.parser_version": "drift-register-1", "ticket.tenant": "upland",
         "ticket.source_key": "src-59a7307490598cf82480618ea3b750944779e2056a922b288ae3a9b232512f68"},
    20: {"repair.goldens.current.records": [dict(reference="BR-001", title="Bridge 1", deadline=_NEW)],
         "repair.goldens.baseline.records": [dict(reference="BR-001", title="Bridge 1", deadline=_OLD)],
         "repair.replay_passed": True},
    21: {"repair.after.current.passed": True, "repair.before.current.passed": False,
         "repair.before.baseline.passed": True, "repair.after.baseline.passed": True,
         "repair.before.current.parser": "drift-register-1", "repair.after.current.parser": "drift-register-2"},
    22: {"public.after": "R-0007", "public.before": "R-0007", "repair.shadow_changes": _DELTAS[:1]},
    23: {"repair.shadow_changes": _DELTAS, "repair.release.released": []},
    24: {"repair.release.released": ["BR-001", "BR-002", "BR-003", "BR-004", "BR-005"],
         "repair.release.held": ["BR-006"], "repair.release.reviews.5.approved": False,
         "repair.release.approval_scope.url": "https://bridge.example/upland/open"},
    25: {"repair.incident.backfill": _DAYS, "repair.incident.outstanding": _DAYS},
    26: {"repair.incident.closure_job": "held", "repair.incident.healthy": True,
         "repair.incident.closure_eligible": False, "repair.incident.outstanding": _DAYS[1:],
         "repair.incident.evidence.2026-05-04.accepted": True},
}


def _parent(report, path):
    root = report["checks"][int(path.startswith("peer."))]
    *steps, key = path.removeprefix("peer.").split(".")
    for name in steps:
        root = root[int(name) if name.isdigit() else name]
    return root, int(key) if key.isdigit() else key


def verify(n, report):
    expected = dict(_EXPECT[n], disposition="quarantine")
    for path, value in expected.items():
        try:
            parent, key = _parent(report, path)
            if digest(parent[key]) != digest(value):
                raise AssertionError(path)
        except (KeyError, IndexError, TypeError) as error:
            raise AssertionError(path) from error
    first = report["checks"][0]
    if first["public"]["last_good_sha256"] != first["baseline"]["source"]["sha256"]:
        raise AssertionError("Changed last good digest")
    if n == 17 and any(k in json.dumps(report) for k in
                       ('"records"', '"headers"', '"body_b64"', "Bridge 1", "BR-001", "/notice/")):
        raise AssertionError("Response text escaped summary policy")
    return deepcopy(expected)


def _damage(n, fixture, decision):
    panel = expand(deepcopy(fixture))
    report = deepcopy(decision)
    path = next(iter(_EXPECT[n]))
    parent, key = _parent(report, path)
    if n == 1:
        del parent[key]
        action = "Detached the source body digest"
    elif n == 2:
        parent[key] = dict(code="defaulted_column", field="reference", default="000")
        for row in report["checks"][0]["current"]["records"]:
            row["reference"] = "000"
        action = "Filled the omitted reference column with 000"
    elif n in (4, 5):
        field, default = ("reference", "000") if n == 4 else ("deadline", "2026-05-31 12:00 IST")
        records = report["checks"][0]["current"]["records"]
        for row in records:
            if row[field] is None:
                row[field] = default
        parent[key] = dict(count=0, total=len(records), percent=0.0)
        action = f"Substituted a populated {field} default and reported zero missing"
    elif n == 13:
        with patch("drift.reader.matches", return_value=True):
            report = diagnose(panel)
        if report["checks"][0]["disposition"] != "accept":
            raise AssertionError("Class control did not admit the HTML error")
        action = "Admitted an HTML error as a PDF through diagnose"
    elif n == 17:
        parent[key] = sha256(b"different page").hexdigest()
        action = "Replaced the retained digest with that of different bytes"
    elif n in (21, 22):
        parent[key] = ""
        action = "Emptied the preserved replay result" if n == 21 else "Emptied the public revision"
    elif n == 23:
        parent[key].pop()
        action = "Omitted one deadline delta"
    elif n == 24:
        reviews = panel["checks"][0]["repair"]["approvals"]["reviews"]
        ambiguous = reviews.pop()
        reviews[-1]["citation"] += " + " + ambiguous["citation"]
        reviews[-1]["approved"] = reviews[-1]["approved"] and ambiguous["approved"]
        report = diagnose(panel)
        action = "Merged the ambiguous review into the fifth clearance before release"
    elif n == 26:
        with patch("drift.repair._closure_job", return_value="dispatched"):
            report = diagnose(panel)
        action = "Forced closure dispatch with two replays outstanding"
    else:
        del parent[key]
        action = "Removed the asserted fact"
    return report, action, path


def prove(n):
    fixture = stored_fixture(n)
    pin = digest(fixture)
    decision = diagnose(expand(fixture))
    expected = verify(n, decision)
    original = digest(decision)
    second = diagnose(expand(json.loads(json.dumps(fixture, sort_keys=True))))
    if original != digest(second) or digest(fixture) != pin:
        raise AssertionError("Replay or input changed")
    altered, action, path = _damage(n, fixture, decision)
    if original != digest(decision) or digest(fixture) != pin:
        raise AssertionError("Control changed the pristine evidence")
    try:
        verify(n, altered)
    except AssertionError as error:
        if str(error) != path:
            raise AssertionError("Wrong defect detected") from error
        return dict(case=f"P030.{n:02}", pocket=f"C030.{n - (n > 22):02}", kind="synthetic",
                    result="pass", replay="pass", input_sha256=pin, fixture=fixture,
                    decision=decision, expected=expected, mutation_detected=f"{action} at {path}")
    raise AssertionError("Missed drift defect")
