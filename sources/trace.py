"""Replay three archived invitations against the public sample, without network access."""

from copy import deepcopy
from datetime import date
from hashlib import sha256
import json
from pathlib import Path

from policy.model import fields, instant, require, text
from . import evaluate


_ROOT = Path(__file__).resolve().parent
_BIHAR = "bsbccl-nit04-2026"
_CORRECTIONS = "https://bsbccl.bihar.gov.in/new_v/NewCorrigendumInfo.aspx?Cor=NewCorrigendumInfo.aspx"
_ORIGINALS = json.loads((_ROOT / "data/originals.json").read_text(encoding="utf-8"))


def _load():
    sample = json.loads((_ROOT.parent / "data/sample.json").read_text(encoding="utf-8"))
    routes = json.loads((_ROOT / "data/traces.json").read_text(encoding="utf-8"))
    return [row for row in sample if row["id"] in _ORIGINALS], routes


def _check(row, route):
    """Cross-check the hand-reviewed citations against the independent public lot records."""
    fields(route, "reference issuedOn noticeUrl noticeObservedAt instructions instructionsUrl "
           "instructionsObservedAt destination amendmentUrl amendmentObservedAt qualification changes")
    key = row["id"]
    original = _ORIGINALS[key]
    initial = original["submissionIST"]
    lot_ids = set(original["lots"])
    document = original["originalUrl"].split("#")[0]
    require(route["instructionsUrl"] == f'{document}#page={original["instructionsPage"]}',
            "Instruction citation mismatch")
    require(row["reference"] == route["reference"] and row["source"] == route["noticeUrl"],
            "Issuer notice mismatch")
    require("issued" not in row or row["issued"] == route["issuedOn"], "Issue date mismatch")
    require(route["amendmentUrl"] == (_CORRECTIONS if key == _BIHAR else row["source"]),
            "Amendment listing mismatch")
    require(route["destination"] == ("Bihar eProc2" if key == _BIHAR else None),
            "Bid destination mismatch")
    text(route["qualification"], "qualification")
    issued = date.fromisoformat(route["issuedOn"])
    require(issued < date.fromisoformat(initial[:10]), "Invalid original issue date")
    lots = row["lots"]
    require(len(lots) == len(lot_ids) == len(original["lots"]) and {lot["id"] for lot in lots} == lot_ids,
            "Original lot scope changed")
    expected = []
    for lot in lots:
        require("status" not in lot, "Inactive lot")
        require(lot["evidence"] and lot["evidence"][0]["url"] == original["originalUrl"],
                "Original citation mismatch")
        previous = initial
        for change in lot["changes"]:
            require(change["from"] == previous, "Broken submission history")
            expected.append((lot["id"], change["evidence"]["url"], previous, change["to"]))
            previous = change["to"]
        require(previous == lot.get("deadline"), "Submission history disagrees with archive")
    changes = route["changes"]
    require(len(changes) == len(expected) == (2 if key == _BIHAR else 1), "Missing or extra correction")
    for change, facts in zip(changes, expected):
        fields(change, "lot issuedOn url from to observedAt")
        require((change["lot"], change["url"], change["from"], change["to"]) == facts
                and (key != _BIHAR or change["lot"] == "02"), "Correction evidence mismatch")
        when = date.fromisoformat(change["issuedOn"])
        require(issued < when <= instant(change["observedAt"]).date(), "Invalid correction date")
        issued = when


def _panel(sample, routes):
    require(routes.keys() == _ORIGINALS.keys() and len(sample) == len(routes)
            and {r["id"] for r in sample} == routes.keys(), "Expected three distinct invitations")
    edges, notices = [], []
    for row in sample:
        key, buyer = row["id"], row["buyer"]
        route = routes[key]
        _check(row, route)
        notice = dict(id=key, buyer=buyer)
        for role, field, source in (
            ("notice", "notice", f'{row["reference"]} issuer notice'),
            ("submission", "instructions", route["instructions"]),
            ("amendment", "amendment", f'{row["reference"]} issuer corrections'),
        ):
            channel = notice[role] = f"{key}-{role}"
            # Use static HTTPS paths as graph identifiers. Preserve exact public links separately.
            path = route[field + "Url"].split("?")[0].split("#")[0]
            evidence = dict(kind="official", observed_at=route[field + "ObservedAt"], source=source)
            if role == "submission":
                evidence["page"] = _ORIGINALS[key]["instructionsPage"]
            edges.append(dict(id=channel, buyer=buyer, publisher=buyer, invitation=key,
                              role=role, url=path, evidence=evidence))
        notices.append(notice)
    return dict(buyers=list(dict.fromkeys(row["buyer"] for row in sample)),
                notices=notices, editions=[dict(id="archive", edges=edges)])


def run():
    sample, routes = _load()
    panel = _panel(sample, routes)
    frozen = json.dumps([sample, routes], ensure_ascii=False, sort_keys=True, allow_nan=False)
    result = evaluate(panel)
    require(result["complete"] and not result["onboarded"] and not result["fetch_allowed"]
            and len(result["traces"]) == len(sample), "Incomplete or unsafe archive trace")
    traces = []
    for row, trace in zip(sample, result["traces"]):
        key = row["id"]
        require(trace["id"] == key and trace["buyer"] == row["buyer"]
                and trace["complete"] and not trace["missing"]
                and [step["role"] for step in trace["steps"]] == ["notice", "submission", "amendment"]
                and all(s["channel"] == key + "-" + s["role"] for s in trace["steps"]),
                "Missing or crossed invitation evidence")
        lots = [dict(lot=lot["id"], original_url=lot["evidence"][0]["url"],
                     original_submission_ist=_ORIGINALS[key]["submissionIST"], archived_submission_ist=lot["deadline"])
                for lot in row["lots"]]
        traces.append(dict(trace, lots=lots, citations=routes[key]))

    # Keep all notice references intact. Removing one physical channel must break exactly one trace.
    removed = _BIHAR + "-amendment"
    broken = deepcopy(panel)
    edges = broken["editions"][0]["edges"]
    edges[:] = [edge for edge in edges if edge["id"] != removed]
    replay = evaluate(broken)
    expected = deepcopy(result["traces"])
    affected = next(item for item in expected if item["id"] == _BIHAR)
    affected.update(complete=False, missing=["amendment"], steps=affected["steps"][:2])
    require(not replay["complete"] and replay["traces"] == expected,
            "Loss of the separate amendment channel went undetected or affected another notice")
    require(evaluate(_panel(*json.loads(frozen))) == result, "Archive replay changed")
    return dict(result="pass", replay="pass", input_sha256=sha256(frozen.encode()).hexdigest(),
                scope="Archived issuer notices and selected submission changes. No live bid status.",
                traces=traces, mutation_detected="The Bihar trace lost its amendment channel.",
                without_amendment=dict(removed=removed, complete=replay["complete"],
                                       traces=replay["traces"],
                                       lost_citations=[c["url"] for c in routes[_BIHAR]["changes"]]))
