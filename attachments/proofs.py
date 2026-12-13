"""Independently specified sample facts and targeted, replay-checked counterexamples."""
from copy import deepcopy
from hashlib import sha256
import json

from budget.model import digest
from identity.model import encode
from packs import build
from policy.model import require
from validators.metadata import utc
from .export import csv_bytes
from .fixtures import fixture
from .report import audit, validate, _counts


EXPECTED = {
    1: {"counts.occurrences": 2, "counts.declared_files": 1, "counts.physical_files": 1,
        "counts.downloads": 1, "references.0.evidence.1.coordinate.cell.row": 4},
    2: {"strata.family.municipal.expected": 1, "strata.family.municipal.discovered": 1,
        "strata.family.state.expected": 2, "strata.family.state.discovered": 1},
    3: {"strata.age_days.1.expected": 1, "strata.age_days.90.expected": 1,
        "tenders.0.age_days": 1, "tenders.1.age_days": 90},
    4: {"strata.value_band.unknown.expected": 1, "tenders.0.value_inr": None},
    5: {"strata.role_group.nit.expected": 1, "strata.role_group.boq.expected": 1,
        "strata.role_group.drawing.expected": 1},
    6: {"strata.authority.small.expected": 1, "tenders.0.authority_notices": 1,
        "tenders.0.issuer_citation": "canal west issuer checklist p. 7"},
    7: {"strata.closing.within_24_hours.verified_current": 1, "tenders.0.revision": 1,
        "tenders.0.as_of": "2026-04-07T13:40:00Z", "tenders.0.closes_at": "2026-04-08T13:40:00Z"},
    8: {"references.0.lot": "A", "references.1.lot": "B", "counts.expected": 2,
        "counts.discovered": 2, "strata.role_group.boq.correct": 2, "counts.physical_files": 2},
    9: {"references.0.route": "office_inspection", "counts.discovered": 1, "counts.office": 1,
        "counts.downloads": 0, "references.0.evidence.0.coordinate.clause": "Clause 1"},
    10: {"references.0.transfer_limit": 148708, "references.0.near_limit": True,
         "references.0.download.length": 148196, "references.0.availability": "verified"},
    11: {"counts.expected": 8, "counts.declared_files": 8, "tenders.0.issuer_citation":
         "board east issuer checklist p. 7"},
    12: {"counts.discovered": 6, "counts.expected": 8, "discovery.rate": 0.75},
    13: {"counts.downloads": 4, "counts.physical_files": 4, "counts.mirror_grants": 2},
    14: {"counts.link_only": 2, "references.4.official_link_only": True,
         "references.5.official_link_only": True, "references.4.download": None},
    15: {"counts.correct": 4, "counts.version_denominator": 5, "references.4.version": "R2",
         "references.4.selected_version": "R1", "references.4.correct": False},
    16: {"counts.misassignments": 1, "counts.discovered": 0, "references.0.lot": "A",
         "references.0.wrong_lot": "B", "misses.0.reasons": ["wrong_lot"],
         "references.0.wrong_lot_id": "lot-1bc75bf691e2cf20dc96c72b91264aaabe296fa95439c1f16eb5ece6160e3fd3"},
    17: {"counts.unresolved_roles": 2, "references.0.observed_role": None,
         "references.1.observed_role": None},
    18: {"references.0.replacement.visible": "2026-04-03T10:00:00Z",
         "references.0.replacement.detected": "2026-04-03T10:25:00Z",
         "references.0.replacement.lag_minutes": 25.0},
    19: {"references.0.broken_link.first": "2026-04-06T11:00:00Z",
         "references.0.broken_link.last": "2026-04-09T11:00:00Z",
         "references.0.broken_link.seconds": 259200},
    20: {"misses.0.role": "sbd", "misses.0.clause": "NIT page 2 clause 9",
         "misses.0.reasons": ["not_discovered"]},
    21: {"counts.office": 4, "counts.downloads": 0, "counts.discovered": 4, "misses": [],
         **{f"references.{i}.route": "office_inspection" for i in range(4)},
         **{f"references.{i}.missing_binary": None for i in range(4)}},
    22: {"tenders.0.misleading_badge": True, "references.1.mandatory": True, "holds.0.role": "boq",
         "holds.0.disposition": "hold", "holds.0.reasons": ["not_discovered", "misleading_complete_badge"]},
    23: {"sample_size": 3, "coverage": "unknown", "discovery.uncertainty.lower": 0.438503,
         "inference": "Sample only. Wilson interval assumes independent references. Tender clustering "
                      "and selection bias limit inference."},
    24: {"remediation.0.decoder": "pdf-4", "remediation.0.owner": "docs-team",
         "remediation.0.affected.0.source_id": "river", "remediation.0.affected.1.source_id": "works",
         "remediation.0.affected.2.source_id": "harbour"},
    25: {"holds.0.tenant": "west", "holds.0.role": "boq", "holds.0.route": "documents",
         "holds.0.disposition": "hold", "strata.tenant.east.correct": 1, "strata.tenant.west.expected": 2},
    26: {"strata.tenant.west.expected": 3, "strata.role_group.sbd.expected": 1,
         "strata.role_group.boq.expected": 1, "misses.0.id": "conditions", "misses.1.id": "bill",
         "misses.0.lot": "1", "misses.1.lot": "1"},
}

OMIT = {1: "counts.occurrences", 2: "strata.family.state", 6: "tenders.0.issuer_citation",
        7: "strata.closing.within_24_hours.verified_current", 9: "references.0.evidence.0.source_sha256",
        10: "references.0.download", 11: "tenders.0.issuer_citation", 12: "counts.discovered",
        13: "counts.downloads", 14: "counts.link_only", 17: "counts.unresolved_roles",
        19: "references.0.broken_link", 20: "misses.0.clause", 22: "tenders.0.misleading_badge",
        23: "inference", 24: "remediation.0.owner", 25: "holds", 26: "misses"}


def _field(report, path):
    parts = path.split(".")
    for name in parts[:-1]:
        report = report[int(name) if isinstance(report, list) else name]
    return report, parts[-1]


def _run(n, panel):
    report = audit(panel)
    for path, value in EXPECTED[n].items():
        node, key = _field(report, path)
        require(encode(node[key]) == encode(value), "Unexpected fact " + path)
    if n == 25:
        require(len(report["holds"]) == 1, "Cross-tenant hold")
    return report


def _corrupt(n, panel, report):
    if n in OMIT:
        path = OMIT[n]
        node, key = _field(report, path)
        del node[key]
        action = "detached evidence" if n in (6, 9, 11, 20) else "removed fact"
        return path, action
    if n == 3:
        report["strata"]["age_days"] = {}
        return "strata.age_days.1", "emptied age strata"
    if n == 4:
        bands = report["strata"]["value_band"]
        bands["under_1_crore"] = bands.pop("unknown")
        return "strata.value_band.unknown", "defaulted missing estimate"
    if n == 5:
        roles = report["strata"]["role_group"]
        roles["boq"] = _counts([r for r in report["references"] if r["role"] in ("boq", "drawing")])
        del roles["drawing"]
        return "strata.role_group.boq.expected", "combined drawing and BOQ denominators"
    if n in (8, 16):
        request = deepcopy(panel["samples"][0]["pack"])
        request["request"]["lots"] = ["B"]
        sibling, = build(request)["packs"][0]["current"]
        target = report["references"][0]
        require(target["lot_id"] != sibling["lot_id"] and sibling["role"] == "boq",
                "Expected distinct sibling")
        target.update(document_id=sibling["document_id"], discovered=True, wrong_lot=None, wrong_lot_id=None)
        if n == 16:
            require(target["misplaced_document"] == sibling["document_id"], "Wrong sibling")
            report["counts"]["misassignments"] = 0
            return "counts.misassignments", "ignored lot key and accepted misplaced BOQ"
        return "references.0.document_id", "ignored lot key and borrowed sibling BOQ"
    if n == 15:
        report["counts"]["version_denominator"] = sum(r["correct"] for r in report["references"])
        return "counts.version_denominator", "used only matched versions as denominator"
    if n == 18:
        interval = report["references"][0]["replacement"]
        interval["detected"] = interval["processed"]
        seconds = int((utc(interval["detected"]) - utc(interval["visible"])).total_seconds())
        interval.update(lag_seconds=seconds, lag_minutes=seconds / 60)
        return "references.0.replacement.detected", "used processing clock for replacement detection"
    if n == 21:
        for row in report["references"]:
            row["missing_binary"] = True
        return "references.0.missing_binary", "treated office instructions as missing downloads"
    raise AssertionError("Missing counterexample")


def prove(n):
    panel = fixture(n)
    report = _run(n, panel)
    altered = deepcopy(report)
    path, action = _corrupt(n, panel, altered)
    try:
        validate(panel, altered)
    except ValueError as error:
        require(str(error) == "Incorrect report." + path, "Unexpected validation failure")
    else:
        raise AssertionError("Defect went undetected")
    data = csv_bytes(report)
    replay = _run(n, json.loads(encode(panel)))
    require(encode(replay) == encode(report) and csv_bytes(replay) == data, "Replay mismatch")
    return dict(case=f"P050.{n:02}", pocket=f"C050.{n - (n > 11):02}", fixture=panel,
                expected=EXPECTED[n], input_sha256=digest(panel), decision=report,
                csv_sha256=sha256(data).hexdigest(), replay="pass", result="pass",
                mutation_detected=action + " at " + path)
