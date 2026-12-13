"""Independent measurements and specific negative controls for the PDF examples."""
from copy import deepcopy
from hashlib import sha256
import json

from identity.model import encode
from policy.model import require

from .fixtures import fixture
from .report import replay, validate

P = "pages.0."
S = P+"spans.0."
R = "locator.rectangles.0."
EXPECTED = {
    1: {"page_count": 4, "pages.1.status": "blank", "pages.3.page": 4},
    2: {"locator.page": 5, "locator.printed_label": "iii", R+"text": "Section 5"},
    3: {"locator.printed_label": "iv", "locator.label": "iv", "pages.5.spans.1.text": "iv"},
    4: {"locator.rotation": 90, R+"upright": [96, 72, 126, 82], R+"box": [72, 96, 82, 126]},
    5: {P+"crop": [24, 24, 588, 768], S+"box": [74, 622, 110, 632], S+"upright": [50, 136, 86, 146]},
    6: {S+"glyphs": "11", S+"cmap": 7, S+"text": "4", P+"search": "4"},
    7: {P+"status": "partial", P+"spans.1.text": "�", P+"warnings.0.reason": "unmapped_glyph",
        P+"warnings.0.offset": 88, P+"warnings.0.glyph": 18},
    8: {P+"paragraphs": [[1, 3], [2, 4]], P+"verbatim": "Bid\ndeadline\n\nTender\nvalue"},
    9: {P+"paragraphs": [[1], [2]], P+"search": "3. scope\n\n4. term"},
    10: {P+"spans.1.role": "invisible", P+"warnings.0.reason": "invisible_text", P+"search": "eligibility"},
    11: {**{f"pages.{i}.spans.1.role": "repeated_header" for i in range(1, 7)},
         **{f"pages.{i}.search": f"section {i+1}" for i in range(1, 7)}},
    12: {"pages.2.spans.1.text": "3/10", "pages.2.spans.1.role": "repeated_footer", "pages.2.search": "rate 3"},
    13: {P+"verbatim": "Paint and/or polish.", P+"search": "paint and/or polish."},
    14: {P+"search": "contractor", P+"verbatim": "con-\ntractor"},
    15: {P+"verbatim": "suplly", S+"text": "suplly"},
    16: {P+"search": "bid security", P+"verbatim": "bid  security", R+"text": "bid  security"},
    17: {"locator.search_range": [0, 11], R+"box": [40, 578, 82, 588],
         "locator.rectangles.1.box": [82, 578, 106, 588], "locator.rectangles.1.text": "2026"},
    18: {"pages.6.status": "blank", "pages.6.page": 7, "pages.7.page": 8, "pages.7.verbatim": "Section 8"},
    19: {P+"warnings.0.reason": "clipped_text", P+"status": "partial", S+"clipped": True, "complete": False},
    20: {P+"status": "mixed", P+"images.0.route": "ocr_review", P+"images.0.box": [60, 420, 430, 570],
         P+"verbatim": "Schedule", S+"box": [60, 648, 108, 658], P+"images.0.pixels": [37, 15]},
    21: {"page_count": 23, **{f"tasks.{i}.pages": list(range(i*5+1, min(24, i*5+6))) for i in range(5)}},
    22: {"restart.resumed_after": 4, "restart.written": [5, 6, 7], "pages.4.page": 5},
    23: {"pages.5.status": "failed", "pages.5.warnings.0.page": 6, "pages.5.warnings.0.font": "Lost",
         "pages.5.warnings.0.reason": "unreadable_font", "complete": False},
    24: {"comparison.versions": ["A", "B"], "comparison.previous.0.version": "A",
         "comparison.changes": [dict(page=1, span=1, A="sub-", B="sub")],
         "comparison.previous.0.search": "sub- mission", P+"version": "B", P+"search": "submission"},
    25: {"sample.0.page": 2, "sample.1.page": 9, "sample.0.rectangles.0.box": [44, 608, 98, 618],
         "sample.1.rectangles.0.box": [58, 573, 112, 583]},
    26: {P+"status": "complete", "pages.1.status": "failed", "complete": False},
}


def _value(report, path):
    for key in path.split("."):
        report = report[int(key)] if type(report) is list else report[key]
    return report


def _fault(n, report):
    pages = report["pages"]
    page = pages[0]
    if n == 1:
        pages.pop(1)
        return "pages"
    if n == 7:
        page["spans"][1]["text"] = ""
        page["warnings"].clear()
        return P+"warnings"
    if n == 11:
        for item in pages[1:]:
            item["search"] += " eligibility conditions"
        return "pages.1.search"
    if n == 18:
        pages.pop(6)
        pages[6]["page"] = 7
        return "pages"
    if n == 21:
        report["tasks"].pop()
        return "tasks"
    if n == 22:
        report["restart"]["written"].insert(0, 4)
        return "restart.written"
    if n == 23:
        pages[5].update(status="complete", warnings=[])
        report["complete"] = True
        return "pages.5.status"
    if n == 24:
        report["comparison"]["previous"][0] = deepcopy(page)
        return "comparison.previous.0.spans.0.search"
    if n == 25:
        for locator in report["sample"]:
            locator["rectangles"][0]["box"] = page["spans"][0]["box"]
        return "sample.0.rectangles.0.box.0"
    path, value = {
        2: ("locator.page", 3), 3: ("locator.printed_label", "4"),
        4: (R+"upright", [666.0, 72.0, 696.0, 82.0]),
        5: (S+"box", [50.0, 598.0, 86.0, 608.0]),
        6: (S+"text", "17"), 8: (P+"verbatim", "Bid\nTender\ndeadline\nvalue"),
        9: (P+"paragraphs", [[1, 2]]), 10: (P+"search", "eligibility eligibility"),
        12: ("pages.2.search", "rate 310"), 13: (P+"verbatim", "Paint and polish."),
        14: (P+"search", "tractor"), 15: (P+"verbatim", "supply"),
        16: (P+"verbatim", "bid security"), 17: ("locator.rectangles", [dict(offset=0)]),
        19: (P+"status", "complete"), 20: (P+"images.0.route", "text"), 26: ("complete", True),
    }[n]
    parent, name = path.rsplit(".", 1) if "." in path else ("", path)
    (_value(report, parent) if parent else report)[name] = value
    return path + (".0" if n in (4, 5) else "")


def prove(n):
    data = fixture(n)
    encoded = encode(data).encode()
    actual = replay(data)
    for path, value in EXPECTED[n].items():
        require(_value(actual, path) == value, "Unexpected " + path)
    require([p["page"] for p in actual["pages"]] == list(range(1, actual["page_count"]+1)),
            "Wrong physical sequence")
    if n == 21:
        require(len(actual["tasks"]) == 5, "Wrong number of tasks")
    if n == 17:
        require(len(actual["locator"]["rectangles"]) == 2, "Expected two date runs")
    if n == 25:
        require(len(actual["sample"]) == 2, "Wrong sample size")
    wrong = deepcopy(actual)
    path = _fault(n, wrong)
    try:
        validate(data, wrong)
    except ValueError as error:
        reason = str(error)
        require(reason == "Wrong report." + path, "Wrong mutation reason " + reason)
    else:
        raise AssertionError("Negative control undetected")
    saved = json.loads(encoded)
    require(encode(replay(saved)) == encode(actual), "Non-reproducible PDF reading")
    return dict(case=f"P052.{n:02}", pocket=f"C052.{n-int(n>2):02}", fixture=saved,
                input_sha256=sha256(encoded).hexdigest(), expected=deepcopy(EXPECTED[n]),
                decision=actual, mutation_detected=reason, result="pass", replay="pass")
