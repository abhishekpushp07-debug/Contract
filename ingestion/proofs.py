"""Independent route expectations and one targeted regression per saved input."""
from copy import deepcopy
from hashlib import sha256
import json

from identity.model import encode
from policy.model import require
from .fixtures import fixture
from .routing import classify, replay, validate

D = "decisions.0."
O = "observations.0."
R = D + "references.0."
EXPECTED = {
    1: {D+"name": "BOQ.xls", D+"reader": "pdf", "jobs.0.reader": "pdf"},
    2: {D+"declared_mime": "application/octet-stream", D+"kind": "pdf", O+"transfer_mime": "application/pdf"},
    3: {D+"name": "SBD.pdf", D+"kind": "ole_workbook", D+"reader": "legacy_workbook",
        D+"warnings": ["extension_mismatch", "mime_mismatch"]},
    4: {D+"kind": "spreadsheet", D+"reader": "workbook", D+"sheets": ["Price", "Schedule"],
        "jobs.0.reader": "workbook"},
    5: {D+"state": "encrypted", O+"file.member_count": 2, O+"file.members.0.state": "encrypted",
        O+"file.members.1.state": "encrypted", O+"used.expanded_bytes": 0, "jobs": []},
    6: {D+"text_pages": [2], D+"ocr_pages": [1], "jobs.0.reader": "pdf", "jobs.1.reader": "ocr",
        "jobs.1.pages": [1]},
    7: {D+"page_count": 3, D+"text_pages": [2, 3], D+"ocr_pages": [1]},
    8: {O+"status": 200, D+"bytes": 0, D+"state": "empty", D+"reader": None,
        "complete": False, "artifacts": [], "jobs": []},
    9: {D+"name": "sketch", D+"kind": "png", D+"reader": "image", D+"pixels": [2, 1]},
    10: {D+"kind": "text", R+"identifier": "DR-7", R+"label": "DR-7.dwg", R+"role": "drawing",
         R+"state": "reference_only", R+"evidence.line": 2},
    11: {D+"original_accessible": True, D+"preview_available": False, D+"kind": "dwg",
         "jobs": [], "download_allowed": False},
    12: {"limits.page_budget": 10, D+"page_count": 40,
         **{f"jobs.{i}.pages": list(range(10*i+1, 10*i+11)) for i in range(4)}},
    13: {O+"limits.depth": 2, D+"holds.0.depth": 3, D+"holds.0.action": "deferred",
         O+"file.members.0.members.0.archive_opened": False, "jobs": []},
    14: {"limits.member_bytes": 20_000_000, D+"holds.0.declared_bytes": 21_000_000,
         D+"holds.0.action": "capped", O+"file.members.0.events": ["check", "held"],
         O+"file.members.0.warnings": ["member_bytes_limit"],
         O+"limits.expanded_bytes": 4194304, O+"used.expanded_bytes": 0, "jobs": []},
    15: {"artifacts.0.display_names": ["SBD.pdf", "Budget.xlsx"], D+"reader": "workbook",
         "decisions.1.reader": "workbook", D+"sheets": ["Finance", "Annexure"]},
    16: {D+"bytes": 150, "artifacts.0.bytes": 150, O+"file.bytes": 150},
    17: {D+"text_pages": [], D+"ocr_pages": [1], "jobs.0.reader": "ocr", "jobs.0.pages": [1]},
    18: {D+"state": "uncertain", D+"reason": "uncertain_container", "jobs.0.reader": "review",
         "jobs.0.state": "queued"},
    19: {D+"detector": "A", "decisions.1.detector": "B", D+"reader": None, "decisions.1.reader": "image"},
    20: {D+"hints.0.language": "hi", D+"hints.0.evidence.line": 1, D+"hints.1.language": "en",
         D+"hints.1.evidence.line": 3},
    21: {"inventory.0.role": "sbd", R+"role": "annexure", R+"label": "Annexure C",
         R+"identifier": "C", R+"state": "reference_only"},
    22: {"jobs.0.large": True, "jobs.0.priority": "low", "jobs.0.mode": "offline",
         "jobs.0.state": "queued", "workers_started": False},
    23: {"jobs.0.name": "NIT.pdf", "jobs.0.amendment": "Revision-2", "jobs.0.priority": "high",
         "jobs.1.name": "old.dwg", "jobs.1.archived": True, "jobs.1.priority": "low"},
    24: {D+"kind": "compound", D+"state": "unsupported", D+"reason": "unsupported_native_compound"},
    25: {"artifacts.0.display_names": ["request.pdf"], D+"reader": "pdf", "jobs.0.name": "request.pdf"},
    26: {"inventory.0.state": "done", "inventory.1.state": "done", "inventory.2.state": "open",
         "jobs.0.state": "done", "jobs.1.state": "done", "jobs.2.state": "queued",
         "open_items.0.name": "Annexure-C.pdf", "complete": False},
}

# Each value substitutes the specified wrong outcome into a valid report.
FAULTS = {
    1: (D+"reader", "workbook"), 2: (D+"declared_mime", "application/pdf"),
    4: (D+"reader", "archive"),
    6: (D+"ocr_pages", [1, 2]), 7: (D+"page_count", 2),
    8: (D+"state", "complete"), 9: (D+"reader", "unsupported_missing_suffix"),
    10: (R+"state", "drawing_bytes_obtained"),
    13: (D+"holds.0.action", "traverse"), 14: (D+"holds.0.action", "accepted"),
    15: ("artifacts.0.display_names", ["Budget.xlsx"]), 16: (D+"bytes", 50),
    17: (D+"state", "missing_content"),
    21: (R+"parent_document_id", "unrelated-tender"),
    22: ("jobs.0.mode", "synchronous_listing"), 24: (D+"reason", "500"),
    26: ("complete", True),
}


def _get(data, path):
    for name in path:
        data = data[int(name)] if isinstance(data, list) else data[name]
    return data


def _facts(n, report):
    for path, value in EXPECTED[n].items():
        require(encode(_get(report, path.split("."))) == encode(value), "Unexpected " + path)
    first = report["decisions"][0]
    require(report["access"] == "private" and not any(report[k] for k in
            ("network_started", "workers_started", "fetch_allowed", "publication_allowed",
             "download_allowed", "extraction_allowed")), "Invalid access")
    if n in (10, 15, 19, 25):
        require(len(report["artifacts"]) == 1, "Wrong artifact count")
    if n in (6, 12, 17, 23, 25, 26):
        require(len(report["jobs"]) == {6: 2, 12: 4, 17: 1, 23: 2, 25: 1, 26: 3}[n], "Wrong job count")
    if n in (15, 19):
        a, b = report["decisions"]
        require(a["sha256"] == b["sha256"] and a["decision_id"] != b["decision_id"], "Wrong decision keys")
        if n == 15:
            require(a["document_id"] != b["document_id"], "Missing second reference")
    if n == 20:
        require(all(hint["evidence"]["sha256"] == first["sha256"] for hint in first["hints"]), "Unbound hint")
    if n == 21:
        child, = first["references"]
        require(child["parent_document_id"] == first["document_id"] != child["child_id"], "No parent")
    if n == 26:
        require(len(report["inventory"]) == 3 and len(report["open_items"]) == 1, "Wrong reconciliation")


def _mutate(n, report):
    if n == 3:
        report["decisions"][0].update(kind="pdf", reader="pdf", warnings=[])
        return D+"kind"
    if n == 18:
        report["decisions"][0].update(state="identified", reader="workbook", warnings=[])
        return D+"state"
    if n == 5:
        report["decisions"][0].update(state="unpacked", member_count=0)
        return D+"state"
    if n == 11:
        report["decisions"][0].update(preview_available=True, preview_mime="application/pdf")
        return D+"preview_available"
    if n == 12:
        report["jobs"] = [dict(report["jobs"][0], pages=list(range(1, 41)))]
        return "jobs"
    if n == 19:
        report["decisions"].pop(0)
        return "decisions"
    if n == 20:
        report["decisions"][0]["hints"].pop(0)
        return D+"hints"
    if n == 23:
        report["jobs"].reverse()
        return "jobs.0.job_id"
    if n == 25:
        report["artifacts"].append(deepcopy(report["artifacts"][0]))
        return "artifacts"
    path, wrong = FAULTS[n]
    *parent, name = path.split(".")
    _get(report, parent)[name] = deepcopy(wrong)
    return path


def prove(n):
    data = fixture(n)
    raw = encode(data).encode()
    report = classify(data["file"], data["manifest"])
    _facts(n, report)
    wrong = deepcopy(report)
    path = _mutate(n, wrong)
    try:
        validate(data["file"], data["manifest"], wrong)
    except ValueError as error:
        reason = str(error)
        require(reason == "Incorrect report." + path, "Unexpected mutation reason")
    else:
        raise AssertionError("Defect escaped validation")
    saved = json.loads(raw)
    require(encode(replay(saved)) == encode(report), "Different routing on replay")
    return dict(case=f"P051.{n:02}", pocket=f"C051.{n-int(n>17):02}", fixture=saved,
                input_sha256=sha256(raw).hexdigest(), expected=deepcopy(EXPECTED[n]),
                decision=report, mutation_detected=reason, result="pass", replay="pass")
