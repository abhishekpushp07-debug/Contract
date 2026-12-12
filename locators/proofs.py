"""Independent observations, targeted faulty publications and fresh replays."""
from copy import deepcopy
from hashlib import sha256
import json

from identity.model import encode
from policy.model import require
from .fixtures import ENTRY, MONDAY, TUESDAY, fixture, materialize
from .report import resolve, validate


def _digest(data):
    return sha256(data.encode()).hexdigest()


# Dotted paths address the exact field under test. These facts are independent
# of the parser, resolution logic and order of keys in serialized decisions.
DIRECT = "https://board.example/east/tenders/docs/boq.pdf"
ROOT = "https://board.example/east/tenders/"
EXPECTED = {
    1: {"events.0.text": "Revised Price Schedule"},
    2: {"events.0.url": ROOT + "docs/boq.xlsx", "events.0.hops.0.grant": "issuer"},
    3: {"pages.0.effective_base": ROOT + "canonical/", "pages.0.explicit_base": True,
        "events.0.url": ROOT + "canonical/docs/boq.xlsx"},
    4: {"pages.0.entry": ENTRY, "landing.url": ENTRY, "events.0.url": None},
    5: {"events.0.label": "R2 Financial Schedule"},
    6: {"events.0.kind": "static", "events.0.url": DIRECT},
    7: {"events.0.kind": "expiring", "events.0.url": None},
    8: {"events.0.kind": "session_bound", "access_state": "restricted", "events.0.url": None},
    9: {"events.0.kind": "external_reference", "scope.role": "external",
        "events.0.automatic_retrieval": False},
    10: {"events.0.automatic_retrieval": False, "events.0.denial": "destination_review",
         "events.0.state": "blocked"},
    11: {"events.0.state": "blocked", "events.0.denial": "path", "events.0.hops.0.grant": None},
    12: {"events.0.hops.0.url": DIRECT, "events.0.hops.1.status": 302,
         "events.0.hops.1.url": "https://attachments.example/approved/Bill.pdf",
         "events.0.hops.1.grant": "attachments", "access_state": "verified"},
    13: {"events.0.url": ROOT + "DocS/Bill_R2.PdF"},
    14: {"events.0.url": DIRECT + "?lot=1", "events.0.hops.0.lot": "1", "scope.lot": "1"},
    15: {"events.0.query_redacted": True, "events.0.hops.0.url": None, "events.0.url": None},
    16: {"events.1.first_seen": MONDAY, "pages.1.observed_at": TUESDAY, "events.1.locator": 1},
    17: {"events.1.last_verified": MONDAY, "events.1.check.at": TUESDAY,
         "events.1.state": "failed", "events.1.receipt": None},
    18: {"events.0.expiry.offset": "+05:30", "events.0.expiry.utc": "2026-04-06T12:30:00Z",
         "events.0.expiry.declared": "2026-04-06T18:00:00+05:30"},
    19: {"refreshes.0.via": ENTRY, "refreshes.0.expired": [1], "refreshes.0.recovered": False,
         "events.1.locator": 1, "health.0.state": "expired"},
    20: {"events.2.locator": 2, "scope.role": "boq", "events.2.state": "unverified"},
    21: {"versions.1.version": 2, "versions.1.predecessor": 1, "events.1.locator": 1,
         "versions.0.sha256": _digest("%PDF-1.7\nBill\n%%EOF"),
         "versions.1.sha256": _digest("%PDF-1.7\nRevised bill\n%%EOF")},
    22: {"events.0.state": "restricted", "events.0.receipt": None, "events.0.check.outcome": "sign_in",
         "live": [], "versions": [], "download_allowed": False},
    23: {"events.1.state": "removed", "events.0.url": DIRECT, "pages.1.amendment": "Amendment-4",
         "health.0.state": "removed"},
    24: {"landing.url": ENTRY, "events.0.state": "failed", "events.0.url": None},
    25: {"cursor.sequence": 2, "access_state": "verified", "refreshes.0.recovered": True,
         "refreshes.0.expired": [1], "refreshes.0.matching": [2], "live": [2],
         "events.2.version": 1, "events.2.receipt.sha256": _digest("item,quantity\nlantern,41\n")},
    26: {"health.1.state": "expired", "health.0.state": "live", "live": [1]},
}

DETACH = {3: "pages.0.sha256", 4: "landing.evidence", 9: "events.0.evidence",
          12: "events.0.hops.1.grant", 18: "events.0.evidence",
          19: "refreshes.0.evidence", 24: "landing.evidence"}


def _field(report, path):
    parent = report
    *parts, name = path.split(".")
    for part in parts:
        parent = parent[int(part) if isinstance(parent, list) else part]
    return parent, name


def _check(n, panel, report, expected):
    for path, value in expected.items():
        parent, name = _field(report, path)
        require(name in parent and encode(parent[name]) == encode(value), "Incorrect " + path)
    pages, events = report["pages"], report["events"]
    for page, item in zip(pages, panel["history"], strict=True):
        require(page["sha256"] == item["detail"]["capture"]["sha256"]
                and page["entry_grant"] == "issuer", "Unbound source")
    require(report["landing"]["evidence"] == pages[-1]["page_id"]
            and report["cursor"]["page_id"] == pages[-1]["page_id"]
            and events[0]["evidence"] == dict(page_id=pages[0]["page_id"], anchor=1),
            "Detached source")
    if n in (19, 20, 25):
        require(report["refreshes"][0]["evidence"] == pages[1]["page_id"], "Missing refresh page")
    if n in (20, 25):
        require(events[0]["file_id"] == events[-1]["file_id"] == report["scope"]["file_id"]
                and events[0]["document_id"] == events[-1]["document_id"] == panel["document_id"],
                "Different document")
    if n == 23:
        require(events[1]["predecessor"] == events[0]["evidence"], "Missing historic binding")


def _mutation(n, report, expected):
    path = DETACH.get(n, next(iter(expected)))
    reason = "detached source" if n in DETACH else "missing fact"
    if n == 23:
        path, reason = "events.1.predecessor", "lost historical predecessor"
    elif n == 20:
        path = "events.2.document_id"
    parent, name = _field(report, path)
    if n in (1, 5, 13):
        parent[name] = parent[name].lower() if n == 13 else ""
        reason = "altered printed value"
    elif n in (11, 22):
        parent[name] = "public"
        reason = "unscoped public access"
    elif n == 14:
        sibling = resolve(materialize(fixture(14, lot="2")))
        require(sibling["scope"]["lot_id"] != report["scope"]["lot_id"]
                and sibling["events"][0]["url"] == DIRECT + "?lot=2", "Missing sibling lookup")
        parent[name] = sibling["events"][0]["url"]
        reason = "sibling lot substituted"
    else:
        del parent[name]
    return path, reason


def prove(n):
    spec = fixture(n)
    panel = materialize(spec)
    report = resolve(panel)
    expected = dict(EXPECTED[n])
    if n == 20:
        expected["events.2.document_id"] = panel["document_id"]
    _check(n, panel, report, expected)
    altered = deepcopy(report)
    path, reason = _mutation(n, altered, expected)
    try:
        validate(panel, altered)
    except ValueError as error:
        require(str(error) == "Incorrect " + path, "Wrong rejection")
    else:
        raise AssertionError("Mutation survived")
    repeat_panel = materialize(json.loads(encode(spec)))
    replay = resolve(repeat_panel)
    _check(n, repeat_panel, replay, expected)
    require(encode(report) == encode(replay) and encode(panel) == encode(repeat_panel), "Replay drift")
    result = dict(case=f"P043.{n:02}", pocket=f"C043.{n - int(n > 2):02}",
                  fixture=spec, input_sha256=_digest(encode(spec)), expected=expected,
                  decision=report, mutation_detected=reason + " at " + path,
                  result="pass", replay="pass")
    for page in spec["history"]:
        for a in page["anchors"]:
            if "transient" in a:
                require(_digest(a["href"]) not in encode(result), "Temporary value exposed")
    return result
