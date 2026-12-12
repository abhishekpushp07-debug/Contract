"""Expected facts, targeted controls and serialized replays for local examples."""
from base64 import b64decode
from copy import deepcopy
from hashlib import sha256
import json

from identity.model import encode
from policy.model import require
from .archive import directory, dispatch
from .fixtures import fixture
from .limits import Budget, Hold
from .report import inspect_document, validate

PDF_HASH = "2ae187a04e90d340841d20a6720bddceaeb2aa456c5ba906186a248861237477"
MACRO_HASH = "216a47680d6c761f1056fd4654bd2a130b752be3e8f170926fde24d2d807ca02"
FIRST = "file.members.0."
NESTED = FIRST + "members.0."
CHECKED = ["check", "eligible", "dispatch", "verified"]

EXPECTED = {
    1: {"file.kind": "pdf", "file.name": "calculation.xls", "file.warnings": ["extension_mismatch"]},
    2: {FIRST+"warnings": ["html_document", "extension_mismatch", "mime_mismatch"],
        FIRST+"declared_mime": "application/pdf", FIRST+"kind": "html", FIRST+"preview": "held"},
    3: {"file.page_count": 5, "file.pages.4.page": 5, "file.pages.4.object_id": 11},
    4: {"file.pages.0.text_layer": "image_only", "file.pages.1.text_layer": "present", "file.page_count": 2},
    5: {"file.state": "encrypted", "file.preview": "held", "file.warnings": ["encrypted_pdf"],
        "extraction_allowed": False},
    6: {FIRST+"state": "malformed", FIRST+"warnings": ["pdf_xref"], "file.state": "partial",
        "file.members.1.state": "inspected", "file.members.1.page_count": 1},
    7: {"file.preview": "held", "file.state": "oversized", "file.warnings": ["canvas_limit"],
        "limits.canvas": 1000000, "file.pages.0.width": 150000},
    8: {"file.kind": "spreadsheet", "file.archive_opened": True, "file.sheets": ["Finance"]},
    9: {"file.sheets": ["Finance", "Annexure"], "file.state": "inspected"},
    10: {"file.formulas_executed": False, "file.formula_count": 1, "file.state": "inspected"},
    11: {"file.external_refresh": False, "file.external_parts": ["xl/connections.xml"],
         "file.warnings": ["external_data_inert"], "network_started": False},
    12: {"original_sha256": MACRO_HASH, "file.sha256": MACRO_HASH, "file.macros_executed": False,
         "file.macro_parts": ["xl/vbaProject.bin"], "file.warnings": ["macros_inert"]},
    13: {"file.member_count": 3, "used.members": 3,
         **{f"file.members.{i}.kind": "pdf" for i in range(3)}},
    14: {FIRST+"decision": "reject", FIRST+"state": "rejected", FIRST+"warnings": ["unsafe_path"],
         FIRST+"events": ["check", "held"], "used.expanded_bytes": 0, "extraction_allowed": False},
    15: {"file.warnings": ["members_limit"], "file.member_count": 101, "limits.members": 100,
         "file.members": [], "used.members": 0, "used.expanded_bytes": 0},
    16: {FIRST+"events": ["check", "held"], FIRST+"warnings": ["expanded_bytes_limit"],
         FIRST+"size": 2048, "limits.expanded_bytes": 1024, "used.expanded_bytes": 0},
    17: {NESTED+"archive_opened": False, NESTED+"depth": 3, NESTED+"members": [],
         NESTED+"warnings": ["depth_limit"], "limits.depth": 2, "used.members": 2},
    18: {"file.collisions": [[1, 2]], FIRST+"path": "plan.pdf", "file.members.1.path": "PLAN.pdf",
         FIRST+"page_count": 1, "file.members.1.page_count": 2, "file.warnings": ["name_collision"]},
    19: {"file.warnings": ["invalid_offset"], "file.state": "malformed", "used.expanded_bytes": 0},
    20: {"file.state": "encrypted", FIRST+"state": "encrypted", FIRST+"warnings": ["password_protected"],
         FIRST+"events": ["check", "held"], "used.expanded_bytes": 0},
    21: {"file.kind": "dwg", "file.signature": "AC1032", "file.preview": "held",
         "file.warnings": ["no_cad_renderer"]},
    22: {"original_sha256": PDF_HASH, "file.sha256": PDF_HASH, "file.preview": "failed",
         "file.page_count": 1, "file.warnings": ["preview_byte_limit"]},
    23: {"file.state": "unsupported", "file.kind": "unknown", "file.preview": "held",
         "file.warnings.0": "unsupported_format"},
    24: {"original_sha256": PDF_HASH, "file.sha256": PDF_HASH, "file.preview": "metadata",
         "file.preview_text": "Page 1: 612 x 792 pt, present\n"},
    25: {FIRST+"events": CHECKED, FIRST+"archive_opened": True, FIRST+"depth": 2,
         FIRST+"member_count": 2, NESTED+"path": "A.pdf", FIRST+"members.1.path": "B.pdf",
         NESTED+"page_count": 1, FIRST+"members.1.page_count": 2, "failures": [], "used.members": 3},
    26: {"failures": [dict(ordinals=[1], category="encrypted", reason="encrypted_pdf"),
                      dict(ordinals=[2], category="malformed", reason="pdf_xref"),
                      dict(ordinals=[3], category="oversized", reason="canvas_limit")]},
}


def _get(obj, path):
    for key in path:
        obj = obj[int(key)] if isinstance(obj, list) else obj[key]
    return obj


def _check_facts(n, report):
    for field, expected in EXPECTED[n].items():
        require(encode(_get(report, field.split("."))) == encode(expected), "Unexpected " + field)
    require(report["transfer_reference"] and report["file"]["sha256"] == report["original_sha256"]
            and report["access"] == "private", "Unbound document")
    if n == 18:
        first, second = report["file"]["members"]
        require(first["sha256"] != second["sha256"], "Overwritten member")


def _fault(n, panel, altered):
    if n in (3, 4):
        field = "transfer_reference" if n == 3 else "file.sha256"
    elif n == 14:
        altered["file"]["members"][0]["decision"] = "allow"
        return FIRST+"decision"
    elif n in (16, 25):
        # Try the real job on these bytes with the eligibility step omitted.
        chunks = panel["transfer"]["steps"][-1]["response"]["chunks"]
        body = b"".join(b64decode(c["data_b64"]) for c in chunks)
        item, = directory(body, {}, Budget(panel.get("limits", {})))
        try:
            dispatch(body, item, {"events": ["check"]})
        except Hold as error:
            require(error.reason == "dispatch_before_eligibility", "Wrong early dispatch rejection")
        else:
            raise AssertionError("Premature expansion")
        events = altered["file"]["members"][0]["events"]
        events[0] = "dispatch"
        return FIRST+"events.0"
    elif n == 26:
        merged = altered["failures"].pop(1)
        altered["failures"][0]["ordinals"].extend(merged["ordinals"])
        return "failures"
    else:
        field = next(iter(EXPECTED[n]))
    *path, key = field.split(".")
    target = _get(altered, path)
    if n in (12, 20, 21, 22, 24):
        target[key] = ""
    else:
        del target[key]
    return field


def prove(n):
    panel = fixture(n)
    raw = encode(panel).encode()
    report = inspect_document(panel)
    _check_facts(n, report)
    bad = deepcopy(report)
    field = _fault(n, panel, bad)
    try:
        validate(panel, bad)
    except ValueError as error:
        diagnostic = str(error)
        require(diagnostic == "Incorrect report." + field, "Wrong mutation rejection")
    else:
        raise AssertionError("Undetected inspection fault")
    saved = json.loads(raw)
    second = inspect_document(saved)
    require(encode(second) == encode(report), "Unstable inspection")
    return dict(case=f"P046.{n:02}", pocket=f"C046.{n - int(n > 10):02}",
                fixture=saved, input_sha256=sha256(raw).hexdigest(), expected=deepcopy(EXPECTED[n]),
                decision=report, mutation_detected=diagnostic, result="pass", replay="pass")
