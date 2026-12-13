"""Regression facts and the precise counterclaim each synthetic audit must reject."""
from copy import deepcopy
import json

from budget.model import digest, encode
from policy.model import require
from .examples import fixture
from .report import replay, validate

P = "packets.0."
F = P + "files.0."
G = P + "files.2."
B = "roles.BOQ."
AT = "2026-01-25T07:00:00Z"
H = "d57e37ad7b4554afd572b24a31324b0840c752892e38e31f82574d52a1aa531b"
J = "4e81de062db0fd7812e4a403ead5c7842c01b492a9a9a5330e1cec85a8ff1ae9"
BASIS = "current public files or indexed members via checked issuer link or reviewed copy"

EXPECTED = {
    1: {P+"origin": "manual", "files.expected": 3, "files.present": 2, F+"role": "NIT",
        P+"files.1.role": "SBD", G+"role": "BOQ"},
    2: {P+"manifest.kind": "screenshot", P+"manifest.reference": "screen-R01",
        P+"manifest.observed_at": "2026-01-25T05:00:00Z", P+"tender_id": "R01", "scope.tenant": "demo",
        P+"manifest.sha256": "df0196e3959157d7c1d55d1e100579aba761f3b4d5affa21a14f0141c4380ecc"},
    3: {"files.expected": 2, "files.gated": 1, P+"total": 3, P+"public_complete": True, P+"complete": False},
    4: {G+"access": "gated", G+"gate": "login", G+"id": "SK4", G+"present": False, G+"reasons": ["gated_access"]},
    5: {F+"basis": "source", F+"source.available": True, F+"mirror_review": None,
        F+"copy.available": False, "files.authorized_copies": 0},
    6: {F+"label": "Notice Inviting Tender", F+"role": "NIT", F+"source.kind": "pdf"},
    7: {F+"label": "Standard bid contract booklet", F+"role": "SBD", F+"source.kind": "pdf"},
    8: {F+"label": "Priced schedule", F+"role": "BOQ", F+"source.kind": "workbook"},
    9: {F+"members.0.role": "DRAWING", F+"members.1.role": "ANNEXURE", F+"members.0.parent": "Bundle",
        F+"members.1.parent": "Bundle", F+"members.0.id": "R2", F+"members.1.id": "F", "members.present": 2},
    10: {F+"version": "V2", F+"replaces": "V1", P+"excluded.0.version": "V1",
         P+"excluded.0.reason": "replaced", P+"excluded.0.observed": True, "files.expected": 1},
    11: {F+"declared_bytes": 8192, F+"copy.bytes": 8000, F+"reasons": ["length_mismatch"],
         F+"copy.available": False},
    12: {F+"declared_sha256": H, F+"copy.sha256": J, F+"reasons": ["hash_mismatch_investigate"],
         F+"copy.available": False},
    13: {F+"name": "Accounting.zip", F+"source.kind": "html", F+"reasons.1": "format_mismatch",
         F+"present": False},
    14: {F+"source.checked_at": AT, F+"source.status": 404, F+"source.available": False,
         F+"reasons": ["link_failed"]},
    15: {F+"copy.available": False, F+"mirror_review.until": AT, F+"reasons": ["mirror_not_current"],
         P+"files.1.copy.available": True, "files.authorized_copies": 1},
    16: {F+"source.status": 200, F+"source.kind": "html", F+"reasons.0": "non_document_response",
         F+"present": False, P+"complete": False},
    17: {"packs.complete": 1, "packs.expected": 2, P+"counts.present": 4, "packets.1.counts.present": 3,
         "files.present": 7, "files.expected": 8},
    18: {B+"numerator": 7, B+"denominator": 10, B+"packets_with_all": 7, B+"eligible_packets": 10,
         "files.present": 17, "files.expected": 20},
    19: {"critical_gaps.0.role": "BOQ", "critical_gaps.0.reasons": ["missing_current"],
         "files.present": 9, "files.expected": 10, P+"complete": False, "packs.complete": 0},
    20: {F+"reasons.0": "upstream_unavailable", F+"removed.reference": "issuer-removal", F+"present": False},
    21: {"files.expected": None, "files.listed_public": 1, P+"complete": None, "packs.unknown": 1,
         "packs.expected": None, "roles.NIT.denominator": None},
    22: {"members.listed": 4, "members.present": 3, "members.gaps": 1, F+"members.3.reasons": ["invalid_crc"],
         F+"present": False, "critical_gaps.0.id": "H"},
    23: {F+"name": "Rates-New.xlsx", F+"version": "V2", F+"effective_at": "2026-01-25T03:00:00Z",
         F+"source.reference": "rechecked-rates", F+"present": True, P+"excluded.0.name": "BOQ.xlsx"},
    24: {F+"expires_at": "2026-01-25T12:00:00+05:30", F+"expiry_utc": "2026-01-25T06:30:00Z",
         F+"source.checked_at": AT, F+"reasons": ["expired", "link_failed"]},
    25: {F+"remediation.closed": True, F+"remediation.verified_sha256": H,
         F+"remediation.verified_at": AT, F+"remediation.evidence": "R01-SBD",
         F+"remediation.scheduled_at": "2026-01-25T06:00:00Z"},
    26: {"packs.audited": 10, P+"sample_unit": "road@2026-01-25", B+"numerator": 7, B+"denominator": 10,
         B+"access_basis": BASIS, B+"source": 5, B+"copy": 2, "roles.NIT.numerator": 10,
         "roles.NIT.denominator": 10, "roles.NIT.access_basis": BASIS, "national_rate": None}
}

FAULTS = {
    1: ("files.expected", 2),
    2: (P+"manifest", {"kind": "verbal", "count": 3}),
    3: ("files.expected", 3),
    4: (G+"access", "undeclared_absence"),
    5: (F+"copy.available", True),
    6: (F+"role", "EVALUATION_REPORT"),
    7: (F+"role", "BOQ"),
    8: (F+"role", "TEXT_ATTACHMENT"),
    9: (F+"members", [{"role": "PDF"}]),
    10: (F+"version", "V1"),
    11: (F+"copy.available", True),
    12: (F+"reasons", ["matched_by_filename"]),
    13: (F+"source.kind", "zip"),
    14: (F+"source.available", True),
    15: (F+"copy.available", True),
    16: (F+"present", True),
    17: ("packs", dict(complete=7, expected=8, audited=2, unknown=0)),
    18: ("roles.BOQ", dict(numerator=17, denominator=20)),
    19: (P+"complete", True),
    20: (F+"reasons.0", "collector_failure"),
    21: (P+"complete", True),
    22: ("members.present", 4),
    23: (F+"version", "V1"),
    24: (F+"expires_at", None),
    25: (F+"remediation.verified_at", "2026-01-25T06:00:00Z"),
    26: ("roles", {"all_docs": True})
}


def _value(obj, path):
    for part in path.split(".") if path else ():
        obj = obj[int(part)] if type(obj) is list else obj[part]
    return obj


def prove(n):
    panel = fixture(n)
    result = replay(panel)
    for path, fact in EXPECTED[n].items():
        require(encode(_value(result, path)) == encode(fact), "Incorrect " + path)
    path, fault = FAULTS[n]
    changed = deepcopy(result)
    base, _, leaf = path.rpartition(".")
    parent = _value(changed, base)
    parent[int(leaf) if type(parent) is list else leaf] = fault
    try:
        validate(panel, changed)
    except ValueError as error:
        reason = str(error)
        coordinate = "report." + path
        require(reason == "Changed " + coordinate or reason.startswith("Changed " + coordinate + "."),
                "Unexpected rejection")
    else:
        raise AssertionError("Accepted changed decision")
    restored = json.loads(encode(panel))
    require(encode(replay(restored)) == encode(result), "Different replay")
    return dict(case=f"P094.{n:02}", pocket=f"C094.{max(1, n-1):02}", fixture=restored,
                input_sha256=digest(restored), expected=EXPECTED[n], decision=result, result="pass", replay="pass",
                mutation=dict(field=path, proposed=fault), mutation_detected=reason)
