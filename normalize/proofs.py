"""Independent expected readings, controlled damage and deterministic replays."""
from base64 import b64decode, b64encode
from copy import deepcopy
from hashlib import sha256
import json

from .fixtures import fixture
from .report import normalize


_SOURCE = "src-cdd929a14f634def3f3d3ea69204ff155be456d401b0cb03661c30dfea30fdb7"


def _third(digest):
    return dict(source_key=_SOURCE, url="https://gardens.example/planting/91",
                sha256=digest, cell=dict(table="detail", row=3, column=2))


_EXPECTED = {
    1: {"fields.estimate.amount": "12345678.90", "fields.estimate.raw": "1,23,45,678.90"},
    2: {"fields.estimate.amount": "250000", "fields.estimate.unit": "lakh"},
    3: {"fields.estimate.amount": "3750000", "fields.estimate.unit": "crore"},
    4: {"fields.estimate.currency": "INR", "fields.estimate.raw": "₹575",
        "fields.reference.raw": "NIT/26-91"},
    5: {"fields.estimate.basis": "net", "fields.estimate.tax_wording": "excludes taxes"},
    6: {"fields.estimate.tax_wording": "GST inclusive", "fields.estimate.basis": "gross"},
    7: {"fields.estimate.amount": "1500000", "fields.accepted_price.amount": "1300000",
        "fields.accepted_price.label": "Awarded Value"},
    8: {"fields.estimate.minimum": "800000", "fields.estimate.maximum": "1200000",
        "fields.estimate.amount": None, "fields.estimate.state": "range"},
    9: {"fields.estimate.approximate": True, "fields.estimate.amount": "500000"},
    10: {"fields.tender_fee.amount": None, "fields.tender_fee.state": "blank",
         "fields.processing_fee.amount": "0", "fields.processing_fee.state": "zero"},
    11: {"fields.estimate.amount": "250000", "fields.estimate.raw": "Two lakh fifty thousand",
         "fields.estimate.form": "words", "fields.estimate.words_evidence":
             _third("46d634af2e77c6ae6ece17b185bfe40ff4486917871c11c0c1bc7049d3f3d926")},
    12: {"fields.estimate.figures": "30000", "fields.estimate.words": "50000",
         "fields.estimate.state": "conflict", "fields.estimate.amount": None,
         "warnings": [dict(code="conflict_amount", field="estimate")]},
    13: {"fields.bid_security.percent": "2", "fields.bid_security.of": "quoted value",
         "fields.bid_security.state": "percentage", "fields.bid_security.amount": None},
    14: {"fields.tender_fee.amount": "700", "fields.tender_fee.label": "Tender Fee",
         "fields.processing_fee.label": "Portal Processing Fee", "fields.processing_fee.amount": "300"},
    15: {"fields.emd_exemption.state": "conditional", "fields.emd_exemption.eligibility": "MSE",
         "fields.emd_exemption.condition": "Exemption applies only to qualifying MSE.",
         "fields.emd.amount": "12500", "zero_deposit": False},
    16: {"fields.turnover_threshold.comparison": "≥", "fields.turnover_threshold.amount": "20000000",
         "fields.turnover_threshold.raw": "Not less than 2 crore"},
    17: {"fields.issue_date.time.date": "2027-04-13", "fields.issue_date.time.precision": "day",
         "fields.issue_date.time.format_evidence.cell.row": 3},
    18: {"fields.issue_date.time.date": None, "fields.issue_date.time.utc": None,
         "fields.issue_date.time.reason": "ambiguous_date"},
    19: {"fields.submission_end.time.utc": "2027-04-13T11:30:00Z",
         "fields.submission_end.time.timezone": "Asia/Kolkata", "fields.submission_end.time.time": "17:00"},
    20: {"fields.bid_opening.time.precision": "day", "fields.bid_opening.time.date": "2027-04-14",
         "fields.bid_opening.time.utc": None},
    21: {"fields.work_duration.basis": "working", "fields.work_duration.quantity": 45,
         "fields.work_duration.unit": "day"},
    22: {"fields.contract_period.unit": "month", "fields.contract_period.quantity": 18},
    23: {"fields.submission_end.time.zone_evidence":
             _third("c56e19dad88ba02a3da52fb65696f48eda8e23dbbf09c2fda4b3eb635d1fd6e3"),
         "fields.portal_time_zone.raw": "IST", "fields.submission_end.time.zone_origin": "portal",
         "fields.submission_end.time.utc": "2027-04-13T10:30:00Z"},
    24: {"dictionary": "v3", "fields.estimate.amount": "376000", "fields.estimate.currency": "INR",
         "fields.estimate.unit": "lakh"},
    25: {"fields.tender_fee.raw": "1.005", "fields.tender_fee.amount": "1.005",
         "fields.tender_fee.original_decimal": "1.005", "fields.tender_fee.rounding.mode": "half_up",
         "fields.tender_fee.rounding.places": 2, "fields.tender_fee.rounding.rounded": "1.01",
         "fields.tender_fee.rounding.evidence":
             _third("f98b9f6fcd8f928afff15e61afa7d758a2d45a11767b9bb406b9190c2ec16172")},
    26: {"fields.estimate.raw": " ₹1.5 crore ", "fields.estimate.amount": "15000000",
         "fields.estimate.currency": "INR", "fields.estimate.unit": "crore",
         "fields.estimate.evidence": _third("e20d2d320d002f52145d07e4bef2022482b9ad37dece9937bb4fbf8f405abffa"),
         "fields.emd_exemption.state": "conditional", "zero_deposit": False},
}
_REMOVE = {
    1: "fields.estimate.amount", 2: "fields.estimate.amount", 3: "fields.estimate.amount",
    4: "fields.estimate.currency", 8: "fields.estimate.maximum", 9: "fields.estimate.approximate",
    12: "fields.estimate.words", 16: "fields.turnover_threshold.comparison",
    17: "fields.issue_date.time.date", 18: "fields.issue_date.time.date",
    19: "fields.submission_end.time.utc", 20: "fields.bid_opening.time.precision",
    21: "fields.work_duration.basis", 22: "fields.contract_period.unit", 24: "dictionary",
    26: "fields.estimate.unit",
}
_EMPTY = {
    5: "fields.estimate.basis", 6: "fields.estimate.tax_wording", 7: "fields.accepted_price.amount",
    13: "fields.bid_security.of", 15: "fields.emd_exemption.condition",
}
_DETACH = {
    11: "fields.estimate.words_evidence", 23: "fields.submission_end.time.zone_evidence",
    25: "fields.tender_fee.rounding.evidence",
}


def _encode(data):
    return json.dumps(data, sort_keys=True, allow_nan=False, ensure_ascii=False).encode()


def _locate(result, path):
    *parts, name = path.split(".")
    for part in parts:
        result = result[part]
    return result, name


def verify(n, result):
    checks = {"status": "parsed", "source.source_key": _SOURCE, "source.tenant": "valley",
              "fields.official_id.raw": "GP-0091", "fetch_allowed": False,
              "publication_allowed": False, **_EXPECTED[n]}
    for path, expected in checks.items():
        try:
            owner, name = _locate(result, path)
            actual = owner[name]
        except (KeyError, TypeError) as exc:
            raise AssertionError("Missing " + path) from exc
        if _encode(expected) != _encode(actual):
            raise AssertionError("Incorrect " + path)
    return deepcopy(checks)


def corrupt(n, panel, decision):
    if n == 14:
        # Feed a single combined fee back through the real detail reader.
        altered = deepcopy(panel)
        capture = altered["capture"]
        body = b64decode(capture["body_b64"])
        adjacent = b"700</td></tr><tr><th>Portal Processing Fee</th><td>300"
        if body.count(adjacent) != 1:
            raise AssertionError("Expected two fee rows")
        capture["body_b64"] = b64encode(body.replace(adjacent, b"1000")).decode()
        return normalize(altered), "Combined both fees before reading", "Incorrect fields.tender_fee.amount"
    damaged = deepcopy(decision)
    if n == 10:
        damaged["fields"]["tender_fee"]["amount"] = "0"
        return damaged, "Defaulted blank fee to zero", "Incorrect fields.tender_fee.amount"
    if n in _EMPTY:
        path = _EMPTY[n]
        owner, name = _locate(damaged, path)
        owner[name] = ""
        return damaged, "Emptied " + path, "Incorrect " + path
    path = _DETACH[n] if n in _DETACH else _REMOVE[n]
    owner, name = _locate(damaged, path)
    del owner[name]
    action = "Detached " if n in _DETACH else "Removed "
    return damaged, action + path, "Missing " + path


def prove(n):
    panel = fixture(n)
    original = _encode(panel)
    decision = normalize(panel)
    expected = verify(n, decision)
    baseline = _encode(decision)
    replay = normalize(json.loads(original))
    verify(n, replay)
    if _encode(replay) != baseline:
        raise AssertionError("Different readings on replay")
    damaged, mutation, reason = corrupt(n, panel, decision)
    if _encode(panel) != original or _encode(decision) != baseline:
        raise AssertionError("Control altered original evidence")
    try:
        verify(n, damaged)
    except AssertionError as exc:
        if str(exc) != reason:
            raise
        return dict(case=f"P038.{n:02}", pocket=f"C038.{n - int(n > 2):02}", kind="synthetic",
                    fixture=panel, input_sha256=sha256(original).hexdigest(), expected=expected,
                    decision=decision, replay="pass", mutation_detected=f"{mutation} ({reason})",
                    result="pass")
    raise AssertionError("Mutation survived")
