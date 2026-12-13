"""Check specific lifecycle facts and exercise the same validator on altered reports."""
from hashlib import sha256
import json

from identity.model import encode
from linking import parent_key
from .fixtures import fixture
from .reducer import apply_cancellation, validate


def _facts(n, panel):
    abc = ["A", "B", "C"]
    retained = {f"documents.{i}.url": f"https://board.example/files/{suffix}"
                for i, suffix in enumerate(("nit.pdf", "sbd.pdf", "boq-B.xlsx"))}
    return {
        1: {"audit.0.kind": "postponed", "audit.0.subject": "opening", "active_lots": abc},
        2: {"audit.0.subject": "bidder", "audit.0.target": "K", "status": "open"},
        3: {"active_lots": ["02", "1"], "audit.0.lots": ["2"],
            "lots.2.status": "cancelled", "lots.02.status": "open"},
        4: {"division": "R", "scope.reference": "NIT-5", "audit.0.evidence.links.0.division": "R",
            "parent": parent_key(panel["candidates"][-1])},
        5: {"audit.0.published_at": "2026-05-18T11:20:00Z", "audit.0.observed_at": "2026-05-18T14:07:00Z"},
        6: {"audit.0.pending": True, "audit.0.effective_at": "2026-05-19T10:00", "active_lots": abc},
        7: {"audit.0.subject": "tender", "audit.0.kind": "withdrawn", "status": "withdrawn",
            "active_count": 0, "lots.A.bid_enabled": False, "visible_in_history": True},
        8: {"audit.0.kind": "bidder_withdrawal", "audit.0.subject": "bidder", "audit.0.target": "A",
            "active_lots": abc},
        9: {"status": "open", "audit.0.kind": "revision_revoked", "audit.0.target": "3",
            "audit.0.subject": "amendment"},
        10: {"active_lots": ["A", "C"], "lots.B.status": "cancelled", "lots.A.active": True,
             "lots.C.active": True, "lots.B.bid_enabled": False},
        11: {"documents.0.package_status": "open", "documents.0.role": "boq",
             "documents.1.package_status": "cancelled", "documents.1.lot": "B",
             "documents.1.role": "boq", "documents.1.historical_only": True,
             "documents.2.current_lots": ["A", "C"]},
        12: {"active_lots": ["A", "C"], "lots.B.active": False, "lots.B.submission": None},
        13: {"reminders.0.sent": False, "reminders.0.lot": "B", "reminders.0.state": "invalidated",
             "reminders.1.state": "queued", "sent": False},
        14: {"intents.size": 1, "intents.0.watch": "watch-42", "intents.0.lot": "B",
             "intents.0.kind": "cancelled", "intents.0.sent": False, "documents.size": 3},
        15: {"documents.size": 3, **retained,
             **{f"documents.{i}.historical_only": True for i in range(3)}},
        16: {"audit.0.reason.excerpt": "Administrative grounds.", "audit.0.reason.page": 2,
             "audit.0.evidence.order_anchor.url": "https://board.example/orders/Order-16.pdf"},
        17: {"audit.0.reason": None, "warnings.0.code": "reason_unknown"},
        18: {"visible_in_history": True, "audit.size": 1, "lots.B.timeline": ["original", "Order-18"],
             "audit.0.evidence.repeat_receipts.0.source.observed_at": "2026-08-09T04:00:00Z",
             "scope.reference": "Canal-9", "lots.B.submission_history.0.deadline": "2026-06-10T15:00",
             "lots.B.submission": None, **retained},
        19: {"audit.0.kind": "cancelled", "audit.1.kind": "reinstated", "audit.1.target": "Order-19",
             "lots.C.timeline": ["original", "Order-19", "Reinstate-7"], "active_lots": abc},
        20: {"status": "cancelled", "listings.0.conflict": True, "listings.0.status": "Active",
             "warnings.0.code": "active_listing_conflict", "active_lots": []},
        21: {"audit.0.timely": False, "audit.0.late": True, "audit.0.observed_at": "2026-05-18T14:07:00Z",
             "cutoff": "2026-05-18T13:00:00Z", "warnings.0.code": "late_observation"},
        22: {"audit.size": 1, "audit.0.echoes.size": 2, "audit.0.echoes.0.source.source_id": "gazette",
             "audit.0.echoes.1.source.source_id": "district", "lots.A.timeline": ["original", "Order-22"]},
        23: {"audit.0.lag_seconds": 360, "audit.0.visible_at": "2026-05-18T14:05:00Z",
             "audit.0.alert.at": "2026-05-18T14:11:00Z"},
        24: {"active_count": 2, "active_lots": ["A", "C"]},
        25: {"lots.A.timeline": ["original"], "lots.B.timeline": ["original", "Order-25", "Reinstate-7"],
             "lots.B.status": "open", "audit.1.lots": ["B"], "audit.1.reason.excerpt": "Approval restored."},
        26: {"audit.0.evidence.citation": "Case 17, signed cancellation, page 1", "audit.0.case": "17",
             "audit.0.subject": "tender", "audit.0.evidence.body_sha256": panel["orders"][0]["body_sha256"],
             "audit.0.evidence.links.0.parent": parent_key(panel["candidates"][0])},
    }[n]


def _check(decision, expected):
    for path, value in expected.items():
        actual = decision
        try:
            for token in path.split("."):
                if token == "size":
                    actual = len(actual)
                else:
                    actual = actual[int(token) if isinstance(actual, list) else token]
        except (KeyError, IndexError, TypeError):
            raise AssertionError("Incorrect " + path) from None
        if encode(actual) != encode(value):
            raise AssertionError("Incorrect " + path)


def _set_status(d, status):
    d["status"] = status
    for lot in d["lots"].values():
        active = status == "open"
        lot.update(status=status, active=active, bid_enabled=active,
                   submission=lot["submission_history"][-1]["deadline"] if active else None)


def _damage(n, d):
    event = d["audit"][0]
    if n in (1, 2, 3, 6, 8, 9, 10):
        _set_status(d, "cancelled")
    elif n in (7, 20):
        _set_status(d, "open")
    if n == 1:
        event.update(kind="cancelled", subject="tender")
    elif n == 2:
        event.update(subject="tender", kind="cancelled", target=None)
    elif n in (3, 10):
        d["active_lots"].clear()
    elif n == 4:
        d["division"] = "S"
    elif n == 5:
        event["published_at"] = event["observed_at"]
    elif n == 6:
        event.update(pending=False, effective_at=event["issued_on"])
    elif n == 7:
        event.update(subject="bidder", kind="bidder_withdrawal", target="A")
    elif n == 8:
        event.update(kind="withdrawn", subject="tender")
    elif n == 11:
        for doc in d["documents"]:
            if doc["role"] == "boq":
                doc.update(package_status="cancelled", current_lots=[], historical_only=True)
    elif n == 12:
        d["active_lots"].insert(1, "B")
    elif n == 13:
        d["reminders"][0].update(sent=True, state="sent")
    elif n == 14:
        d["intents"] = [dict(d["intents"][0], document=doc["id"]) for doc in d["documents"]]
    elif n == 15:
        d["documents"].clear()
    elif n == 16:
        event["reason"]["excerpt"] = "Unsatisfactory performance."
    elif n == 17:
        event["reason"] = dict(excerpt="Budget withdrawn.", page=1)
    elif n == 18:
        d["visible_in_history"] = False
    elif n == 19:
        d["audit"].pop(0)
    elif n == 21:
        event["timely"] = True
    elif n == 22:
        d["audit"].append(dict(event, order="echo"))
    elif n == 23:
        event["lag_seconds"] = 0
    elif n == 24:
        d["active_count"] = 0
    elif n == 25:
        d["lots"]["A"]["timeline"].append("Reinstate-7")
    elif n == 26:
        event.pop("evidence")
        event.pop("case")


def prove(n):
    panel = fixture(n)
    raw = encode(panel)
    expected = _facts(n, panel)
    decision = apply_cancellation(panel)
    _check(decision, expected)
    altered = json.loads(encode(decision))
    _damage(n, altered)
    target = next(iter(expected))
    error = "Incorrect " + target
    try:
        _check(altered, expected)
    except AssertionError as exc:
        if str(exc) != error:
            raise
    else:
        raise AssertionError("Mutation missed")
    try:
        validate(panel, altered)
    except ValueError as exc:
        section = "lots" if n in (9, 20) else target.split(".")[0]
        if str(exc) != "Changed " + section:
            raise
    else:
        raise AssertionError("Tampered report accepted")
    saved = json.loads(raw)
    if encode(apply_cancellation(saved)) != encode(decision):
        raise AssertionError("Unstable saved-input replay")
    return dict(case=f"P065.{n:02}", pocket=f"C065.{n - int(n > 7):02}", fixture=saved,
                expected=expected, decision=decision, mutation_detected=error,
                input_sha256=sha256(raw.encode()).hexdigest(), result="pass", replay="pass")
