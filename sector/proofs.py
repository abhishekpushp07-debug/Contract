"""Check the printed facts against fixed expectations and exercise specific mistakes."""
from base64 import b64decode
from copy import deepcopy
import csv
from hashlib import sha256
from io import StringIO
import json
from unittest.mock import patch

from .fixtures import csv_body, fixture
from .inspection import inspect


def _cell(column):
    return dict(table="sector", row=2, column=column)


def _citation(family, channel):
    return dict(kind="official", source=f"Synthetic {family} directory, {channel}",
                observed_at="2026-04-03T08:00:00Z")


_EXPECTED = {
    1: {"registry.0.evidence": _citation("railway", "ireps"),
        "registry.0.url": "https://railway.example/ireps/east", "registry.0.channel": "ireps",
        "registry.0.access": "public", "registry.0.role": "notice"},
    2: {"records.0.buyer.zone": "East Central Railway", "records.0.buyer.division": "Samastipur",
        "records.0.buyer.division_parent": "East Central Railway", "records.0.form": "nit"},
    3: {"records.0.buyer.division_parent": "East Central Railway",
        "records.0.buyer.division": "Samastipur", "records.0.buyer.zone_code": "ECR",
        "records.0.evidence.Buyer Division.raw": "Samastipur"},
    4: {"records.0.buyer.unit_code": "007", "records.0.evidence.Unit Code.raw": "007"},
    5: {"records.0.evidence.Tender No": dict(raw="SPJ/ENG/004/26", cell=_cell(1)),
        "records.0.raw_id": "SPJ/ENG/004/26", "records.0.page": 1},
    6: {"records.0.worksites.0.evidence": dict(cell=_cell(2), start=18, end=29, text="station SPJ"),
        "records.0.worksites.0.code": "SPJ", "records.0.worksites.0.kind": "station",
        "records.0.city": None},
    7: {"records.0.sections": [dict(endpoints=["SPJ", "DBG"], evidence=dict(
            cell=_cell(2), start=19, end=45, text="station SPJ to station DBG"))],
        "records.0.worksites.0.code": "SPJ", "records.0.worksites.1.code": "DBG",
        "records.0.buyer.division": "Samastipur"},
    8: {"records.0.opportunity": "auction", "records.1.opportunity": "procurement",
        "records.0.raw_id": "A-01", "records.1.raw_id": "B-01"},
    9: {"registry.1.evidence": _citation("psu", "unit"), "registry.0.channel": "hq",
        "registry.1.channel": "unit", "registry.1.url": "https://psu.example/unit/coast",
        "records.1.page": 2, "records.1.buyer.plant": "OSCOM"},
    10: {"records.1.buyer.plant": "River Plant", "records.0.buyer.plant": "OSCOM",
         "records.0.buyer.parent_psu": "Sample Minerals",
         "records.1.buyer.parent_psu": "Sample Minerals"},
    11: {"records.0.original.raw_id": "GEM/2026/B/00028", "records.0.raw_id": "P/01",
         "records.1.raw_id": "GEM/2026/B/00028", "records.0.original.tenant": "stores",
         "records.1.role": "original_bid",
         "records.0.original.source_key":
             "src-7f5841a370332d502a732fba55470bbc9d5c4f7dd187d388efb0444e27decb53",
         "records.0.original.reference":
             "f6ad14444686fd3145b59fa43b0c6a3f0f4a7f0b3784d3c7e8d1f55fad348081"},
    12: {"registry.1.channel": "airport", "registry.0.channel": "aai",
         "registry.0.url": "https://airport.example/aai/east",
         "registry.1.url": "https://airport.example/airport/riverside"},
    13: {"matches.0.worksite.name": "Darbhanga", "matches.0.raw_id": "AAI/01",
         "match_count": 1, "records.0.buyer.office": "Eastern HQ",
         "records.1.buyer.office": "Darbhanga", "records.1.worksites.0.name": "Riverside"},
    14: {"registry.1.channel": "scheme", "registry.0.channel": "state",
         "registry.1.url": "https://roads.example/scheme/bihar",
         "records.1.scheme": "Rural Roads", "records.1.state": "Bihar", "records.1.page": 2},
    15: {"sibling_lookup.status": "matched", "sibling_lookup.matches.0.package": "BR-02",
         "lookup.status": "matched", "lookup.matches.0.package": "BR-01",
         "records.0.package": "BR-01", "records.0.raw_id": "RR/08",
         "records.1.raw_id": "RR/08", "records.1.package": "BR-02"},
    16: {"records.0.page": 1, "records.0.form": "nit", "records.0.raw_id": "BA/004",
         "records.0.buyer.agency": "Sample Bridges Authority",
         "registry.0.url": "https://infrastructure.example/notices/delta"},
    17: {"registry.1.evidence": _citation("infrastructure", "results"),
         "registry.1.role": "outcome", "registry.0.role": "notice", "records.1.page": 2,
         "records.1.raw_id": "AW/8", "records.1.original.raw_id": "BA/004",
         "records.1.award": "Sample Contractor", "records.0.award": None},
    18: {"records.0.complete_sbd": False, "records.0.form": "short_advertisement",
         "records.0.document_reference": "SBD"},
    19: {"records.0.manifest.0.role": "submission",
         "records.0.manifest.0.url": "https://bids.example/submit",
         "records.0.manifest.0.fetch_allowed": False, "registry.0.role": "notice"},
    20: {"records.0.evidence.Category": dict(raw="Railway works / Track maintenance", cell=_cell(9)),
         "records.0.category": "Railway works / Track maintenance"},
    21: {"lookup.status": "held", "lookup.reason": "missing_zone_code",
         "lookup.matches": [], "records.0.buyer.zone_code": "ECR"},
    22: {"records.0.native_status": "Commercial   Open", "records.0.stage": "commercial_opening",
         "records.1.native_status": "Technically Open", "records.1.stage": "technical_opening"},
    23: {"records.0.buyer.ministry": "Sample Ministry of Works",
         "records.0.buyer.agency": "Sample Bridges Authority", "records.0.buyer.id": "bridges"},
    24: {"records.0.worksites.2.code": "SKI", "records.0.worksites.0.code": "SPJ",
         "records.0.worksites.1.code": "DBG", "records.0.buyer.division": "Samastipur",
         "site_count": 3},
    25: {"records.0.manifest.0.role": "drawing_list",
         "records.0.manifest.0.url": "https://plans.example/bridge/index",
         "records.0.manifest.0.access": "reference_only",
         "records.0.manifest.0.evidence": _cell(6), "records.0.manifest.0.fetch_allowed": False},
    26: {"registry.0.capabilities.documents": None,
         "registry.0.capabilities.discovery": "observed_offline", "registry.0.family": "other"},
}


def _json(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False)


def _field(report, path):
    *parents, last = path.split(".")
    for part in parents:
        report = report[int(part)] if part.isdigit() else report[part]
    return report, int(last) if last.isdigit() else last


class Mismatch(AssertionError):
    """The first discrepancy identifies the failed check."""


def verify(n, report):
    expected = dict(_EXPECTED[n], status="parsed", warnings=[], coverage=None,
                    fetch_allowed=False, publish_allowed=False)
    for path, value in expected.items():
        try:
            obj, key = _field(report, path)
            if _json(obj[key]) != _json(value):
                raise Mismatch(path)
        except (KeyError, TypeError, IndexError) as exc:
            raise Mismatch(path) from exc
    return deepcopy(expected)


def _sibling(panel):
    query = dict(panel["lookup"], package="BR-02")
    return inspect(dict(panel, lookup=query))["lookup"]


def _run(n, panel):
    result = inspect(panel)
    if n == 15:
        result["sibling_lookup"] = _sibling(panel)
    elif n == 13:
        result["match_count"] = len(result["matches"])
    elif n == 24:
        result["site_count"] = len(result["records"][0]["worksites"])
    return result


def _read(page):
    return list(csv.DictReader(StringIO(b64decode(page["capture"]["body_b64"]).decode())))


def _merge(n, panel):
    pages = deepcopy(panel["pages"])
    rows = _read(pages[0])
    if n == 7:
        rows[0]["Work Description"] = "Track renewal at station SPJDBG"
        message = "Collapsed the two route endpoints into one station"
    elif n == 8:
        sale, purchase = rows
        rows = [{k: f"{sale[k]} / {purchase[k]}" if sale[k] != purchase[k] else sale[k]
                 for k in sale}]
        message = "Merged the scrap auction and purchase into one line"
    else:
        rows.extend(_read(pages.pop()))
        message = "Filed the scheme rows under the general state route"
    pages[0]["capture"]["body_b64"] = csv_body(rows)
    return inspect(dict(pages=pages)), message


def _mutate(n, panel, report):
    path = next(iter(_EXPECTED[n]))
    if n in (7, 8, 14):
        return _merge(n, panel)
    damaged = deepcopy(report)
    if n == 15:
        with patch("sector.inspection._package_matches", return_value=True):
            damaged["sibling_lookup"] = _sibling(panel)
        if damaged["sibling_lookup"].get("reason") != "ambiguous":
            raise AssertionError("The control must admit both sibling packages")
        return damaged, "Repeated the BR-02 search without the package key"
    if n in (12, 13, 24, 25):
        target = {12: "registry.1", 13: "matches.0", 24: "records.0.worksites.2",
                  25: "records.0.manifest.0"}[n]
        obj, key = _field(damaged, target)
        del obj[key]
        return damaged, "Removed " + target
    obj, key = _field(damaged, path)
    if n in (2, 10, 11, 22, 23):
        obj[key] = "Commercial Open" if n == 22 else ""
        action = "Normalized the source spelling at " if n == 22 else "Cleared the value at "
        return damaged, action + path
    if n == 26:
        obj[key] = "observed_offline"
        return damaged, "Assigned document capability to a discovery-only route"
    del obj[key]
    action = "Detached evidence from " if n in (1, 5, 6, 9, 17, 20) else "Removed "
    return damaged, action + path


def prove(n):
    panel = fixture(n)
    encoded = _json(panel)
    decision = _run(n, panel)
    expected = verify(n, decision)
    baseline = _json(decision)
    if _json(_run(n, json.loads(encoded))) != baseline:
        raise AssertionError("Replay changed the result")
    damaged, action = _mutate(n, panel, decision)
    if _json(panel) != encoded or _json(decision) != baseline:
        raise AssertionError("Example or baseline was modified")
    try:
        verify(n, damaged)
    except Mismatch as exc:
        if str(exc) != next(iter(_EXPECTED[n])):
            raise AssertionError("Unrelated control failure") from exc
        return dict(case=f"P025.{n:02}", pocket=f"C025.{n - (n > 2):02}",
                    kind="synthetic", fixture=panel, expected=expected, decision=decision,
                    input_sha256=sha256(encoded.encode()).hexdigest(), mutation_detected=action,
                    rejected_field=str(exc), replay="pass", result="pass")
    raise AssertionError("Control escaped validation")
