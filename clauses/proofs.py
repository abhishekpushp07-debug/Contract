"""Check the independent source facts, targeted errors and serialized replays."""
from copy import deepcopy
from hashlib import sha256
import json

from identity.model import encode
from policy.model import require
from .fixtures import fixture
from .index import extract_sections, validate

S = "sections.0."
F = S+"fields."
H = "searches.1.hits.0."
L = "sections.43.citations.0.locator."
EXPECTED = {
    1: {"sections.2.ancestry": ["3", "3.2", "3.2(a)"], "sections.1.parent": "3"},
    2: {S+"number": "4.9", "sections.1.number": "4.10"},
    3: {"sections.2.number": "5(a)(ii)", "sections.2.parent": "5(a)"},
    4: {S+"number": "1.4", S+"raw": "1.4 ‘similar works’ means stone paving.",
        "sections.1.definitions.0.label": "similar works"},
    5: {S+"references.0.label": "Schedule IV", "sections.2.number": "Schedule IV"},
    6: {S+"number": "9", S+"references.0.label": "Annexure C", "sections.2.number": "Annexure C"},
    7: {F+"experience.count": "two", F+"experience.work": "roads", F+"experience.window": "previous 5 years"},
    8: {F+"turnover.average": "average", F+"turnover.amount": "2", F+"turnover.currency": "₹",
        F+"turnover.unit": "cr", F+"turnover.window": "3 FY"},
    9: {F+"payment.role": "EMD", F+"payment.method": "NEFT", "sections.1.fields.payment.method": "RTGS"},
    10: {F+"exemption.category": "MSME", F+"exemption.role": "bid security",
         F+"exemption.condition": "conditional on valid certificate as proof"},
    11: {F+"joint_venture.partner": "lead JV partner", F+"joint_venture.operator": "≥",
         F+"joint_venture.share": "51%"},
    12: {F+"duration.basis": "continuous", F+"duration.duration": "six months"},
    13: {F+"annual_value.currency": "USD", F+"annual_value.amount": "20000"},
    14: {F+"validity.anchor": "opening", F+"validity.duration": "90 days"},
    15: {S+"alternatives.operator": "OR", S+"alternatives.routes": [
            dict(text="one work at 80%", count="one", threshold="80%"),
            dict(text="two at 50%", count="two", threshold="50%")]},
    16: {S+"modalities.0.meaning": "permission", "sections.1.modalities.0.meaning": "obligation"},
    17: {S+"negations.0.text": "not", S+"modalities.0.meaning": "prohibition",
         S+"raw": "2 subcontract experience shall not count."},
    18: {S+"excerpt": "6 All completed works are eligible, except maintenance contracts.",
         S+"qualifiers.0.text": "except"},
    19: {S+"continuation.offset": 27, S+"continuation.citation": 0,
         S+"continuation.label": "Continue reading with qualifications",
         S+"qualifiers.0.range": [21, 31]},
    20: {S+"incomplete": True, S+"warnings": ["following_page_unavailable", "missing_continuation"],
         "pages.1.indexed": False},
    21: {"scope.route.role": "sbd", S+"conflicts": ["turnover"], "sections.1.conflicts": ["turnover"],
         F+"turnover.amount": "2", "sections.1.fields.turnover.amount": "3",
         "conflicts.0.field": "turnover", "conflicts.0.value": None},
    22: {"previous.parser": "V4", "parser": "V5", S+"normalized": "4 review net worth calculations.",
         "previous."+S+"normalized": "4 review net-worth calculations."},
    23: {"searches.0.hits.0.raw": "net-worth", H+"raw": "net-worth", H+"range": [8, 17], H+"citations": [0]},
    24: {"sections.43.number": "12", L+"page": 44, L+"rectangles.0.text": "12 Submit the detailed plan.",
         L+"rectangles.0.upright": [40, 104, 208, 114]},
    25: {S+"review.history.0.previous": "JV partner", S+"review.reading": "lead JV partner",
         S+"review.history.0.reason": "The share applies to the lead member."},
    26: {F+"turnover": None, "warnings": ["unverified_turnover_estimate_excluded"]},
}


def _get(result, path):
    for field in path.split("."):
        result = result[int(field)] if isinstance(result, list) else result[field]
    return result


def _expect(n, report):
    for path, value in EXPECTED[n].items():
        require(_get(report, path) == value, "Unexpected "+path)
    sections = report["sections"]
    ids = [s["id"] for s in sections]
    if n in (1, 3):
        require(sections[2]["parent_id"] == ids[1] and sections[1]["parent_id"] == ids[0],
                "Incorrect hierarchy")
    if n == 4:
        require(sections[1]["definitions"][0]["section_id"] == ids[0], "Wrong definition")
    if n in (5, 6):
        require(sections[0]["references"][0]["section_id"] == ids[2], "Wrong attachment")
    if n == 19:
        section = sections[0]
        require(section["continuation"]["section_id"] == ids[0] and
                section["excerpt"] == section["raw"][:27], "Broken continuation")
    if n == 21:
        require(report["conflicts"][0]["evidence"] == ids and len(ids) == 2, "Missing conflicting evidence")
    if n == 23:
        left, right = report["searches"]
        require(left["hits"] == right["hits"] and left["hits"][0]["section_id"] == ids[0],
                "Search citation changed")


def _fault(n, report):
    sections = report["sections"]
    if n == 1:
        for s in sections[1:]:
            s.update(ancestry=[s["number"]], parent=None, parent_id=None)
        return "sections.1.ancestry"
    if n in (5, 6):
        sections[0]["references"][0]["section_id"] = sections[1]["id"]
        return S+"references.0.section_id"
    if n == 7:
        sections[0]["fields"]["experience"].update(work="works", window="any date")
        return F+"experience.work"
    if n == 8:
        sections[0]["fields"]["turnover"].update(average=None, window="1 FY")
        return F+"turnover.average"
    if n == 9:
        sections[0]["fields"]["payment"]["method"] = sections[1]["fields"]["payment"]["method"]
        return F+"payment.method"
    if n == 17:
        sections[0]["modalities"][0]["meaning"] = "permission"
        sections[0]["negations"] = []
        return S+"negations"
    if n == 25:
        review = sections[0]["review"]
        review.update(initial=review["reading"], history=[])
        return S+"review.initial"
    path, value = {
        2: ("sections.1.number", 4.1),
        3: ("sections.2.parent", "5(b)"),
        4: ("sections.1.definitions", []),
        10: (F+"exemption.condition", None),
        11: (F+"joint_venture.partner", "all partners jointly"),
        12: (F+"duration.basis", "aggregate"),
        13: (F+"annual_value.currency", "INR"),
        14: (F+"validity.anchor", "issuance"),
        15: (S+"alternatives.operator", "AND"),
        16: (S+"modalities.0.meaning", "obligation"),
        18: (S+"excerpt", "6 All completed works are eligible."),
        19: (S+"continuation", None),
        20: (S+"incomplete", False),
        21: ("conflicts.0.value", "₹2.5 cr"),
        22: ("previous."+S+"normalized", sections[0]["normalized"]),
        23: (H+"raw", "net worth"),
        24: (L+"page", 12),
        26: (F+"turnover", dict(currency="₹", amount="4", unit="cr")),
    }[n]
    parent, name = path.rsplit(".", 1)
    _get(report, parent)[name] = value
    return path


def prove(n):
    data = fixture(n)
    encoded = encode(data).encode()
    actual = extract_sections(data)
    _expect(n, actual)
    wrong = deepcopy(actual)
    path = _fault(n, wrong)
    try:
        validate(data, wrong)
    except ValueError as error:
        reason = str(error)
        require(reason == "Mismatch at report."+path, "Unexpected rejection "+reason)
    else:
        raise AssertionError("Missed altered clause evidence")
    saved = json.loads(encoded)
    require(encode(extract_sections(saved)) == encode(actual), "Clause replay changed")
    return dict(case=f"P057.{n:02}", pocket=f"C057.{n-int(n>9):02}", fixture=saved,
                input_sha256=sha256(encoded).hexdigest(), expected=deepcopy(EXPECTED[n]),
                decision=actual, mutation_detected=reason, result="pass", replay="pass")
