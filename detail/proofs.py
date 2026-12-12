"""Expected facts and targeted negative controls independent of the value parser."""
from base64 import b64decode, b64encode
from copy import deepcopy
from hashlib import sha256
from html import escape
import json

from .fixtures import fixture
from .report import inspect


_SOURCE = "src-5526bf68b74e84a4d247f1c8094ff9abdbde172460aa8155f72a4cec92081512"
_ROOT = "https://canals.example/delta/"
_REF = dict(source_key=_SOURCE, url=_ROOT+"detail", cell=dict(table="detail", row=3, column=2),
            sha256="68a6bac31c550394a0f4b78860166480ff8eb38c3ce33d0f02da6f5f84406e82")
_ESTIMATE = dict(source_key=_SOURCE, url=_ROOT+"detail", cell=dict(table="detail", row=7, column=2),
                 sha256="d4995d1caf30505eca3f6280893526cb9088e327b5e9d6cc753da8f6a813642d")
_NOTICE = dict(source_key=_SOURCE, url=_ROOT+"invitation.txt", page=2, line=3,
               sha256="2087f7f9f1a6769bc785630bfa14ce5308b7f7c6df6f82a3d1f077fd05495230")
_EXPECTED = {
    1: {"fields.title.value": "Gate & channel repair — Lot 2", "fields.title.raw": "Gate & channel repair — Lot 2"},
    2: {"fields.issuer_chain.organization": "Canal Board", "fields.issuer_chain.office": "Engineering Division"},
    3: {"fields.reference.value": "NIT/07/2026-27", "fields.reference.evidence": _REF},
    4: {"fields.tender_type.code": "limited", "fields.tender_type.raw": "Limited"},
    5: {"fields.category.code": "works", "fields.category.raw": "Civil Construction"},
    6: {"fields.offered_currency.code": "USD", "fields.accepted_price.currency": "USD"},
    7: {"fields.estimate.amount": 830000, "fields.accepted_price.amount": 798000},
    8: {"fields.estimate.amount": "1234567.80", "fields.estimate.currency": None},
    9: {"fields.estimate.amount": 12500000, "fields.estimate.currency": "INR",
        "fields.accepted_price.amount": 9800000, "fields.accepted_price.currency": None,
        "fields.emd.state": "blank", "fields.emd.amount": None},
    10: {"fields.tender_fee.amount": 0, "fields.tender_fee.state": "zero",
         "fields.emd.state": "zero", "fields.emd.amount": 0},
    11: {"fields.estimate.amount": None, "fields.estimate.referral": "Refer NIT",
         "fields.emd.amount": None, "fields.emd.state": "reference", "fields.emd.referral": "Refer to NIT"},
    12: {"fields.emd_exemption.value": "MSME exemption only on submission of a valid certificate."},
    13: {"fields.emd.amount": 10000, "fields.tender_fee.amount": 500},
    14: {"fields.processing_fee.amount": 200, "fields.emd.amount": 10000},
    15: {"fields.submission_mode.code": "physical", "fields.submission_mode.raw": "Offline sealed bid"},
    16: {"fields.issue_date.time.date": "2026-03-01", "fields.submission_start.time.date": "2026-03-02"},
    17: {"fields.submission_end.time.utc": "2026-03-12T09:30:00Z",
         "fields.submission_end.time.precision": "minute", "fields.submission_end.time.time": "15:00",
         "cutoff.time.utc": "2026-03-12T09:30:00Z"},
    18: {"fields.submission_end.time.time": "15:00", "fields.bid_opening.time.time": "16:30",
         "fields.bid_opening.time.date": "2026-03-12", "cutoff.time.time": "15:00"},
    19: {"fields.pre_bid.time.date": "2026-03-04", "fields.pre_bid.time.precision": "day"},
    20: {"fields.work_duration.count": 90, "fields.work_duration.unit": "calendar_day"},
    21: {"fields.contract_period.count": 18, "fields.contract_period.unit": "calendar_month",
         "fields.contract_period.raw": "18 months"},
    22: {"fields.issuer_address.label": "Inviting Authority", "fields.issuer_address.value": "Canal House, East Bank",
         "fields.work_location.value": "South lock"},
    23: {"fields.status.raw": "Technical Evaluation", "fields.status.code": "technical_evaluation"},
    24: {"fields.estimate.amount": 96500, "fields.estimate.evidence": _ESTIMATE,
         "fields.estimate.raw": "₹96,500"},
    25: {"held_for_review": ["submission_end", "submission_start"], "cutoff": None,
         "fields.submission_end.time.date": "2026-03-12", "fields.submission_start.time.date": "2026-03-13",
         "warnings": [{"code": "missing_field", "field": "emd"},
                      {"code": "end_before_start", "fields": ["submission_start", "submission_end"]}]},
    26: {"cutoff.evidence": _NOTICE, "cutoff.time.time": "17:00", "cutoff.time.precision": "minute",
         "cutoff.time.utc": "2026-03-12T11:30:00Z", "notice.evidence": _NOTICE,
         "fields.submission_end.time.precision": "day", "fields.submission_end.time.utc": None},
}


def _encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False).encode()


def _owner(record, path):
    *parents, name = path.split(".")
    for part in parents:
        record = record[part]
    return record, name


def verify(n, report):
    expected = {"status": "parsed", "source.source_key": _SOURCE, "fields.official_id.value": "CNL-007",
                "fetch_allowed": False, "publication_allowed": False, **_EXPECTED[n]}
    for path, value in expected.items():
        try:
            parent, field = _owner(report, path)
            actual = parent[field]
        except (KeyError, TypeError) as error:
            raise AssertionError("Missing " + path) from error
        if _encode(actual) != _encode(value):
            raise AssertionError("Incorrect " + path)
    return deepcopy(expected)


_EMPTY = {1: "fields.title.value", 5: "fields.category.raw", 12: "fields.emd_exemption.value",
          21: "fields.contract_period.unit", 22: "fields.issuer_address.label", 23: "fields.status.raw"}
_DETACH = {3: "fields.reference.evidence", 24: "fields.estimate.evidence", 26: "cutoff.evidence"}
_REMOVE = {
    2: "fields.issuer_chain.office", 4: "fields.tender_type.code", 6: "fields.offered_currency.code",
    8: "fields.estimate.amount", 9: "fields.estimate.amount", 10: "fields.tender_fee.amount",
    14: "fields.processing_fee.amount", 15: "fields.submission_mode.code", 19: "fields.pre_bid.time.date",
    20: "fields.work_duration.count", 25: "held_for_review",
}
_MERGE = {
    7: ("estimate", "accepted_price", "fields.estimate.amount"),
    13: ("emd", "tender_fee", "fields.emd.amount"),
    16: ("issue_date", "submission_start", "fields.issue_date.time.date"),
    18: ("submission_end", "bid_opening", "fields.submission_end.time.time"),
}


def _merged(panel, first, second):
    """Coalesce adjacent detail rows in a private copy, then parse the damaged table."""
    changed = deepcopy(panel)
    capture = changed["capture"]
    html = b64decode(capture["body_b64"]).decode()
    separator = "</td></tr><tr><th>" + escape(second["label"]) + "</th><td>"
    old = escape(first["raw"]) + separator + escape(second["raw"])
    if html.count(old) != 1:
        raise AssertionError("Control expected adjacent source rows")
    new = escape(first["raw"] + " / " + second["raw"])
    capture["body_b64"] = b64encode(html.replace(old, new).encode()).decode()
    return inspect(changed)


def corrupt(n, panel, report):
    if n in _MERGE:
        a, b, path = _MERGE[n]
        mutant = _merged(panel, report["fields"][a], report["fields"][b])
        return mutant, f"Merged {a} and {b} before parsing", "Incorrect " + path
    mutant = deepcopy(report)
    if n in _EMPTY:
        path = _EMPTY[n]
        owner, key = _owner(mutant, path)
        owner[key] = ""
        return mutant, "Emptied " + path, "Incorrect " + path
    if n in _DETACH or n in _REMOVE:
        path = (_DETACH if n in _DETACH else _REMOVE)[n]
        owner, key = _owner(mutant, path)
        del owner[key]
        action = "Detached " if n in _DETACH else "Removed "
        return mutant, action + path, "Missing " + path
    if n == 11:
        mutant["fields"]["estimate"]["amount"] = 0
        return mutant, "Replaced the NIT referral amount with zero", "Incorrect fields.estimate.amount"
    if n == 17:
        mutant["fields"]["submission_end"]["time"]["utc"] = panel["capture"]["processed_at"]
        return mutant, "Substituted processing time for deadline", "Incorrect fields.submission_end.time.utc"
    raise AssertionError("No mutation for example")


def prove(n):
    panel = fixture(n)
    original = _encode(panel)
    report = inspect(panel)
    expected = verify(n, report)
    saved = _encode(report)
    repeated = inspect(json.loads(original))
    verify(n, repeated)
    if _encode(repeated) != saved:
        raise AssertionError("Unstable detail replay")
    mutant, action, reason = corrupt(n, panel, report)
    if _encode(panel) != original or _encode(report) != saved:
        raise AssertionError("Baseline changed")
    try:
        verify(n, mutant)
    except AssertionError as error:
        if str(error) != reason:
            raise
        return dict(case=f"P029.{n:02}", pocket=f"C029.{n - (n > 8):02}", kind="synthetic",
                    fixture=panel, input_sha256=sha256(original).hexdigest(), expected=expected,
                    decision=report, replay="pass", mutation_detected=action + " (" + reason + ")",
                    result="pass")
    raise AssertionError("Undetected mutation")
