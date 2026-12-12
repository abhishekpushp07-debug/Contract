"""Independent expected counts, issuer keys and response pins for the small examples."""
from .ledger import history
from .model import encode


_T = "tender-fb72629d08cde06d68917823498f04055fb910883b76048ebb046bfeefd3f09c"
_P = "tender-758000c1e319acc7ff3da2aa3493dc4468da35a68129ca36c6bee0a8eba9854c"
_FIRST = "obs-6d0d2070ec20bbb2a6434248116305214f3bf474760975c84b4eaa6b14e6b23b"
_SECOND = "obs-971cd800cfa8603ee2dbd07bff1edc0873bcf4d3c2b7a2c74743853e66328b20"
_BUYER = dict(authority="canal")
_PORTAL = dict(source_id="board", tenant="east")
_GAZETTE = dict(source_id="gazette", tenant="east", bulletin="April-2026")
_REF_DIGEST = "302fb05481e43ca01d977d8c7724ced82102336df5ed005a1d06b20a5eda11ec"
_BOTH = "050990f0b9d3c658cdcf4319c1004321138a6db98c9be2848a49d2c5a27e9b8d"
_OLD = "observations.0."
_NEW = "observations.1."
_STABLE = {_OLD+"tender_id": _T, _NEW+"tender_id": _T,
           _OLD+"observation_id": _FIRST, _NEW+"observation_id": _SECOND,
           _OLD+"predecessor": None, _NEW+"predecessor": _FIRST}
_DATES = {_OLD+"fields.deadline.raw": "2026-04-18T15:00Z",
          _NEW+"fields.deadline.raw": "2026-04-25T15:00Z"}

# Number of opportunities, source records, observations and exported bindings.
_COUNTS = {
    1: (1, 1, 2, 1), 2: (2, 2, 2, 2), 3: (2, 2, 2, 2), 4: (1, 2, 2, 1),
    5: (1, 1, 1, 1), 6: (1, 1, 1, 1), 7: (1, 2, 2, 1), 8: (2, 2, 2, 2),
    9: (2, 2, 2, 2), 10: (2, 2, 2, 2), 11: (1, 1, 2, 2), 12: (1, 1, 1, 2),
    13: (1, 2, 2, 3), 14: (1, 1, 1, 1), 15: (1, 1, 1, 1), 16: (2, 2, 2, 2),
    17: (1, 1, 1, 0), 18: (2, 2, 2, 0), 19: (1, 1, 2, 1), 20: (2, 2, 2, 1),
    21: (2, 2, 2, 1), 22: (1, 2, 2, 1), 23: (1, 1, 2, 1), 24: (1, 1, 2, 1),
    25: (2, 2, 2, 2), 26: (1, 2, 2, 3),
}

_FACTS = {
    1: {**_STABLE, _OLD+"fields.title.raw": "Canal bank repair",
        _NEW+"fields.title.raw": "Canal bank restoration"},
    2: {"aliases.0.namespace": _PORTAL, "aliases.0.raw": "P-14", "aliases.1.raw": "P-14",
        "aliases.1.namespace": dict(source_id="works", tenant="east")},
    3: {"aliases.0.namespace": _BUYER, "aliases.1.namespace": dict(authority="roads"),
        "aliases.0.raw": "NIT-03", "aliases.1.raw": "NIT-03"},
    4: {"records.0.record": "index", "records.1.record": "archive",
        "records.0.tender_id": _T, "records.1.tender_id": _T,
        _OLD+"metadata.url": "https://board.example/east/list",
        _NEW+"metadata.url": "https://board.example/east/archive",
        _OLD+"fields.reference.evidence.sha256": _REF_DIGEST,
        _NEW+"fields.reference.evidence.sha256": _REF_DIGEST},
    5: {"aliases.0.raw": "NIT-001/A", _OLD+"fields.reference.raw": "NIT-001/A"},
    6: {"aliases.0.raw": "NIT-001/a", _OLD+"fields.reference.raw": "NIT-001/a",
        _OLD+"fields.reference.evidence.sha256":
            "1ac745e7585b2b162534b4951d1cf7bf0ac788d7d8365f83829839ece6300d92"},
    7: {_OLD+"fields.reference.raw": "NIT / 07", _NEW+"fields.reference.raw": "NIT/07",
        _OLD+"aliases.0.comparison": "NIT/07", _NEW+"aliases.0.comparison": "NIT/07"},
    8: {"aliases.0.comparison": "NIT-001/A", "aliases.1.comparison": "NIT-001/B"},
    9: {"aliases.0.financial_year": "2025-26", "aliases.1.financial_year": "2026-27",
        "aliases.0.raw": "NIT 10", "aliases.1.raw": "NIT 10"},
    10: {"aliases.0.comparison": "NIT-001/A", "aliases.1.comparison": "NIT-001/A Second Call"},
    11: {"aliases.0.namespace": _PORTAL, "aliases.0.raw": "P-14", "aliases.0.tender_id": _P,
         "aliases.0.evidence.sha256": "ebdab23d65b26ca899c0d1739f7b8aa96e41160ad0e2ed41ba590baa9eb9fc40",
         "aliases.1.raw": "NIT-001/A", "aliases.1.tender_id": _P, "aliases.1.evidence.page": 2,
         "aliases.1.evidence.sha256": "8a8b2c315a68b234d3e7bd5db14096dde8073ec335c9249f6ba07930cdf647c9"},
    12: {"aliases.0.raw": "NIT-001/A", "aliases.0.namespace": _BUYER, "aliases.0.tender_id": _T,
         "aliases.1.raw": "P-14", "aliases.1.namespace": _PORTAL, "aliases.1.tender_id": _T,
         "aliases.0.evidence.sha256": _BOTH, "aliases.1.evidence.sha256": _BOTH},
    13: {"aliases.2.kind": "publication", "aliases.2.namespace": _GAZETTE,
         "aliases.2.raw": "B-8", "aliases.2.tender_id": _T},
    14: {"receipts.0.observation_id": _FIRST, "receipts.1.observation_id": _FIRST,
         "receipts.0.result": "inserted", "receipts.1.result": "retry"},
    15: {"receipts.0.result": "inserted", "receipts.1.result": "retry",
         "receipts.0.observation_id": _FIRST, "receipts.1.observation_id": _FIRST},
    16: {"conflict.reason": "alias_conflict", "conflict.sqlite": "SQLITE_CONSTRAINT_PRIMARYKEY",
         "conflict.unchanged": True, "aliases.0.namespace": _PORTAL, "aliases.0.raw": "P-14",
         "aliases.0.tender_id": _P, "aliases.1.raw": "NIT-02"},
    17: {_OLD+"kind": "detail", "public_identity.0.provisional": True,
         "public_identity.0.review_required": True, "warnings.0.code": "missing_official_id"},
    18: {_OLD+"fields.title.raw": "Roadwork", _NEW+"fields.title.raw": "Roadwork",
         "records.0.record": "rural", "records.1.record": "urban"},
    19: {**_STABLE, **_DATES},
    20: {"public_identity.0.provisional": False, "public_identity.1.provisional": True,
         "public_identity.1.review_required": True, _NEW+"kind": "listing"},
    21: {_OLD+"confidence": "high", _OLD+"basis": "issuer_reference",
         _OLD+"fields.reference.evidence.sha256": _REF_DIGEST,
         _NEW+"confidence": "low", _NEW+"basis": "record_only"},
    22: {_NEW+"basis": "reviewed_clause", _NEW+"approval.operator": "reviewer-4",
         _NEW+"approval.target_observation": _FIRST, _NEW+"tender_id": _T,
         _NEW+"approval.evidence.url": "https://register.example/east/notice.pdf",
         _NEW+"approval.evidence.page": 7, _NEW+"approval.evidence.sha256":
            "14805ba7d0bd202dfadf7ce7969a15d654d99f3609311f3ef8d4d71e07a09724"},
    23: {**_STABLE, "records.0.removed": True, "records.0.tender_id": _T,
         "aliases.0.tender_id": _T, _NEW+"kind": "removed", _OLD+"fields.reference.raw": "NIT-001/A"},
    24: {**_STABLE, **_DATES, _OLD+"fields.title.raw": "Canal, bank repair",
         _NEW+"fields.title.raw": "Canal bank repair", _OLD+"fields.reference.raw": "NIT-001/A",
         _NEW+"fields.reference.raw": "NIT-001/A", "phase_exit.original_unchanged": True,
         "phase_exit.blocked": ["update", "delete"], "phase_exit.reopened_ids": [_FIRST, _SECOND]},
    25: {"aliases.0.raw": "15", "aliases.1.raw": "15",
         "aliases.0.financial_year": "2025-26", "aliases.1.financial_year": "2026-27"},
    26: {"aliases.0.kind": "buyer", "aliases.1.kind": "portal", "aliases.2.kind": "publication",
         "aliases.0.namespace": _BUYER, "aliases.1.namespace": _PORTAL,
         "aliases.2.namespace": _GAZETTE, "aliases.0.tender_id": _T,
         "aliases.1.tender_id": _T, "aliases.2.tender_id": _T},
}


def verify(n, result):
    expected = dict(zip(("#public_identity", "#records", "#observations", "#aliases"), _COUNTS[n]))
    expected.update(_FACTS[n])
    for path, value in expected.items():
        current = result
        try:
            for part in path.lstrip("#").split("."):
                current = current[int(part) if part.isdecimal() else part]
            actual = len(current) if path.startswith("#") else current
        except (KeyError, IndexError, TypeError):
            raise AssertionError("Missing " + path) from None
        if encode(actual) != encode(value):
            raise AssertionError("Incorrect " + path)
    tenders = {r["tender_id"] for r in result["public_identity"]}
    records = {r["record_id"]: r["tender_id"] for r in result["records"]}
    observations = {e["observation_id"]: e for e in result["observations"]}
    if (len(tenders), len(records), len(observations)) != _COUNTS[n][:3]:
        raise AssertionError("Duplicate identity, record or observation key")
    if set(records.values()) != tenders:
        raise AssertionError("Unbound record")
    for tender in tenders:
        for event in history(result, tender):
            if records[event["record_id"]] != tender:
                raise AssertionError("Detached observation")
    for alias in result["aliases"]:
        event = observations[alias["observation_id"]]
        if (event["tender_id"] != alias["tender_id"] or
                event["fields"][alias["field"]] != dict(raw=alias["raw"], evidence=alias["evidence"])):
            raise AssertionError("Detached alias")
    return expected
