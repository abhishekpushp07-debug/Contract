"""Independent expected readings from the synthetic transport records."""
from identity.model import encode
from .resolution import read


EXPECTED = {
    1: {"value": "2026-06-30T15:30", "primary.id": "extension",
        "comparison.0.value": "2026-06-22T14:00", "comparison.0.role": "portal_listing",
        "reason.basis": "explicit_amendment"},
    2: {"comparison.0.value": "Use  coated RAILS", "comparison.0.status": "outside_mandate",
        "value": "Galvanized rail", "primary.id": "notice"},
    3: {"comparison.1.predecessor": "notice", "comparison.0.status": "superseded",
        "comparison.1.clause": "5", "value": "Stainless rail", "other": "Two years",
        "deadline": "2026-06-22T14:00", "emd": "INR 8200"},
    4: {"sibling": "2026-06-22T14:00", "sibling_source": "notice", "value": "2026-06-30T15:30",
        "sibling_terms": ["Two years", "INR 8200", "Galvanized rail"]},
    5: {"value": "2026-06-22T14:00", "primary.id": "notice", "cutoff": "2026-06-14T20:00",
        "monday": "2026-06-30T15:30"},
    6: {"primary.id": "notice", "value": "INR 8200", "comparison.1.role": "syndicated",
        "comparison.1.value": "INR 7400", "comparison.1.receipt.url": "https://vendor.example/north/tram",
        "comparison.1.status": "outside_mandate", "reason.basis": "field_authority"},
    7: {"value": "2026-06-30T15:30", "comparison.0.role": "official_mirror",
        "comparison.0.receipt.observed_at": "2026-06-15T10:00:00Z",
        "comparison.2.receipt.observed_at": "2026-06-12T10:00:00Z", "primary.id": "extension"},
    8: {"clock.time": None, "clock.utc": None, "value": "2026-06-22", "state": "partial",
        "clock.reason": "missing_time", "comparison.0.value": "2026-06-22T11:45"},
    9: {"warnings": ["conflicting_claims", "currency_conflict", "equal_authority"],
        "state": "unresolved", "comparison.0.value": "INR 8200", "comparison.1.value": "USD 8200"},
    10: {"clock.utc": None, "clock.reason": "missing_timezone", "definitive_alert_eligible": False,
         "value": "2026-06-22T14:00"},
    11: {"comparison.0.published_on": "2026-06-04", "comparison.0.issued_on": "2026-06-01",
         "comparison.0.id": "gazette"},
    12: {"value": "Stainless rail", "primary.receipt.url": "https://transit.example/north/rails.txt",
         "comparison.0.receipt.url": "https://transit.example/north/notice.txt",
         "primary.citation": "p2, 5", "comparison.1.predecessor": "notice"},
    13: {"reason.basis": "unverified_supersession", "state": "unresolved", "primary": None,
         "comparison.0.value": "https://transit.example/north/blue.xlsx",
         "comparison.1.value": "https://transit.example/north/green.xlsx"},
    14: {"primary.id": "extension", "comparison.2.signature.signer": "director",
         "comparison.2.role": "signed_amendment", "value": "2026-06-30T15:30",
         "primary.receipt.url": "https://transit.example/north/extension.txt"},
    15: {"comparison.1.value": "2026-06-23T14:00", "comparison.0.value": "2026-06-22T14:00",
         "comparison.0.status": "eligible", "comparison.1.status": "eligible"},
    16: {"reason.clause": "5", "reason.scope.lot": "2", "reason.scope.reference": "TP-29",
         "reason.basis": "explicit_amendment", "reason.scope.selector": "north"},
    17: {"policy": "v2", "reason.minimum_rank": 3, "primary.id": "extension"},
    18: {"state": "unresolved", "value": None, "reason.basis": "equal_authority",
         "reason.contenders": ["notice", "clarification"]},
    19: {"definitive_alert_eligible": False, "sent": 0, "state": "unresolved",
         "comparison.0.value": "2026-06-15T22:45", "comparison.1.value": "2026-06-15T22:15"},
    20: {"comparison.1.issued_on": "2026-06-09", "comparison.0.issued_on": "2026-06-01",
         "comparison.0.receipt.url": "https://transit.example/north/notice.txt",
         "comparison.1.receipt.url": "https://clarification.example/north/tram",
         "comparison.0.value": "2026-06-22T14:00", "comparison.1.value": "2026-06-23T14:00"},
    21: {"notes.0.author": "operator7", "notes.0.claim": "clarification",
         "notes.0.url": "https://clarification.example/north/tram",
         "notes.0.citation": "Clarification, clause 5"},
    22: {"preference": None, "notes.0.status": "expired", "state": "unresolved", "value": None,
         "previous": "2026-06-23T14:00"},
    23: {"value": "2026-06-27T15:30", "primary.id": "second", "comparison.2.predecessor": "first",
         "comparison.2.processed_at": "2026-06-15T09:00:00Z",
         "comparison.1.processed_at": "2026-06-15T11:00:00Z",
         "chain": ["notice", "first", "second"]},
    24: {"state": "unresolved", "primary": None, "value": None,
         "comparison.0.value": "INR 8200", "comparison.1.value": "INR 8450",
         "comparison.0.rank": 3, "comparison.1.rank": 3},
    25: {"disputes.0.duration_seconds": 10800, "disputes.0.opened_at": "2026-06-15T11:00:00Z",
         "disputes.0.resolved_at": "2026-06-15T14:00:00Z", "primary.id": "extension"},
    26: {"value": "INR 9375", "primary.id": "deposit", "primary.citation": "p2, 4.1",
         "primary.receipt.url": "https://transit.example/north/deposit.txt",
         "comparison.2.raw": "p2 | 4.1 | emd | INR 8200 | INR 9375"},
}


def field_name(n):
    if n in (2, 3, 12):
        return "specification"
    if n in (6, 9, 24, 26):
        return "emd"
    return "boq" if n == 13 else "deadline"


def verify(n, report, lookup=read):
    tender = report["scope"]["tender_id"]

    def fetch(name, lot="2"):
        return lookup(report, tender, lot, name)

    actual = fetch(field_name(n))
    if n == 3:
        actual.update(other=fetch("eligibility")["value"], deadline=fetch("deadline")["value"],
                      emd=fetch("emd")["value"])
    elif n == 4:
        sibling = fetch("deadline", "1")
        actual.update(sibling=sibling["value"], sibling_source=sibling["primary"]["id"],
                      sibling_terms=[fetch(k, "1")["value"] for k in ("eligibility", "emd", "specification")])
    elif n == 5:
        actual.update(cutoff=report["as_of"], monday=report["next_day"]["value"])
    elif n == 19:
        actual.update(sent=report["notifications_sent"])
    elif n == 22:
        actual.update(previous=report["before_expiry"]["preference"]["value"])
    elif n == 23:
        actual.update(chain=report["lots"]["2"]["issuer_schedule"]["chain"])
    for path, expected in EXPECTED[n].items():
        item = actual
        try:
            for key in path.split("."):
                item = item[int(key)] if isinstance(item, list) else item[key]
        except (IndexError, KeyError):
            raise AssertionError("Missing " + path) from None
        if encode(item) != encode(expected):
            raise AssertionError("Incorrect " + path)
