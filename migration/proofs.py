"""Independent expected facts, operator readbacks and negative controls."""
from copy import deepcopy
import csv
from hashlib import sha256
from io import StringIO
import json

from . import predecessor, reconcile, resolve
from .fixtures import fixture
from .report import digest, encode, render


_OLD = dict(buyer="harbour", source_id="quay", tenant="03")
_NEW = dict(buyer="harbour", source_id="dock", tenant="400")
_BEFORE = "https://quay.example/board/"
_AFTER = "https://dock.example/board/"
_BOQ = "https://quay.example/archive/1/boq.pdf"
_REF = "NIT-01/26"
_WINDOW = dict(start="2026-09-29T10:00:00Z", end="2026-09-29T11:00:00Z", evidence="bulletin-6")
_FIRST = dict(reference=_REF, title="Pier 1 repairs", issued_at="2026-09-28T09:04:00Z",
              seen_at="2026-09-28T09:06:00Z", lag_seconds=120, amendments=[])
_PRIOR = dict(_FIRST, source=_OLD, url=_BEFORE+"1", evidence="quay-page-1")
_NEXT = dict(_FIRST, source=_NEW, url=_AFTER+"1", evidence="dock-page-1")
_ADDED = dict(_NEXT, reference="NIT-02/26", title="Pier 2 repairs", url=_AFTER+"2", evidence="dock-page-2")
_PRIOR_PUBLIC = dict(reference=_REF, title="Pier 1 repairs", official_url=_BEFORE+"1",
                     historical_url=_BEFORE+"1", archive_files=[], amendments=[])
_CURRENT = dict(_PRIOR_PUBLIC, official_url=_AFTER+"1", archive_files=[_BOQ])
_EXTRA = dict(reference="NIT-02/26", title="Pier 2 repairs", official_url=_AFTER+"2",
              historical_url=None, archive_files=[], amendments=[])


def _missing(*references):
    return [dict(reference=ref, reasons=["missing_notice"], missing_amendments=[]) for ref in references]


_EXPECTED = {
    1: {"release": dict(at="2026-09-10T08:00:00Z", notice="Dock board opens in September",
                        evidence="bulletin-5")},
    2: {"maintenance": dict(window=_WINDOW, alert=False, suppressed=True), "routes.old.status": "down",
        "traffic.legacy_slots": 2, "traffic.usable_legacy_slots": 0},
    3: {"maintenance": dict(window=_WINDOW, alert=True, suppressed=False), "as_of": "2026-09-29T11:01:00Z"},
    4: {"prior.source": _OLD, "prior.base": _BEFORE, "prior.status": "retired"},
    5: {"routes.new.base": _AFTER, "routes.new.role": "candidate", "traffic.new_percent": 0},
    6: {"routes.new.verified_owner": False, "routes.new.review.ownership": "claim",
        "routes.new.approved": False, "traffic.new_percent": 0},
    7: {"routes.old.rights.mirror": True, "routes.new.review.terms": "dock-restricted",
        "routes.new.rights.mirror": False, "routes.new.source": _NEW},
    8: {"crosswalk.0": dict(source=_OLD, evidence="quay-register"), "alias.source": _OLD},
    9: {"crosswalk": [dict(source=_OLD, evidence="quay-register"),
                      dict(source=_NEW, evidence="dock-register")]},
    10: {"inventory.0.channel": "archive", "inventory.0.url": _BOQ,
         "inventory.0.source": _OLD, "inventory.0.link_allowed": False, "public.0.archive_files": []},
    11: {"inventory.0.evidence": "boq-check", "inventory.0.review.evidence": "file-review",
         "inventory.0.url": _BOQ, "inventory.0.link_allowed": True, "public.0.archive_files": [_BOQ]},
    12: {"watermark": dict(cutover_at="2026-09-28T17:04:00Z",
                           old=dict(source=_OLD, cursor="L80", at="2026-09-28T17:03:00Z", evidence="quay-export"),
                           new=dict(source=_NEW, cursor="R12", at="2026-09-28T17:04:00Z", evidence="dock-export"))},
    13: {"public": [_PRIOR_PUBLIC], "traffic.new_percent": 0, "traffic.mode": "shadow",
         "queue.0.reasons": ["title"]},
    14: {"continuity.old_count": 20, "continuity.new_count": 18, "continuity.unresolved": 2,
         "queue": _missing("NIT-19/26", "NIT-20/26"), "traffic.new_percent": 0},
    15: {"opportunities": [dict(reference=_REF, status="verified", observations=[_PRIOR, _NEXT]),
                           dict(reference="NIT-02/26", status="new_only", observations=[_ADDED])],
         "public": [_CURRENT, _EXTRA], "routes.old.approved": True, "routes.new.approved": True,
         "continuity.added": ["NIT-02/26"], "continuity.verified": 1, "inventory.0.evidence": "boq-check"},
    16: {"opportunities.0.reference": _REF, "opportunities.1.reference": "NIT-01/26-II",
         "public.1.reference": "NIT-01/26-II", "continuity.added": ["NIT-01/26-II"]},
    17: {"continuity.parity": False, "queue.0.missing_amendments": ["extension"],
         "traffic.new_percent": 0, "public.0.amendments": ["addendum", "extension"]},
    18: {"latency": dict(pairs=3, old_seconds=120, new_seconds=720, delta_seconds=600, regression=True),
         "traffic.holds": ["slower_detection"]},
    19: {"prior.source": _OLD, "prior.approved": True, "prior.base": _BEFORE,
         "traffic.old_percent": 90, "traffic.new_percent": 10, "traffic.held_percent": 0},
    20: {"public": [_CURRENT], "traffic.new_percent": 100},
    21: {"alias": _PRIOR, "public.0.official_url": _AFTER+"1"},
    22: {"traffic.legacy_slots": 7, "traffic.usable_legacy_slots": 7, "traffic.old_percent": 0,
         "traffic.new_percent": 100},
    23: {"traffic.mode": "rollback", "traffic.old_percent": 100, "traffic.new_percent": 0,
         "traffic.rollback_available": True, "alias": _PRIOR, "inventory.0.evidence": "boq-check",
         "public": [dict(_PRIOR_PUBLIC, archive_files=[_BOQ])], "opportunities.0.observations": [_PRIOR, _NEXT]},
    24: {"routes.old.retired_on": "2026-09-30", "routes.old.status": "retired",
         "routes.old.available": False, "traffic.rollback_available": False, "traffic.old_percent": 0,
         "traffic.legacy_slots": 0, "traffic.usable_legacy_slots": 0, "traffic.held_percent": 100,
         "traffic.holds": ["prior_retired", "no_recovery_budget"]},
    25: {"continuity": dict(old_count=20, new_count=18, verified=18, unresolved=2, added=[],
                            legacy_covered=False, parity=False), "queue": _missing("NIT-02/26", "NIT-12/26")},
    26: {"backfill": dict(source=_OLD, start="2026-09-28T13:00:00Z", end="2026-09-28T17:00:00Z",
                          scheduled=True, evidence="observer-log"), "traffic.new_percent": 0},
}


def _read(table):
    """Rebuild the operator facts from the emitted CSV, including empty arrays."""
    lists = {"opportunities", "public", "inventory", "queue", "crosswalk"}
    result = {}
    for row in csv.DictReader(StringIO(table.decode())):
        key = row["section"]
        value = json.loads(row["detail_json"])
        if key in lists:
            bucket = result.setdefault(key, [])
            if value != []:
                bucket.append(value)
        else:
            if key in result:
                raise AssertionError("Repeated section")
            result[key] = value
    return result


def verify(n, decision):
    report = _read(render(decision))
    if encode(report) != encode(decision):
        raise AssertionError("Incomplete operator comparison")
    report.update(prior=predecessor(report), alias=resolve(report, _OLD, _REF))
    for path, expected in _EXPECTED[n].items():
        actual = report
        try:
            for key in path.split("."):
                actual = actual[int(key)] if key.isdigit() else actual[key]
        except (IndexError, KeyError, TypeError) as exc:
            raise AssertionError(f"Missing {path}") from exc
        if encode(actual) != encode(expected):
            raise AssertionError(f"Unexpected {path}")
    return deepcopy(_EXPECTED[n])


_REMOVE = {
    1: "release.at", 2: "maintenance.window", 3: "maintenance.alert", 5: "routes.new.role",
    8: "crosswalk.0.source.tenant", 9: "crosswalk.1.evidence", 10: "inventory.0.channel",
    11: "inventory.0.evidence", 12: "watermark.old.cursor", 18: "latency.regression",
    20: "public.0.historical_url", 22: "traffic.legacy_slots", 23: "opportunities.0.observations.0.evidence",
    24: "routes.old.retired_on", 26: "backfill.start",
}


def corrupt(n, panel, result):
    damaged = json.loads(encode(result))
    if n in _REMOVE:
        path = _REMOVE[n]
        *keys, last = path.split(".")
        parent = damaged
        for key in keys:
            parent = parent[int(key)] if key.isdigit() else parent[key]
        del parent[last]
        return damaged, f"Removed {path} from the operator report and checked its evidence"
    if n in (4, 19):
        del damaged["routes"]["new"]["predecessor"]
        return damaged, "Dropped the replacement's predecessor and repeated the historical route lookup"
    if n == 6:
        damaged["routes"]["new"]["verified_owner"] = True
        return damaged, "Credited an unauthenticated takeover claim as publisher evidence"
    if n == 7:
        damaged["routes"]["new"]["rights"]["mirror"] = True
        return damaged, "Replaced the scoped mirror refusal with a general reuse grant"
    if n == 13:
        damaged["public"][0]["title"] = ""
        return damaged, "Erased the preserved title during a shadow discrepancy"
    if n in (14, 16, 25):
        merged = deepcopy(panel)
        side, index = {14: ("old", 19), 16: ("new", 1), 25: ("old", 11)}[n]
        rows = merged[side]["notices"]
        other = rows.pop(index)
        target = rows[1] if n == 25 else rows[-1]
        target["evidence"] += "-" + other["evidence"]
        return reconcile(merged), f"Collapsed {other['reference']} into {target['reference']} before comparison"
    if n == 15:
        origins = damaged["opportunities"][0]["observations"]
        origins.append(deepcopy(origins[0]))
        return damaged, "Duplicated a legacy observation on the shared invitation and checked cardinality"
    if n == 17:
        damaged["continuity"]["parity"] = True
        return damaged, "Reversed the parity decision and reread the operator comparison"
    if n == 21:
        damaged["opportunities"][0]["observations"].pop(0)
        return damaged, "Removed the legacy observation and retried its namespaced lookup"
    raise AssertionError("Missing migration control")


def prove(n):
    panel = fixture(n)
    frozen = encode(panel)
    result = reconcile(panel)
    expected = verify(n, result)
    if n == 23:
        active = reconcile(dict(panel, mode="switch"))
        if active["traffic"]["new_percent"] != 100 or result["traffic"]["old_percent"] != 100:
            raise AssertionError("Rollback did not switch routes")
        for key in ("opportunities", "inventory", "watermark"):
            if encode(result[key]) != encode(active[key]):
                raise AssertionError("Lost prior evidence on rollback")
    replay = json.loads(frozen)
    if encode(panel) != frozen or encode(reconcile(replay)) != encode(result):
        raise AssertionError("Unstable or destructive comparison")
    for name in ("old", "new"):
        replay[name]["notices"].reverse()
        for item in replay[name]["notices"]:
            item["amendments"].reverse()
    if render(reconcile(replay)) != render(result):
        raise AssertionError("Order changed the comparison")
    mutant, description = corrupt(n, panel, result)
    try:
        verify(n, mutant)
    except AssertionError:
        return dict(kind="synthetic", case=f"P020.{n:02}", pocket=f"C020.{n-(n > 4):02}",
                    fixture=panel, expected=expected, input_sha256=digest(panel), decision=result,
                    csv_sha256=sha256(render(result)).hexdigest(), replay="pass",
                    mutation_detected=description, result="pass")
    raise AssertionError("Missed a migration defect")
