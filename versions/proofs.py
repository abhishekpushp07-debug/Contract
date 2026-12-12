"""Check specified observations, exact adverse controls and saved-input determinism."""
from base64 import b64decode
from copy import deepcopy
from hashlib import sha256
import json

from identity.model import encode
from .evidence import review_digest
from .fixtures import END, fixture
from .report import _timeline, choose, historical_read, lookup, validate


def _expected(n, source):
    # Expected byte identities come from the fixture bytes, independently of
    # the ledger, transfer claims and version projection.
    rows = source["observations"]
    hashes = [sha256(b64decode(x["source"]["body_b64"])).hexdigest() for x in rows]
    first, last = hashes[0], hashes[-1]
    replacement = hashes[min(1, len(rows) - 1)]
    transfer = rows[-1]["source"]["policy"]["transfer_id"]
    amounts = [dict(sheet="Price schedule", item="Lamp", before=dict(cell="B2", value="41"),
                    after=dict(cell="B2", value="65"))]
    return {
        1: {"records.0.scope.lot": "1", "records.1.scope.lot": "2",
            "records.0.scope.role": "boq", "records.1.scope.role": "boq"},
        2: {"records.0.versions.0.first_capture": "2026-04-07T12:00:01Z",
            "records.0.versions.0.digest": first, "records.0.scope.role": "nit"},
        3: {"records.0.versions.1.digest": replacement, "records.0.versions.0.digest": first},
        4: {"records.0.versions.0.references": ["file1", "file2"],
            "records.0.observations.1.name": "Rates.xlsx", "records.0.versions.0.digest": first},
        5: {"records.1.versions.0.references": ["file2"], "records.0.versions.0.references": ["file1"],
            "records.1.observations.0.name": "plan.pdf", "records.0.observations.0.name": "plan.pdf"},
        6: {"records.1.versions.0.digest": last, "records.0.versions.0.digest": first,
            "records.1.scope.lot": "2", "records.0.scope.lot": "1"},
        7: {"records.0.versions.1.amendment_ids": ["Add02"], "records.0.current.label": "v2",
            "records.0.revisions.1.order.evidence.citation": "p2, 7.4"},
        8: {"records.0.warnings.0.reason": "provisional_supersession", "records.0.current": None,
            "records.0.observations.1.text": "Revised"},
        9: {"records.0.revisions.0.evidence.transfer_id": transfer, "records.0.revisions.0.label": "R3",
            "records.0.observations.0.authority": "official"},
        10: {"records.0.observations.0.inspection.issued_on": "2026-03-28",
             "records.0.observations.0.captured_at": "2026-04-07T12:00:01Z"},
        11: {"records.0.revisions.0.label": "R3", "records.0.current.label": "R3",
             "records.0.observations.1.text": "R2", "records.0.observations.1.authority": "mirror"},
        12: {"records.0.warnings.0.reason": "unannounced_bytes", "records.0.current": None,
             "records.0.versions.0.digest": first, "records.0.versions.1.digest": last},
        13: {"records.0.revisions.2.rollback": True, "records.0.revisions.2.predecessor": "v2",
             "records.0.current.label": "v3", "records.0.current.digest": first,
             "records.0.versions.0.references": ["file1", "file3"]},
        14: {"downloads.0.allowed": False, "downloads.0.bytes": 0, "downloads.0.reason": "expired",
             "records.0.versions.0.digest": first, "downloads.1.allowed": True},
        15: {"records.0.observations.1.transfer_id": transfer, "records.0.observations.1.authority": "official",
             "records.0.observations.0.authority": "official",
             "records.0.versions.0.references": ["file1", "file2"]},
        16: {"records.0.changes.0.repackaged": True, "records.0.changes.0.added": [],
             "records.0.changes.0.removed": [], "records.0.changes.0.changed": []},
        17: {"records.0.changes.0.removed": ["map.txt"], "records.0.changes.0.added": ["rates.txt"]},
        18: {"records.0.changes.0.evidence.1.transfer_id": transfer, "records.0.changes.0.page_delta": 1,
             "records.0.observations.0.inspection.pages": 4, "records.0.observations.1.inspection.pages": 5},
        19: {"records.0.changes.0.sheets_removed": ["Price schedule"], "records.0.changes.0.sheets_added": []},
        20: {"records.0.changes.0.evidence.1.transfer_id": transfer, "records.0.changes.0.material": True,
             "records.0.changes.0.quantity_changes": amounts},
        21: {"records.0.current.amendment.evidence.citation": "p2, 7.4", "records.0.current.label": "v2",
             "records.0.current.digest": replacement, "records.0.current.amendment.id": "Add02",
             "records.0.observations.2.text": "v1", "records.0.observations.2.authority": "mirror"},
        22: {"records.0.status": "conflict", "records.0.current": None, "records.0.revisions": [],
             "records.0.warnings.1.reason": "current_version_conflict"},
        23: {"intents.count": 1, "intents.0.watcher": "estimators", "intents.0.sent": False,
             "intents.0.label": "v2", "intents.0.digest": last},
        24: {"records.0.current.label": "v2", "records.0.current.digest": replacement,
             "records.0.observations.2.authority": "mirror",
             "records.0.versions.0.references": ["file1", "file3"]},
        25: {"downloads.1.digest": last, "downloads.0.digest": first,
             "downloads.0.allowed": True, "downloads.1.allowed": True,
             "records.0.observations.0.printed_name": "BOQ.xls",
             "records.1.observations.0.printed_name": "BOQ.xls"},
        26: {"records.0.revisions.1.predecessor": "R1", "audit.0.digest": first,
             "audit.0.evidence.ref": "file1", "audit.0.evidence.citation": "Attachment register entry file1"},
    }[n]


def _get(data, path):
    for part in path.split("."):
        if isinstance(data, list):
            if part == "count":
                return len(data)
            if len(data) <= int(part):
                raise KeyError(path)
            data = data[int(part)]
        elif isinstance(data, dict) and part in data:
            data = data[part]
        else:
            raise KeyError(path)
    return data


def _check(expected, decision):
    for path, value in expected.items():
        try:
            matches = encode(_get(decision, path)) == encode(value)
        except KeyError:
            matches = False
        if not matches:
            raise AssertionError("Incorrect " + path)


def _verify(n, data, expected, decision, delivered):
    _check(expected, decision)
    records = decision["records"]
    observations = [o for r in records for o in r["observations"]]
    sources = [r["source"] for r in data["observations"]]
    count = 2 if n in (1, 5, 6, 25) else 1
    if len(records) != count or len({r["record_id"] for r in records}) != count:
        raise AssertionError("Incorrect number of scoped records")
    if [o["transfer_id"] for o in observations] != [s["policy"]["transfer_id"] for s in sources]:
        raise AssertionError("Detached transfer")
    for r in records:
        hashes = [sha256(b64decode(s["body_b64"])).hexdigest() for s in sources
                  if s["id"] in {o["ref"] for o in r["observations"]}]
        if [v["digest"] for v in r["versions"]] != list(dict.fromkeys(hashes)):
            raise AssertionError("Missing content history")
    if n in (1, 3, 12) and observations[0]["url"] != observations[1]["url"]:
        raise AssertionError("Expected one locator")
    if n in (4, 15) and (observations[0]["url"] == observations[1]["url"]
                         or observations[0]["binding"] == observations[1]["binding"]):
        raise AssertionError("Missing independent alternate")
    if n in (1, 6):
        for r in records:
            if lookup(data, r["record_id"]) != r:
                raise AssertionError("Incorrect sibling lookup")
    if n in (14, 25):
        allowed = sources[1:] if n == 14 else sources
        if delivered != [(s["id"], b64decode(s["body_b64"])) for s in allowed]:
            raise AssertionError("Incorrect delivered bytes")
        if n == 25 and [d["record_id"] for d in decision["downloads"]] != [r["record_id"] for r in records]:
            raise AssertionError("Cross-lot download")
    if n == 23 and decision["intents"][0]["record_id"] != records[0]["record_id"]:
        raise AssertionError("Unscoped intent")
    if n == 26 and historical_read(data, decision, data["audit"][0]) != decision["audit"][0]:
        raise AssertionError("Incorrect historical read")


def _mutate(n, source, report):
    records = report["records"]
    first = records[0]
    if n in (1, 6):
        # Deliberately perform the second lookup by shared locator or name.
        field = "url" if n == 1 else "name"
        shared = records[1]["observations"][0][field]
        records[1] = next(r for r in records if r["observations"][0][field] == shared)
    elif n == 2:
        first["versions"][0]["first_capture"] = source["observations"][0]["review"]["processed_at"]
    elif n == 3:
        first["versions"].pop()
    elif n == 4:
        first["versions"][0]["references"].pop()
    elif n == 5:
        second = records.pop()
        first["observations"].extend(second["observations"])
        _timeline(first)
    elif n == 7:
        first["versions"][1]["amendment_ids"].clear()
    elif n in (8, 12):
        first["warnings"].pop(0)
    elif n == 9:
        del first["revisions"][0]["evidence"]
    elif n == 10:
        item = first["observations"][0]
        item["inspection"]["issued_on"] = item["captured_at"][:10]
        _timeline(first)
    elif n == 11:
        first["revisions"][0]["label"] = ""
    elif n == 13:
        del first["revisions"][2]["rollback"]
    elif n == 14:
        revised = deepcopy(source)
        row = revised["observations"][0]
        rules = row["source"]["policy"]["snapshots"][0]["rules"]
        next(r for r in rules if r["action"] == "mirror")["end"] = END
        row["review_sha256"] = review_digest(row)
        received = []
        report = choose(revised, deliver=lambda ref, body: received.append(ref))
        if received != ["file1", "file2"]:
            raise AssertionError("Public reversal was not exercised")
    elif n == 15:
        del first["observations"][1]["transfer_id"]
    elif n == 16:
        del first["changes"][0]["repackaged"]
    elif n == 17:
        del first["changes"][0]["removed"]
    elif n in (18, 20):
        first["changes"][0]["evidence"].pop()
    elif n == 19:
        del first["changes"][0]["sheets_removed"]
    elif n == 21:
        del first["current"]["amendment"]["evidence"]
    elif n == 22:
        del first["status"]
    elif n == 23:
        report["intents"].append(deepcopy(report["intents"][0]))
    elif n == 24:
        del first["current"]
    elif n == 25:
        report["downloads"].pop()
    elif n == 26:
        del first["revisions"][1]["predecessor"]
        try:
            historical_read(source, report, source["audit"][0])
        except ValueError as exc:
            if str(exc) != "Altered report.records.0.revisions.1.predecessor":
                raise
        else:
            raise AssertionError("Accepted unbound audit")
    return report


def prove(n):
    data = fixture(n)
    expected = _expected(n, data)
    received = []
    decision = choose(data, deliver=lambda ref, body: received.append((ref, body)))
    _verify(n, data, expected, decision, received)
    mutant = _mutate(n, data, json.loads(encode(decision)))
    detached = {9: "revisions.0.evidence", 15: "observations.1.transfer_id",
                18: "changes.0.evidence", 20: "changes.0.evidence",
                21: "current.amendment.evidence"}
    if n in detached:
        try:
            validate(data, mutant)
        except ValueError as error:
            if str(error) != "Altered report.records.0." + detached[n]:
                raise
        else:
            raise AssertionError("Accepted detached evidence")
    path = "records.1.scope.lot" if n == 1 else next(iter(expected))
    reason = "Incorrect " + path
    try:
        _check(expected, mutant)
    except AssertionError as error:
        if str(error) != reason:
            raise
    else:
        raise AssertionError("Missed adverse control")
    # Reconstruct the complete decision from exactly what a caller reads back.
    raw = encode(data).encode()
    saved = json.loads(raw)
    validate(saved, decision)
    return dict(case=f"P047.{n:02}", pocket=f"C047.{n-int(n > 3):02}", fixture=saved,
                input_sha256=sha256(raw).hexdigest(), decision=decision, expected=expected,
                mutation_detected=reason + ", expected " + encode(expected[path]),
                result="pass", replay="pass")
