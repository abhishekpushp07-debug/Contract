"""Independent facts, deliberately broken decisions and deterministic round trips."""
from copy import deepcopy
from hashlib import sha256
import json
from unittest.mock import patch

from . import inspect, find_invitation, register
from .fixtures import fixture


_DELTA = "src-9461430d524a3a95f29f1e48e4491be9373eb7c49950ee7f8b939b008f43fb24"
_UPLAND = "src-42c8ccf38de7a6086af961b5a162a5312ec985c2d1feb51daee2737f563e98af"
_URL = "https://delta.example/notices"
_P = "profiles.0."
_I = _P + "invitations.0."
_LABEL = _I + "observations.0.fields.0."
_DETAIL = _P + "details.0.documents"
_ESTIMATE_FIELD = _I + "observations.0.fields.2"
_ESTIMATE_CELL = dict(table="register", row=2, column=3)
_ESTIMATE_REF = "c3204961461c54cbd18f8688cd8d8e762a2257f7b27ce1081fc4e6865545d325"
_ESTIMATE_SOURCE = _P + "pages.0.source."
_EXPECTED = {
    1: {_P+"production_url": _URL, _P+"evidence.kind": "official"},
    2: {"excluded": [dict(url="https://test.example/notices", status="excluded",
                         reason="nonproduction")], "profiles.#": 1, _P+"production_url": _URL},
    3: {"authorities": [[_DELTA, "07"], [_UPLAND, "07"]]},
    4: {_P+"divisions": [[_DELTA, "07", "01"], [_DELTA, "07", "02"]]},
    5: {_I+"district_role": "buyer", _I+"buyer_district": "North Coast", _I+"work_district": None},
    6: {_P+"closed_requires_partition": True, _P+"warnings.0.code": "closed_partition_missing",
        _I+"status": "active"},
    7: {_P+"identities": [[_DELTA, "0042", None], [_DELTA, "0043", None]],
        _I+"filters": ["Works", "Services"], _P+"invitations.#": 2, _I+"observations.#": 2},
    8: {_P+"pages.1.source.sha256": "d7a559bb3a5bac973ec77794bc49eb24e45593ba20acdeff23330a89f745b4ba",
        _P+"pages.0.source.sha256": "f638d733cb05b6d7c4448203c915a2d983e3c1c1691415116dbd3f6b51d7f85c",
        _P+"pages.0.page": 0, _P+"pages.0.page_basis": "printed", _P+"pages.1.page": 1, _P+"pages.1.last_page": 1,
        _I+"official_id": "0042", _P+"invitations.1.official_id": "0043"},
    9: {_I+"nit": "W-18/26", _I+"official_id": "0042"},
    10: {"sibling_nits": ["W-18/1", "W-18/2", "W-18/3"],
         _P+"identities": [[_DELTA, "0042", i] for i in ("1", "2", "3")]},
    11: {_P+"pages.1.source.sha256": "4ebc0a67b16aec6d405ef9280e8676cfe060a77f465596a24722997b7ccd1f92",
         _P+"pages.1.section": "corrigenda", _P+"amendments.0.amendment": "EXT-7",
         _P+"amendments.0.observations.0.sample": 1},
    12: {_DETAIL+".0.url": "https://delta.example/annex.pdf", _DETAIL+".#": 1,
         _DETAIL+".0.fetch_allowed": False, _P+"warnings.0.code": "document_not_authorized"},
    13: {_I+"fees": [dict(label="Tender Fee", paise=80000, currency="INR"),
                     dict(label="Processing Fee", paise=1250, currency="INR")]},
    14: {_I+"emd_exemption": "  Only with a valid cooperative certificate  ", _I+"emd.paise": 145000},
    15: {_ESTIMATE_FIELD: dict(label="Estimate (lakh)", raw="2.75", name=None, cell=_ESTIMATE_CELL),
         _I+"observations.0.sample": 0, _I+"observations.0.reference": _ESTIMATE_REF,
         _I+"estimate.sample": 0, _I+"estimate.reference": _ESTIMATE_REF,
         _I+"estimate.unit": "lakh", _I+"estimate.raw": "2.75", _I+"estimate.paise": 27500000,
         _I+"estimate.currency": "INR", _I+"estimate.label": "Estimate (lakh)",
         _I+"estimate.cell": _ESTIMATE_CELL, _I+"source_key": _DELTA,
         _ESTIMATE_SOURCE+"source_key": _DELTA, _ESTIMATE_SOURCE+"url": _URL,
         _ESTIMATE_SOURCE+"observed_at": "2026-06-07T10:00:00Z",
         _ESTIMATE_SOURCE+"sha256": "95bf60dfd9766ba475dde8437d8d04b64fd8b0e3c32dfe7ba9f062a5c7044cef",
         _ESTIMATE_SOURCE+"evidence": dict(kind="official", observed_at="2026-06-05T10:00:00Z",
                                           source="Delta procurement directory and field guide")},
    16: {_LABEL+"name": "raw_id", _LABEL+"label": "निविदा संख्या", _I+"official_id": "0042",
         _I+"title": "झील की मरम्मत", _P+"rules.bilingual": "hi-en",
         _P+"rules.evidence.kind": "official"},
    17: {_I+"deadline": "2026-08-13"},
    18: {_I+"work_city": None, _I+"office_city": "Harbour", _I+"city_role": "office"},
    19: {_I+"deliveries": [dict(index=1, town="Hillside", quantity="12"),
                           dict(index=2, town="Jetty", quantity="4")]},
    20: {_I+"manual_boundaries": [dict(field="Drawings", reason="Login required", fetch_allowed=False)]},
    21: {_P+"archive": "unverified", _P+"warnings.0.code": "archive_unavailable"},
    22: {_P+"channels": [dict(role="procurement", url=_URL),
                         dict(role="department_mirror", url="https://dept.example/notices", mirror_of=_URL)]},
    23: {"support.0.refresh_minutes": 30, "support.1.refresh_minutes": 90,
         "support.0.source_key": _DELTA, "support.1.source_key": _UPLAND,
         _P+"rules.evidence.source": "Delta procurement directory and field guide",
         "profiles.1.rules.evidence.source": "Upland procurement directory and field guide"},
    24: {_I+"predecessors": ["e7068733da061d3c99d617d0db9cf11daf59caf1f179ce5545ad3ceb37012451"],
         _I+"status": "closed", _P+"history.0.status": "active", _P+"archive": "sampled"},
    25: {_I+"deadline": "2026-08-01", _I+"lot": "1", _P+"invitations.1.lot": "2",
         _P+"invitations.1.deadline": "2026-08-08", _P+"invitations.1.original_deadline": "2026-08-01"},
    26: {"support.0.outcomes": "unavailable", "support.0.tenant": "delta"},
}


def _run(n, panel):
    report = inspect(panel)
    if n == 10:
        report["sibling_nits"] = [find_invitation(report, _DELTA, "0042", lot)["nit"]
                                  for lot in ("1", "2", "3")]
    return report


def _get(report, path):
    for key in path.split("."):
        if isinstance(report, list):
            report = len(report) if key == "#" else report[int(key)]
        else:
            report = report[key]
    return report


def _check(n, decision):
    for path, expected in _EXPECTED[n].items():
        try:
            actual = _get(decision, path)
        except (KeyError, IndexError, TypeError, ValueError):
            return path
        if type(actual) is not type(expected) or actual != expected:
            return path
    return None


def _without_lot(report, source_key, official_id, lot):
    return next(r for p in report["profiles"] for r in p["invitations"]
                if r["source_key"] == source_key and r["official_id"] == official_id)


def _damage(n, panel, baseline):
    if n == 10:
        with patch(__name__ + ".find_invitation", _without_lot):
            return _run(n, panel), "Repeated sibling package lookups without the lot key"
    if n == 23:
        support = register._support

        periods = [site["rules"]["refresh_minutes"] for site in panel["portals"]]

        def combined(profile):
            return dict(support(profile), refresh_minutes=sum(periods) // len(periods))

        with patch.object(register, "_support", combined):
            return _run(n, panel), "Replaced both independent refresh periods with their mean"
    faults = {
        2: ("_public", lambda env, url: True, "Admitted the test portal through inspect"),
        3: ("_scope_code", lambda row: [row["authority"]], "Combined state authority codes"),
        4: ("_scope_division", register._scope_code, "Combined divisions at authority level"),
        13: ("_charges", lambda cells: [dict(label="Total", paise=sum(
            register._amount(cells[field], 1) for field in ("Processing Fee", "Tender Fee")),
            currency="INR")], "Merged processing and tender fees"),
        19: ("_deliveries", lambda cells: [dict(index=1, town=cells["Town 1"]+"/"+cells["Town 2"],
             quantity=str(int(cells["Quantity 1"])+int(cells["Quantity 2"])))], "Combined both towns"),
        24: ("_predecessor_target", lambda rows, prior: None, "Reread history without its predecessor link"),
        25: ("_amendment_target", lambda items, key: next(value for k, value in items.items()
             if k[:2] == key[:2]), "Reapplied the extension using the first sibling with the same notice ID"),
    }
    if n in faults:
        name, replacement, description = faults[n]
        with patch.object(register, name, replacement):
            return _run(n, panel), description
    report = deepcopy(baseline)
    target = next(iter(_EXPECTED[n]))
    parent, _, key = target.rpartition(".")
    obj = _get(report, parent)
    if n == 15:
        del obj[int(key)]
        return report, "Detached the original labelled estimate cell while retaining its conversion"
    if n in (14, 18, 21, 26):
        obj[key] = {14: "", 18: "Harbour", 21: "sampled", 26: "supported"}[n]
        return report, ("Emptied " if n == 14 else "Defaulted ") + target
    del obj[key]
    return report, ("Detached " if n in (8, 11) else "Removed ") + target


def _encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False).encode()


def prove(n):
    panel = fixture(n)
    encoded = _encode(panel)
    decision = _run(n, panel)
    first = _encode(decision)
    if _check(n, decision) or _encode(_run(n, json.loads(encoded))) != first:
        raise AssertionError("Unstable or incorrect result")
    damaged, action = _damage(n, panel, decision)
    fact = _check(n, damaged)
    if (fact != next(iter(_EXPECTED[n])) or encoded != _encode(panel)
            or first != _encode(decision)):
        raise AssertionError("Counterexample failed to isolate the intended assertion")
    return dict(case=f"P024.{n:02}", pocket=f"C024.{max(1, n-1):02}", kind="synthetic",
                fixture=panel, expected=_EXPECTED[n], decision=decision,
                input_sha256=sha256(encoded).hexdigest(), mutation_detected=f"{action} ({fact})",
                result="pass", replay="pass")
