"""Exercise the same diagnosis and publication checks that callers can run."""

from copy import deepcopy
from hashlib import sha256
import json

from identity.model import encode
from policy.model import require
from .fixtures import fixture
from .report import diagnose, validate


D = "documents.0."
ALT = D + "alternates.0."
LINK = D + "locators."
EXPECTED = {
    1: {D + "role": "annexure", D + "reason": "missing", D + "last_verified": None,
        D + "unresolved": True, "summary.missing_by_role": {"annexure": 1}},
    2: {D + "reason": "office_inspection", D + "unresolved": True,
        D + "route.instructions": "Office inspection at the engineer's office"},
    3: {D + "reason": "fee_gated", D + "role": "sbd", D + "access": "restricted",
        D + "route.instructions": "Access after fee of ₹500"},
    4: {D + "reason": "sign_in", D + "access": "restricted", D + "route.url": None},
    5: {D + "reason": "link_only", D + "route.url": "https://board.example/east/bill.csv",
        D + "rights.link.status": "allow", D + "rights.mirror.reason": "no_grant",
        D + "mirror_verified": False},
    6: {D + "role": "price_schedule", D + "reason": "withdrawn",
        D + "evidence.withdrawal.value": "Withdrawn by issuer",
        D + "references.1.evidence.clause": "Order 9"},
    7: {D + "reason": "temporary_failure", D + "attempts.0.reason": "HTTP 503",
        D + "route.kind": "issuer_inquiry"},
    8: {D + "reason": "expired", D + "route.kind": "request_renewal",
        LINK + "events.0.expiry.utc": "2026-04-06T12:30:00Z", D + "retry.queued": False},
    9: {D + "reason": "placeholder", D + "verified": False, D + "route.url": None,
        D + "references.0.evidence.href_sha256": sha256(b"#").hexdigest()},
    10: {D + "requirement": "optional", D + "mandatory": False, "summary.mandatory": 1,
         "documents.1.mandatory": True},
    11: {D + "requirement": "unrelated footnote", D + "mandatory": False, D + "unresolved": False,
         "summary.missing_by_role": {"annexure": 1}},
    12: {D + "evidence.forecast.value": "2026-04-20", D + "verified": False},
    13: {D + "rights.retrieve.reason": "prohibited", D + "retry.queued": False,
         D + "retry.dispatch_at": None, D + "retry.hold": "policy_prohibits_retrieval"},
    14: {D + "retry.hold": "attempt_cap_manual_review", D + "failed_attempts": 3,
         "attempt_cap": 3, D + "retry.queued": False},
    15: {LINK + "events.2.url": "https://board.example/east/tenders/docs/reissued.pdf",
         LINK + "pages.1.entry_grant": "issuer", LINK + "refreshes.0.expired": [1],
         LINK + "refreshes.0.recovered": False},
    16: {ALT + "status.identity.source_id": "marine", ALT + "equivalent": None,
         ALT + "route.url": "https://marine.example/east/bill.csv"},
    17: {ALT + "equivalent": None, ALT + "comparison": "digest_conflict"},
    18: {ALT + "rights.mirror.snapshot": "marine-terms", ALT + "rights.mirror.active": ["mirror-0"],
         ALT + "rights.mirror.status": "allow", D + "rights.mirror.status": "deny"},
    19: {D + "route.kind": "pickup", D + "route.instructions": "Collect at the official pickup counter, Gate 2"},
    20: {D + "last_verified": "2026-04-10T08:00:00Z", D + "last_check": "2026-04-13T08:00:00Z",
         D + "reason": "temporary_failure"},
    21: {"summary.missing_by_role": {"boq": 2, "drawing": 1}},
    22: {"tenders.0.state": "closed", "tenders.1.state": "open", D + "priority": 0,
         "documents.1.priority": 8},
    23: {D + "missing_days": 10, D + "missing_since": "2026-04-03T10:00:00Z"},
    24: {"summary.referenced": 5, "summary.mirror_verified": 3, "summary.mirror_unavailable": 2,
         "documents.3.rights.mirror.status": "deny", "documents.4.rights.mirror.status": "deny"},
    25: {D + "unresolved": False, D + "verified": True, D + "missing_since": None,
         "recoveries.0.missing_since": "2026-04-06T10:00:00Z",
         "recoveries.0.recovered_at": "2026-04-10T08:00:00Z", "summary.unresolved": []},
    26: {"start": "2026-04-06T10:00:00Z", "end": "2026-04-13T10:00:00Z",
         "summary.missing_by_role": {"boq": 1, "drawing": 1},
         D + "last_verified": None, D + "unresolved": True, "documents.2.unresolved": True,
         "recoveries.0.recovered_at": "2026-04-10T08:00:00Z"},
}

REMOVE = {
    2: D + "route.instructions", 3: D + "reason", 7: D + "reason", 8: D + "route.kind",
    10: D + "mandatory", 14: D + "retry.hold", 19: D + "route.instructions",
    20: D + "last_verified", 22: "documents.1.priority", 26: "summary.unresolved",
}
DETACH = {
    5: D + "rights.link.snapshot", 6: D + "evidence.withdrawal.evidence",
    9: D + "references.0.evidence.href_sha256", 12: D + "evidence.forecast.evidence",
    15: LINK + "events.2.evidence", 16: ALT + "sources", 24: "documents.3.rights.mirror.snapshot",
}
DEFAULT = {
    1: (D + "last_verified", "2026-04-03T10:00:00Z"), 17: (ALT + "equivalent", True),
    21: ("summary.missing_by_role.boq", 0), 23: (D + "missing_days", 0),
    25: (D + "missing_since", "2026-04-06T10:00:00Z"),
}


def _field(output, path):
    *parents, attr = path.split(".")
    for name in parents:
        output = output[int(name) if isinstance(output, list) else name]
    return output, attr


def _check(n, decision):
    for path, expected in EXPECTED[n].items():
        container, attr = _field(decision, path)
        require(attr in container and encode(container[attr]) == encode(expected), "Incorrect " + path)
    docs = decision["documents"]
    first = docs[0]
    outstanding = decision["summary"]["unresolved"]
    for doc in docs:
        for ref in doc["references"]:
            source = decision["sources"][ref["evidence"]["source_id"]]
            require(source["sha256"] and source["observed_at"] <= doc["last_check"], "Unbound source")
        require(doc["route"]["instructions"] and not doc["retry"]["queued"], "Missing access review")
    if n in (1, 6, 12):
        ref = first["references"][-1]
        kind = decision["sources"][ref["evidence"]["source_id"]]["kind"]
        require(kind == ("amendment" if n == 6 else "nit"), "Incorrect issuer document")
        if n != 1:
            tag = "withdrawal" if n == 6 else "forecast"
            require(first["evidence"][tag]["evidence"] == ref["reference_id"], "Detached order")
    if n == 15:
        links = first["locators"]
        require(links["events"][2]["evidence"]["page_id"] == links["pages"][1]["page_id"],
                "Unbound parent page")
    if n in (16, 17, 18):
        alt = first["alternates"][0]
        require(alt["rights"]["source_key"] != first["rights"]["source_key"]
                and alt["references"][0]["evidence"]["source_id"] in alt["sources"], "Merged sources")
        if n == 17:
            require(first["last_sha256"] and alt["sha256"] and first["last_sha256"] != alt["sha256"],
                    "Expected distinct copies")
    if n == 22:
        require(outstanding == [docs[1]["document_id"], first["document_id"]], "Incorrect priority")
    if n == 24:
        require(all(d["route"]["url"] for d in docs), "Missing official link")
    if n == 25:
        require(decision["recoveries"][0]["document_id"] == first["document_id"], "Wrong recovery")
    if n == 26:
        require(outstanding == [first["document_id"], docs[2]["document_id"]]
                and len(decision["recoveries"]) == 1, "Post-window result")


def _mutate(n, output):
    if n in REMOVE or n in DETACH:
        path = DETACH.get(n) or REMOVE[n]
        obj, attr = _field(output, path)
        del obj[attr]
        return path, "detached evidence" if n in DETACH else "omitted fact"
    if n in DEFAULT:
        path, value = DEFAULT[n]
        explanation = "substituted unsupported default"
    elif n in (4, 18):
        path = D + "access" if n == 4 else ALT + "rights.mirror.status"
        value, explanation = "public", "replaced scoped access with public default"
    elif n == 11:
        path, value, explanation = D + "mandatory", True, "reversed footnote exclusion"
    elif n == 13:
        doc = output["documents"][0]
        require(doc["last_check"] < doc["retry"]["evaluated_at"], "Missing earlier check")
        doc["retry"]["queued"] = True
        path, value = D + "retry.dispatch_at", doc["last_check"]
        explanation = "forced dispatch before policy decision"
    else:
        raise AssertionError("Missing control")
    obj, attr = _field(output, path)
    obj[attr] = value
    return path, explanation


def prove(n):
    panel = fixture(n)
    decision = diagnose(panel)
    _check(n, decision)
    altered = deepcopy(decision)
    path, reason = _mutate(n, altered)
    try:
        validate(panel, altered)
    except ValueError as error:
        require(str(error) == "Incorrect " + path, "Wrong rejection")
    else:
        raise AssertionError("Control survived validation")
    serialized = encode(panel)
    repeat = diagnose(json.loads(serialized))
    _check(n, repeat)
    require(encode(repeat) == encode(decision), "Replay drift")
    return dict(case=f"P048.{n:02}", pocket=f"C048.{n - int(n > 16):02}", fixture=panel,
                expected=EXPECTED[n], input_sha256=sha256(serialized.encode()).hexdigest(),
                decision=decision, result="pass", replay="pass", mutation_detected=reason + " at " + path)
