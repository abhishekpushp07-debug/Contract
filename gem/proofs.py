"""Independent case expectations, targeted controls and fresh replay."""
from base64 import b64decode
from copy import deepcopy
from hashlib import sha256
import json

from .fixtures import fixture, source
from .inspect import inspect
from .reader import encode


_O = "opportunities.0."
_H = _O + "history.0."
_L = _O + "history.1."
_D = _H + "documents.0."
_C = "2026-05-15T15:00:00+05:30"
_N = "GEM/2026/B/12345"
_EXPECTED = {
    1: {"sources.0.permission_ref": "Offline review grant 17", "sources.0.channel": "gem",
        "sources.0.url": "https://gem.example/bids", "fetch_allowed": False},
    2: {_H+"listing_class": "global", _O+"views": ["global"]},
    3: {"opportunity_count": 2, _O+"kind": "bid", _O+"number": _N,
        "opportunities.1.kind": "reverse_auction", "opportunities.1.number": "GEM/2026/R/12345"},
    4: {_H+"number": _N, _O+"number": _N},
    5: {_O+"lookup": "GEM/2026/B/0012345", _H+"number": "GEM/2026/B/0012345"},
    6: {_H+"department": "Pumping Division", _H+"ministry": "Water Ministry"},
    7: {_H+"organization": "Example Pumps PSU"},
    8: {_H+"office": "Patna", _H+"worksite": "Buxar"},
    9: {_H+"consignees.0.location": "Gaya", _H+"office": "Patna"},
    10: {_H+"closes_at": _C, "sources.0.processed_at": "2026-05-03T07:20:00Z"},
    11: {_H+"opens_at": "2026-05-16T11:00:00+05:30", _H+"closes_at": _C},
    12: {_H+"evidence.status": dict(table="gem", row=1, column=4), _H+"status": "Awarded",
         _H+"source": 0, "sources.0.channel": "gem"},
    13: {_H+"evidence.documents": dict(table="gem", row=1, column=3),
         _D+"kind": "bid_pdf", _D+"url": "https://gem.example/bid.pdf", _D+"contents_verified": False},
    14: {_H+"documents.1.kind": "annexure", _H+"documents.1.label": "Service levels",
         _H+"documents.1.url": "https://gem.example/sla.pdf", _D+"kind": "bid_pdf"},
    15: {_D+"number": _N, _D+"kind": "amendment", _D+"label": "Corrigendum 1",
         _D+"effective_at": None, _H+"listed_at": "2026-05-01T08:00:00Z"},
    16: {_L+"specification.evidence": dict(page=3, pages=4, basis="caller_page_review",
             document=1, url="https://gem.example/minimum.pdf",
             sha256="8956046245887f387b01dd89c8a02121856151d895ad0646a56f489230741fa8"),
         _L+"specification.version": "B", _L+"specification.minimum": "15 litres",
         _H+"specification.version": "A", _H+"specification.minimum": "10 litres",
         _O+"material_revisions.0.fields": ["specification"]},
    17: {_H+"consignees": [dict(location="Gaya", quantity=20), dict(location="Buxar", quantity=30)]},
    18: {_H+"consignees.0.quantity": 20, _H+"consignees.1.quantity": 30,
         _H+"consignees.0.location": "Gaya", _H+"consignees.1.location": "Buxar"},
    19: {_H+"search_lag_seconds": 720, _H+"issuer_published_at": "2026-05-03T10:00:00+05:30",
         _H+"search_visible_at": "2026-05-03T04:42:00Z", "sources.0.processed_at": "2026-05-03T07:20:00Z"},
    20: {_O+"views": ["domestic", "global"], "opportunity_count": 1,
         _H+"listing_class": "domestic", _L+"listing_class": "global", _O+"comparisons": []},
    21: {_O+"material_revisions": [], _O+"comparisons.0.outcome": "unchanged",
         _H+"closes_at": _C, _L+"closes_at": _C,
         "sources.0.observed_at": "2026-05-03T06:00:00Z", "sources.1.observed_at": "2026-05-04T06:00:00Z"},
    22: {_L+"source": 1, _H+"source": 0, _H+"number": _N, _L+"number": _N, "opportunity_count": 1,
         "sources.0.channel": "gem", "sources.1.channel": "cppp", _O+"comparisons": []},
    23: {_D+"visibility": "restricted", _D+"access": "bidder_only", _D+"fetch_allowed": False,
         _D+"url": None, _D+"label": "Eligible bidder file"},
    24: {_H+"pdf_closing.evidence": dict(document=1, page=2, pages=8, url="https://gem.example/bid.pdf",
                                        sha256="b"*64, basis="caller_page_review"),
         _H+"closes_at": None, _H+"pdf_closing.closes_at": _C},
    25: {"sample.denominator": 5, "sample.numerator": 4, "sample.fraction": "4/5",
         "sample.missing": ["GEM/2026/B/405"], "sample.evidence": "Independent bid register page 5"},
    26: {"coverage.unverified": ["bid_pdf", "annexure", "specification", "amendment", "attachment",
                                 "bidder_only", "rate_schedule", "drawing"],
         "coverage.live": None, "coverage.references": {"bid_pdf": 1}},
}


def _at(obj, path):
    *parts, key = path.split(".")
    for part in parts:
        obj = obj[int(part)] if part.isdigit() else obj[part]
    return obj, int(key) if key.isdigit() else key


def verify(n, report):
    for path, expected in _EXPECTED[n].items():
        try:
            parent, key = _at(report, path)
            value = parent[key]
        except (KeyError, IndexError, TypeError) as error:
            raise AssertionError(path) from error
        if encode(value) != encode(expected):
            raise AssertionError(path)
    return deepcopy(_EXPECTED[n])


def corrupt(n, panel, report):
    """The first expected path is the fact under attack in each case."""
    target = next(iter(_EXPECTED[n]))
    trial = deepcopy(panel)
    if n in (3, 8, 17, 22):
        registers = [json.loads(b64decode(s["capture"]["body_b64"]))["rows"] for s in trial["sources"]]
        rows = registers[0]
        first = rows[0]
        if n == 3:
            by_tail = {}
            for row in rows:
                by_tail.setdefault(row["number"].split("/")[-1], row)
            rows = list(by_tail.values())
            description = "Collapsed a bid and auction by their shared numeric tail"
        elif n == 8:
            first["office"] += " / " + first.pop("worksite")
            description = "Combined the office and worksite into one office before inspection"
        elif n == 17:
            sites = first["consignees"]
            first["consignees"] = [dict(location=" / ".join(s["location"] for s in sites),
                                        quantity=sum(s["quantity"] for s in sites))]
            description = "Replaced the delivery locations with one combined record before inspection"
        else:
            by_number = {}
            for register in registers:
                for row in register:
                    by_number.setdefault(row["number"], row)
            rows = list(by_number.values())
            description = "Merged the mirror and GeM registers by number before inspection"
        trial["sources"] = [source(*rows)]
        return inspect(trial), description
    if n == 25:
        trial["sample"]["numbers"] = report["sample"]["matched"].copy()
        return inspect(trial), "Recalculated recall using only the matched subset as the population"
    altered = deepcopy(report)
    obj, key = _at(altered, target)
    if n in (2, 4):
        obj[key] = ""
        return altered, f"Emptied {target}"
    if n in (10, 11):
        obj[key] = report["sources"][0]["processed_at"]
        return altered, f"Replaced {target} with the processing clock"
    if n == 23:
        obj.update(visibility="public", access="public")
        return altered, "Applied default public visibility to the same bidder-only attachment"
    if n == 26:
        obj[key].remove("rate_schedule")
        obj["verified"] = ["rate_schedule"]
        return altered, "Defaulted an untested rate schedule to verified"
    if n == 14:
        del altered["opportunities"][0]["history"][0]["documents"][1]
        return altered, "Removed the service-level annexure, leaving the bid PDF"
    del obj[key]
    verb = "Detached evidence at" if n in (1, 12, 13, 16, 24) else "Removed"
    return altered, f"{verb} {target}"


def prove(n):
    panel = fixture(n)
    frozen = encode(panel)
    result = inspect(panel)
    expected = verify(n, result)
    baseline = encode(result)
    if encode(inspect(json.loads(frozen))) != baseline:
        raise AssertionError("Unstable GeM replay")
    mutant, description = corrupt(n, panel, result)
    if encode(panel) != frozen or encode(result) != baseline:
        raise AssertionError("Control changed the original evidence")
    try:
        verify(n, mutant)
    except AssertionError as error:
        if str(error) != next(iter(expected)):
            raise AssertionError("Wrong control failure") from error
        return dict(kind="synthetic", case=f"P023.{n:02}", pocket=f"C023.{n-(n > 4):02}",
                    fixture=panel, input_sha256=sha256(frozen.encode()).hexdigest(),
                    decision=result, expected=expected, result="pass", replay="pass",
                    mutation_detected=description, rejected_field=str(error))
    raise AssertionError("GeM control was accepted")
