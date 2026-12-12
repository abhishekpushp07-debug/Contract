"""Independent ledger facts, negative controls and serialized replay."""
from copy import deepcopy
from hashlib import sha256
import json

from identity.model import encode
from policy.model import require
from .fixtures import fixture
from .report import reconcile, validate

SHA = "340ba008f3423c755e4f457179fe37e2aff1166e150ade0bf1c84e3e5234813b"
KEY = "sha256:" + SHA
TRANSFER = "transfer-e638ecce3859e2267dce56d5b7fc16bc919298f2e24b37a10e5009dc746549cb"
END = "2026-04-08T00:00:00Z"
LATER = "2026-04-10T00:00:00Z"
ORIGINAL = "events.0.promotions.0."
RETENTION = "inventory.objects.0.retention."
EXPECTED = {
    1: {"ledger.0.name": "water.pdf", "ledger.1.name": "power.pdf",
        "ledger.0.key": KEY, "ledger.1.key": KEY, "inventory.objects.0.key": KEY},
    2: {ORIGINAL + "status": "algorithm_required", ORIGINAL + "digest": SHA,
        ORIGINAL + "algorithm": None, "ledger": [], "inventory.objects": []},
    3: {"ledger.0.bytes": 1024, "inventory.objects.0.bytes": 1024},
    4: {"ledger.0.captured_at": "2026-04-07T11:35:00Z", "ledger.0.transfer_id": TRANSFER,
        "ledger.0.acquired_at": "2026-04-07T12:00:00Z"},
    5: {"ledger.0.name": "Schedule.xlsx", "ledger.0.detected": "pdf",
        "ledger.0.claimed_mime": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "ledger.0.transfer_mime": "application/pdf", "ledger.0.detected_mime": "application/pdf",
        "manifest.0.downloadable": False},
    6: {"ledger.0.buyer": "water", "ledger.1.buyer": "power", "ledger.0.scope.role": "sbd",
        "ledger.1.scope.role": "sbd", "ledger.0.key": KEY, "ledger.1.key": KEY},
    7: {"ledger.0.transfer_id": TRANSFER, "events.2.allowed": True, "events.2.bytes": 40,
        "events.3.allowed": False, "events.3.bytes": 0, "audit.1.reason": "no_grant",
        "audit.1.link_allowed": True, "audit.0.ref": "A", "audit.1.ref": "B"},
    8: {RETENTION + "until": LATER, RETENTION + "justifications": [
        dict(id="A", grant_version="east-v1", rules=["retain"], until=END),
        dict(id="B", grant_version="west-v1", rules=["retain"], until=LATER)]},
    9: {"events.1.allowed": False, "events.1.reason": "private_evidence", "events.1.bytes": 0,
        "audit.0.audience": "public", "audit.1.audience": "operator", "events.2.bytes": 40},
    10: {ORIGINAL + "readback": "corrupt", ORIGINAL + "committed": False,
         "ledger": [], "events.1.allowed": False, "events.1.bytes": 0, "inventory.objects": []},
    11: {"events.1.promotions.0.status": "immutable_key", "events.1.promotions.0.committed": False,
         "events.2.allowed": False, "events.3.bytes": 40, "inventory.objects.0.key": KEY,
         "inventory.objects.0.integrity": "verified"},
    12: {"ledger.0.state": "active", "ledger.1.state": "active", "ledger.2.state": "withdrawn",
         "ledger.0.id": "A", "ledger.1.id": "B", "ledger.2.id": "C"},
    13: {"ledger": [], ORIGINAL + "status": "rolled_back", ORIGINAL + "transfer_id": TRANSFER,
         ORIGINAL + "readback": "verified", "inventory.orphans": [KEY], "events.1.bytes": 0},
    14: {"events.0.concurrent": True, "inventory.objects.0.integrity": "verified",
         "ledger.0.state": "active", "ledger.1.state": "active",
         "manifest.0.downloadable": True, "manifest.1.downloadable": True},
    15: {"events.0.eligible_at": "2026-04-07T12:01:30Z", "events.1.dispatched": False,
         "events.1.pending": ["A"], "events.2.dispatched": True, "events.2.removed": ["A"],
         "staged": []},
    16: {"events.1.reason": "expired", "events.1.allowed": False, "events.1.bytes": 0,
         "inventory.objects.0.integrity": "verified", "audit.0.grant_version": "east-v1"},
    17: {"events.1.reason": "reference_required", "events.1.allowed": False, "events.1.bytes": 0},
    18: {"events.1.expires": "2026-04-07T12:00:33Z", "events.1.signed": True,
         "events.2.bytes": 40, "events.3.reason": "ticket_expired", "events.3.bytes": 0},
    19: {"events.1.cache_control": "private, no-store", "events.1.bytes": 40,
         "audit.0.audience": "operator", "audit.0.via": "intermediary", "manifest.0.downloadable": False},
    20: {"events.1.expires": END, "events.1.signed": True, "events.2.signed": False,
         "events.2.reason": "expired", "events.2.expires": None},
    21: {"events.2.allowed": True, "events.3.allowed": True, "events.5.reason": "withdrawn",
         "events.5.bytes": 0, "events.6.allowed": True, "events.6.bytes": 40},
    22: {"events.1.dispatched": False, "events.1.reason": "retained",
         "events.2.dispatched": True, "events.2.reason": "deleted", "inventory.objects": [],
         "deletions": [dict(at=LATER, key=KEY, reason="no_lawful_reference")]},
    23: {"events.2.reason": "missing", "events.3.digest": SHA, "events.3.verified": True,
         "events.4.bytes": 40, "inventory.objects.0.integrity": "verified"},
    24: {"manifest.0.status": "temporarily_unavailable", "manifest.0.downloadable": False,
         "inventory.objects": None, "ledger.0.state": "active", "events.2.bytes": 0},
    25: {"inventory.missing": [KEY], "manifest.0.status": "missing", "inventory.objects": []},
    26: {"audit.0.reason": "no_grant", "audit.0.grant_version": "west-v1",
         "audit.0.allowed": False, "audit.1.reason": "granted",
         "audit.1.grant_version": "east-v1", "audit.1.allowed": True},
}


def _get(record, path):
    for part in path:
        record = record[int(part)] if isinstance(record, list) else record[part]
    return record


def _confirm(n, report, outputs):
    for path, value in EXPECTED[n].items():
        require(encode(_get(report, path.split("."))) == encode(value), "Unexpected " + path)
    if n in (1, 6, 7, 8, 12, 14, 21, 26):
        refs = report["ledger"]
        require(len(report["inventory"]["objects"]) == 1 and all(r["key"] == KEY for r in refs)
                and len({r["scope"]["source_key"] for r in refs}) == len(refs)
                == (3 if n == 12 else 2), "Incorrect object or reference count")
    if n == 11:
        require(len(report["ledger"]) == 1 and report["events"][1]["promotions"][0]["key"] != KEY,
                "Changed object accepted at old address")
    deliveries = {7: ["A"], 9: ["A"], 11: ["A"], 18: ["A"], 19: ["A"],
                  21: ["A", "B", "B"], 23: ["A"], 26: ["A"]}
    require(outputs == [(name, SHA) for name in deliveries.get(n, [])], "Incorrect delivery")


def _alter(n, bad):
    events = bad["events"]
    if n in (2, 23):
        path = ORIGINAL + "digest" if n == 2 else "events.3.digest"
        _get(bad, path.split(".")[:-1])["digest"] = sha256(b"other terms").hexdigest()
        return path
    if n == 4:
        bad["ledger"][0]["captured_at"] = bad["ledger"][0]["acquired_at"]
        return "ledger.0.captured_at"
    if n == 5:
        bad["ledger"][0]["claimed_mime"] = ""
        return "ledger.0.claimed_mime"
    if n in (6, 12, 14):
        refs = bad["ledger"]
        other = refs.pop()
        refs[0].update(id=refs[0]["id"] + other["id"], state=other["state"])
        return "ledger"
    if n in (9, 26):
        index = 1 if n == 9 else 0
        section = "events" if n == 9 else "audit"
        bad[section][index].update(allowed=True, reason="public_default", bytes=40)
        return "events.1.allowed" if n == 9 else "audit.0.reason"
    if n in (10, 11, 16):
        # Reverse the decision on the same reference and claim the public
        # handler actually delivered bytes. Validation replays that request.
        delivery = 2 if n == 11 else 1
        events[delivery].update(allowed=True, reason="granted", bytes=40)
        if n != 16:
            events[delivery-1]["promotions"][0]["committed"] = True
            return f"events.{delivery-1}.promotions.0.committed"
        return "events.1.allowed"
    if n in (15, 22):
        events[1].update(dispatched=True)
        return "events.1.dispatched"
    if n == 25:
        bad["inventory"]["missing"][0] = "sha256:" + "0" * 64
        return "inventory.missing.0"
    field = {1: "ledger.1.key", 3: "ledger.0.bytes", 7: "ledger.0.transfer_id",
             8: RETENTION + "justifications", 13: ORIGINAL + "transfer_id",
             17: "events.1.allowed", 18: "events.1.expires", 19: "events.1.cache_control",
             20: "events.2.signed", 21: "events.6.allowed", 24: "manifest.0.status"}[n]
    *parts, last = field.split(".")
    del _get(bad, parts)[last]
    return field


def prove(n):
    panel = fixture(n)
    raw = encode(panel).encode()
    received = []
    decision = reconcile(panel, deliver=lambda ref, data: received.append((ref, sha256(data).hexdigest())))
    _confirm(n, decision, received)
    altered = deepcopy(decision)
    field = _alter(n, altered)
    try:
        validate(panel, altered)
    except ValueError as error:
        detected = str(error)
        require(detected == "Incorrect report." + field, "Unexpected rejection")
    else:
        raise AssertionError("Object mutation undetected")
    saved = json.loads(raw)
    require(encode(reconcile(saved)) == encode(decision), "Unstable replay")
    return dict(case=f"P045.{n:02}", pocket=f"C045.{max(1, n - 1):02}", fixture=saved,
                input_sha256=sha256(raw).hexdigest(), expected=EXPECTED[n], decision=decision,
                mutation_detected=detected, replay="pass", result="pass")
