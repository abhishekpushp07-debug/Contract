"""Independent original-stream expectations and specific falsifications."""
from copy import deepcopy
from hashlib import sha256
import json

from identity.model import encode
from policy.model import require
from .fixtures import fixture
from .replay import replay, validate


H = sha256(b"%PDF-1.7\nPier works\n%%EOF").hexdigest()
NEW = sha256(b"%PDF-1.7\nRevised pier works\n%%EOF").hexdigest()
TRACE = ["private_staging", "length_verified", "digest_verified", "promoted",
         "readback_verified", "committed"]
EXPECTED = {
    1: {"events.0.sha256": sha256(b"abcdef").hexdigest(), "events.0.parts": 2, "events.0.received": 6},
    2: {"events.0.content_length": 150, "events.0.received": 149, "events.0.status": "truncated",
        "events.0.committed": False, "ledger": []},
    3: {"events.0.http_status": 200, "events.0.status": "login_or_error_body",
        "events.0.downloadable": False, "events.1.bytes": 0, "objects": []},
    4: {"events.0.status": "interrupted", "staging.0.parts": 2, "staging.0.bytes": 15,
        "events.1.allowed": False, "ledger": []},
    5: {"events.0.trace": TRACE, "events.0.received": 25, "events.0.sha256": H,
        "objects.0.immutable": True, "objects.0.integrity": "verified", "ledger.0.downloadable": True},
    6: {"events.0.status": "rolled_back", "events.0.downloadable": False, "objects.0.copies": 1, "objects.0.refs": [],
        "events.1.allowed": False, "ledger": []},
    7: {"objects.0.copies": 1, "objects.0.refs": ["pier", "quay"], "ledger.0.sha256": H,
        "ledger.1.sha256": H, "events.1.trace.3": "deduplicated"},
    8: {"ledger.0.role": "annexure", "ledger.1.role": "sbd", "objects.0.refs": ["appendix", "pier"],
        "ledger.0.sha256": H, "ledger.1.sha256": H},
    9: {"ledger.0.zone": "public", "ledger.1.zone": "restricted", "ledger.0.name": "Works.pdf",
        "ledger.1.name": "Works.pdf", "events.2.allowed": True, "events.3.allowed": False,
        "objects.0.zone": "public", "objects.1.zone": "restricted"},
    10: {"events.1.signed": True, "events.1.expires": "2026-04-07T12:02:00Z",
         "events.2.reason": "withdrawn", "events.2.allowed": False, "removals.0.deleted": True},
    11: {"events.1.expires": "2026-04-07T12:10:00Z", "events.2.reason": "ticket_expired",
         "events.2.allowed": False, "events.3.signed": True, "events.4.bytes": 25},
    12: {"events.1.region": "B", "ledger.0.region": "B", "objects.0.region": "B"},
    13: {"events.1.age_days": 90, "events.1.eligible": True, "objects.0.tier": "cold",
         "objects.0.copies": 1, "ledger.0.downloadable": False},
    14: {"events.1.retained": True, "events.1.hold.id": "order-18", "ledger.0.status": "held",
         "objects.0.copies": 1, "removals": [], "events.2.allowed": False},
    15: {"events.3.allowed": False, "events.4.started_at": "2026-07-07T11:00:00Z",
         "events.4.at": "2026-07-07T12:30:00Z", "events.4.duration_seconds": 5400,
         "events.4.restored_sha256": H, "events.5.bytes": 25},
    16: {"incidents.0.expected_sha256": H, "incidents.0.faults.0.observed_sha256":
         sha256(b"$PDF-1.7\nPier works\n%%EOF").hexdigest(), "objects.0.integrity": "quarantined",
         "ledger.0.status": "quarantined", "events.3.bytes": 0},
    17: {"incidents.0.affected_refs": ["pier"], "incidents.0.faults.0.observed_sha256": None,
         "ledger.0.status": "missing", "ledger.0.downloadable": False, "events.3.bytes": 0},
    18: {"events.3.candidates": ["pier"], "events.3.reclaimed": [], "staging.0.ref": "pier",
         "objects.0.refs": ["live"], "events.4.allowed": True},
    19: {"events.0.parts": 2, "events.2.reclaimed": ["pier"], "events.0.committed": False,
         "staging": [], "objects": [], "events.3.bytes": 0},
    20: {"incidents.0.affected_refs": ["pier", "quay"], "incidents.0.faults.2.copy": 2,
         "ledger.0.status": "quarantined", "ledger.1.status": "quarantined",
         "ledger.2.status": "available", "events.9.allowed": True},
    21: {"events.0.parts": 1, "events.0.status": "interrupted", "events.0.retry_eligible": True,
         "events.1.reason": "partial", "events.1.bytes": 0},
    22: {"events.2.reason": "missing_pointer", "events.3.reattached": H,
         "events.3.refetched": False, "events.4.bytes": 25},
    23: {"events.1.outbound_bytes": 200_000_000_000, "events.1.paise_per_gb": 725,
         "events.1.cost_paise": 145_000},
    24: {"ledger.0.sha256": H, "ledger.0.captured_at": "2026-04-07T11:35:00Z",
         "ledger.1.sha256": NEW, "ledger.1.captured_at": "2026-04-07T12:09:00Z"},
    25: {"events.100.under_one_day": 20, "events.100.one_day_or_more": 80},
    26: {"ledger.0.sha256": H, "ledger.0.status": "quarantined", "ledger.0.downloadable": False,
         "ledger.1.sha256": NEW, "ledger.1.status": "available", "ledger.1.downloadable": True},
}


def _get(value, path):
    for name in path.split("."):
        value = value[int(name) if isinstance(value, list) else name]
    return value


def _confirm(n, report):
    for path, expected in EXPECTED[n].items():
        require(encode(_get(report, path)) == encode(expected), "Incorrect " + path)
    rows = report["ledger"]
    if n in (7, 8):
        require(len(rows) == 2 and len(report["objects"]) == 1, "Expected one stored original")
        require((rows[0]["tender"] == rows[1]["tender"]) == (n == 8), "Tender scopes changed")
    if n == 9:
        require(rows[0]["binding"] != rows[1]["binding"]
                and rows[0]["policy_sha256"] != rows[1]["policy_sha256"], "Shared policy identity")
    if n == 24:
        require(rows[0]["url_sha256"] == rows[1]["url_sha256"]
                and rows[0]["transfer_id"] != rows[1]["transfer_id"], "Lost refetch history")
    if n == 25:
        require(len(report["objects"]) == len(rows) == 100, "Missing age samples")


def _alter(n, bad):
    # Alter exactly the field(s) needed to express each unsafe alternative.
    changes = {
        1: ("events.0.sha256", sha256(b"def").hexdigest(), "last chunk digest"),
        2: ("events.0.committed", True, "complete despite truncation"),
        3: ("events.0.downloadable", True, "login page offered as PDF"),
        4: ("events.1.allowed", True, "public access to staging"),
        5: ("events.0.trace", [TRACE[0], TRACE[3], TRACE[1], TRACE[2], *TRACE[4:]], "premature promotion"),
        6: ("events.0.downloadable", True, "downloadable after rollback"),
        7: ("objects.0.copies", 2, "redundant full copy"),
        9: ("events.3.allowed", True, "public access from shared filename"),
        10: ("events.2.allowed", True, "cached grant after withdrawal"),
        11: ("events.1.expires", None, "permanent anonymous grant"),
        12: ("objects.0.region", "A", "stale origin region"),
        13: ("objects.0.tier", "deleted", "deletion on transition"),
        14: ("objects.0.copies", 0, "purged under hold"),
        15: ("events.4.duration_seconds", 0, "instant restore"),
        16: ("objects.0.integrity", "verified", "corruption certified"),
        17: ("ledger.0.downloadable", True, "absent key available"),
        18: ("events.3.reclaimed", ["live"], "live original reclaimed"),
        19: ("events.0.committed", True, "incomplete multipart finalized"),
        21: ("events.1.bytes", 6, "partial bytes served"),
        23: ("events.1.outbound_bytes", 200, "request count used as bytes"),
        24: ("ledger.0.sha256", NEW, "old revision overwritten"),
    }
    if n == 8:
        bad["ledger"].pop(0)
        return "ledger", "second document role dropped"
    if n == 20:
        bad.update(ledger=[], objects=[])
        return "ledger", "global document removal"
    if n == 22:
        bad["events"][3].update(reattached=NEW, refetched=True)
        return "events.3.reattached", "refetched an arbitrary current revision"
    if n == 26:
        bad["ledger"][0].update(status="available", downloadable=True)
        return "ledger.0.downloadable", "all entries certified healthy"
    if n == 25:
        bad["events"][100] = dict(op="ages", at=bad["as_of"], mean_hours=20.2)
        return "events.100", "only average age recorded"
    path, value, label = changes[n]
    parent, field = path.rsplit(".", 1)
    _get(bad, parent)[field] = value
    return (path + ".1" if n == 5 else path), label


def prove(n):
    panel = fixture(n)
    decision = replay(panel)
    _confirm(n, decision)
    emitted = json.loads(encode(panel))
    require(encode(replay(emitted)) == encode(decision), "Replay mismatch")
    altered = deepcopy(decision)
    path, label = _alter(n, altered)
    try:
        validate(emitted, altered)
    except ValueError as error:
        require(str(error) == "Incorrect report." + path, "Unexpected rejection")
        rejection = f"{label} ({error})"
    else:
        raise ValueError("Alteration escaped verification")
    return dict(case=f"P083.{n:02}", pocket=f"C083.{n - int(n > 7):02}", result="pass", replay="pass",
                fixture=emitted, input_sha256=sha256(encode(emitted).encode()).hexdigest(),
                expected=deepcopy(EXPECTED[n]), decision=decision, mutation_detected=rejection)
