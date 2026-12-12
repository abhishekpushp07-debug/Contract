"""Check observed history against independent expectations, replay and damage it."""
from copy import deepcopy
from hashlib import sha256
import json

from . import _play, revalidate
from .fixtures import fixture, materialize
from .store import ValidatorStore


_ORIGINAL = "629e5cf483235287b24efe9427d78acfb9034194a2ca96b11c06d0dea4bf98fd"
_AMENDED = "e1e77f48107810b03c56e865768eb087dc0bbea19229c0b71cd8d1b572126759"
_EN = "65659145569b894bd67d06e685509c2decc5b2ac5e18700c085a253506b0fb75"
_HI = "8d129819b5d4873fe5c7639adad79452f95838fc5d2c0c5c8a6fe38e809f0a48"
_SHEET = "37ee7830994a37189ca5cf85e5f81a8abe238112beb2c73c1886cf39de40760b"
_REVISED = "ab507a27ad97d24c14ff9661b46f140a149e07b3c077fa115b56bcc1173ee947"
_LARGE = "e18ce29e9011ad5c6d5c267a057163ac7c28025dd40112a23a99aeee81af9b05"
_FERRY_KEY = "be98ac66bbfbd8f0f3363f63574fd403176842343aaaa4e298849f8c26448277"
_TAG = '"NIT-007"'
_INITIAL = "2026-04-01T00:00:00Z"
_FOLLOW = "2026-04-01T01:00:00Z"
_ROUTE = "https://bids.example/public/notice"
_MODIFIED = "Tue, 31 Mar 2026 18:00:00 GMT"

# Explicit facts from the original examples. r0 and r1 address the two variants.
_FACTS = {
    1: {"r0.current.etag": '"Notice,Rev-007"'},
    2: {"r0.current.etag": 'W/"rev-007"', "checks.1.conditional.If-None-Match": 'W/"rev-007"'},
    3: {"r0.current.last_modified": _MODIFIED, "r0.next.conditional.If-Modified-Since": _MODIFIED},
    4: {"r0.request.accept-language": "en", "r1.request.accept-language": "hi",
        "r0.current.vary": ["accept-language"], "r1.current.vary": ["accept-language"],
        "r0.current.sha256": _EN, "r1.current.sha256": _HI},
    5: {"r0.url": _ROUTE, "r1.url": _ROUTE, "r0.request.accept": "application/pdf",
        "r1.request.accept": "*/*", "r0.next.conditional.If-None-Match": _TAG,
        "r1.next.conditional.If-None-Match": '"alternative"'},
    6: {"checks.1.conditional.If-None-Match": _TAG, "checks.0.accepted.etag": _TAG},
    7: {"checks.1.status": 304, "checks.1.result": "reused", "r0.current.sha256": _ORIGINAL,
        "checks.1.previous_sha256": _ORIGINAL, "r0.current.checked_at": _FOLLOW,
        "r0.current.full_at": _INITIAL, "r0.current.size": 24},
    8: {"checks.0.result": "orphan", "checks.0.recheck": "full",
        "r0.current": None, "r0.next.conditional": {}, "r0.next.mode": "full"},
    9: {"checks.1.result": "changed", "r0.versions.0.sha256": _ORIGINAL,
        "r0.versions.1.sha256": _AMENDED, "r0.current.sha256": _AMENDED},
    10: {"checks.1.result": "empty", "r0.current.mime": "application/pdf",
         "r0.current.sha256": _ORIGINAL, "r0.current.checked_at": _INITIAL},
    11: {"checks.1.result": "unchanged", "checks.0.current_sha256": _ORIGINAL,
         "checks.1.current_sha256": _ORIGINAL, "r0.current.etag": '"renamed"'},
    12: {"checks.1.status": 500, "checks.1.previous_sha256": _ORIGINAL,
         "historical_sha256": _ORIGINAL, "r0.current.sha256": _ORIGINAL},
    13: {"checks.1.result": "content_class_mismatch", "checks.1.inspected_mime": "text/html",
         "checks.1.expected_mime": "application/pdf", "r0.current.sha256": _ORIGINAL},
    14: {"checks.0.expected_size": 1_000_000, "checks.0.received_size": 800_000,
         "checks.0.result": "incomplete", "r0.current": None},
    15: {"checks": [{"result": "excluded", "checked_at": _INITIAL, "status": 200}],
         "representations": []},
    16: {"r0.source_key": "ferry", "r0.url": _ROUTE, "r0.next.due": True,
         "r0.current.fresh_until": "2026-04-01T00:10:00Z", "as_of": _FOLLOW},
    17: {"r0.current.server_date": "Thu, 01 Apr 2027 00:00:00 GMT",
         "r0.current.fresh_until": _FOLLOW, "r0.next.due": True},
    18: {"r0.current.server_date": "Tue, 31 Mar 2026 23:59:58 GMT",
         "r0.current.checked_at": _INITIAL},
    19: {"r0.current.published_at": "2026-03-01T00:00:00Z", "r0.current.checked_at": _INITIAL,
         "r0.publication_age_seconds": 2678400, "r0.check_age_seconds": 0},
    20: {"r0.next.reason": "missing_validator", "checks.1.conditional": {},
         "checks.1.result": "unchanged", "checks.1.current_sha256": _ORIGINAL},
    21: {"checks.1.result": "reused", "checks.2.plan_reason": "periodic",
         "checks.2.conditional": {}, "checks.2.result": "changed",
         "checks.2.previous_sha256": _ORIGINAL, "r0.current.sha256": _AMENDED,
         "r0.versions.1.sha256": _AMENDED, "r0.current.etag": _TAG},
    22: {"checks.0.accepted.etag": _TAG, "checks.1.accepted.etag": '"edition-2"',
         "checks.2.accepted.etag": '"edition-3"', "checks.1.result": "unchanged",
         "checks.2.result": "unchanged", "checks.1.etag_changed_same_bytes": True,
         "checks.2.etag_changed_same_bytes": True, "r0.current.sha256": _ORIGINAL,
         "r0.byte_revision_count": 1, "r0.versions.0.sha256": _ORIGINAL},
    23: {"r0.url": "https://bids.example/public/quantities.xml",
         "checks.0.current_sha256": _SHEET, "checks.1.previous_sha256": _SHEET,
         "checks.1.result": "changed", "checks.1.current_sha256": _REVISED,
         "r0.current.sha256": _REVISED, "r0.current.full_at": _FOLLOW,
         "r0.byte_revision_count": 2,
         "r0.versions": [dict(sha256=_SHEET, first_seen=_INITIAL, mime="application/vnd.ms-excel", size=293),
                         dict(sha256=_REVISED, first_seen=_FOLLOW, mime="application/vnd.ms-excel", size=293)]},
    24: {"checks.0.received_size": 4_000_000, "checks.0.current_sha256": _LARGE,
         "checks.1.status": 304, "checks.1.result": "reused", "checks.1.current_sha256": _LARGE,
         "checks.1.estimated_avoided_body_bytes": 4_000_000, "estimated_avoided_body_bytes": 4_000_000},
    25: {"checks.0.accepted.etag": _TAG, "checks.1.accepted.etag": _TAG,
         "checks.1.status": 200, "checks.1.result": "changed",
         "checks.1.previous_sha256": _ORIGINAL, "checks.1.current_sha256": _AMENDED,
         "checks.1.validator_conflict": dict(etag=_TAG, strength="strong", previous_full_at=_INITIAL),
         "r0.byte_revision_count": 2, "r0.current.sha256": _AMENDED},
    26: {"as_of": "2026-04-01T04:00:00Z", "r0.source_key": "ferry", "r0.url": _ROUTE,
         "r0.key": _FERRY_KEY, "checks.0.key": _FERRY_KEY, "r0.current.checked_at": _INITIAL,
         "r0.current.sha256": _ORIGINAL, "r0.next.due": True, "r1.source_key": "harbour",
         "r1.url": _ROUTE, "checks.2.result": "reused", "r1.next.due": False,
         "stale_by_source": {"ferry": [dict(key=_FERRY_KEY, url=_ROUTE, sha256=_ORIGINAL,
                                           reason="expired", checked_at=_INITIAL,
                                           fresh_until=_FOLLOW, overdue_seconds=10800)]}},
}

_OMIT = {
    1: "r0.current.etag", 3: "r0.current.last_modified", 4: "r1.request.accept-language",
    8: "checks.0.recheck", 9: "r0.versions.1.sha256", 10: "r0.current.sha256",
    13: "checks.1.result", 14: "checks.0.result", 16: "r0.source_key",
    17: "r0.current.fresh_until", 20: "checks.1.current_sha256",
    25: "checks.1.validator_conflict", 26: "r0.source_key",
}
_REPLACE = {
    2: ("checks.1.conditional.If-None-Match", '"rev-007"'),
    6: ("checks.1.conditional.If-None-Match", ""),
    7: ("r0.current.checked_at", "2026-04-01T02:00:00Z"),
    11: ("checks.1.current_sha256", _AMENDED),
    18: ("r0.current.server_date", ""),
    21: ("r0.current.sha256", _ORIGINAL),
    23: ("r0.versions.1.sha256", _SHEET),
}


def _freeze(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False)


def _parent(report, path):
    *parts, key = path.split(".")
    for part in parts:
        if part in ("r0", "r1"):
            report = report["representations"][int(part[1])]
        else:
            report = report[int(part)] if part.isdigit() else report[part]
    return report, key


def verify(n, decision):
    try:
        for path, expected in _FACTS[n].items():
            obj, key = _parent(decision, path)
            if _freeze(obj[key]) != _freeze(expected):
                raise AssertionError(f"Unexpected value at {path}")
        variants = decision["representations"]
        if n in (4, 5) and variants[0]["key"] == variants[1]["key"]:
            raise AssertionError("Coalesced variants")
        if n == 15 and ("transient-only" in _freeze(decision) or "accepted" in decision["checks"][0]):
            raise AssertionError("Retained restricted metadata")
        if n in (7, 10, 11, 12, 13, 20, 22) and len(variants[0]["versions"]) != 1:
            raise AssertionError("Spurious version")
        if n >= 22:
            # Checks must still be bound to the specific reviewed representations.
            keys = [item["key"] for item in variants]
            expected_keys = [keys[0]] * (3 if n == 22 else 2)
            if n == 26:
                expected_keys = [keys[0], keys[1], keys[1]]
            if (len(keys) != len(set(expected_keys))
                    or [c["key"] for c in decision["checks"]] != expected_keys):
                raise AssertionError("Detached or duplicated observation")
    except (KeyError, IndexError, TypeError) as exc:
        raise AssertionError("Missing history observation") from exc
    return deepcopy(_FACTS[n])


def exercise(n, recipe, drop_binding=False):
    panel = materialize(recipe)
    if n != 12:
        return revalidate(panel)
    store = _play(panel)
    report = store.report(panel["as_of"])
    check = report["checks"][1]
    if drop_binding:
        del check["previous_sha256"]
    # Read the predecessor by its binding, never fall back to the current body.
    try:
        previous = store.read(check["key"], check["previous_sha256"])
    except KeyError:
        report["historical_sha256"] = None
    else:
        report["historical_sha256"] = sha256(previous).hexdigest()
    return report


def corrupt(n, recipe, decision):
    if n == 5:
        class Merged(ValidatorStore):
            def _select(self, source_key, url, request):
                return super()._select(source_key, url, {})

        merged = _play(materialize(recipe), Merged).report(recipe["as_of"])
        if len(merged["representations"]) != 1:
            raise AssertionError("Failed to combine representations")
        return merged, "Combined the two negotiations before lookup"
    if n == 12:
        return exercise(n, recipe, True), "Removed the predecessor before the historical lookup"
    if n == 15:
        class DisregardPolicy(ValidatorStore):
            def observe(self, **step):
                # Deliberate defect in this one synthetic reader only.
                step["headers"] = dict(step["headers"])
                del step["headers"]["Cache-Control"]
                return super().observe(**step)

        stored = _play(materialize(recipe), DisregardPolicy).report(recipe["as_of"])
        if not stored["representations"][0]["versions"]:
            raise AssertionError("Failed to reverse the storage decision")
        return stored, "Replayed the same input with no-store incorrectly allowed"
    if n == 19:
        conflated = deepcopy(recipe)
        step = conflated["steps"][0]
        step["published_at"] = step["checked_at"]
        return exercise(n, conflated), "Conflated publication with checking before computing both ages"
    damaged = deepcopy(decision)
    if n == 22:
        versions = damaged["representations"][0]["versions"]
        versions.append(deepcopy(versions[0]))
        return damaged, "Duplicated the sole byte revision in the version history"
    if n == 24:
        del damaged["estimated_avoided_body_bytes"]
        del damaged["checks"][1]["estimated_avoided_body_bytes"]
        return damaged, "Removed the avoided byte estimate from the check and total"
    if n in _OMIT:
        path = _OMIT[n]
        obj, key = _parent(damaged, path)
        del obj[key]
        return damaged, f"Removed {path}"
    path, replacement = _REPLACE[n]
    obj, key = _parent(damaged, path)
    obj[key] = replacement
    return damaged, f"Replaced {path} with {replacement!r}"


def prove(n):
    recipe = fixture(n)
    frozen = _freeze(recipe)
    decision = exercise(n, recipe)
    expected = verify(n, decision)
    if _freeze(recipe) != frozen or _freeze(exercise(n, json.loads(frozen))) != _freeze(decision):
        raise AssertionError("Input drift or failed replay")
    mutant, description = corrupt(n, json.loads(frozen), decision)
    try:
        verify(n, mutant)
    except AssertionError:
        return dict(kind="synthetic", case=f"P015.{n:02}", pocket=f"C015.{max(1, n-1):02}",
                    fixture=recipe, input_sha256=sha256(frozen.encode()).hexdigest(),
                    expected=expected, decision=decision, replay="pass",
                    mutation_detected=description, result="pass")
    raise AssertionError("Missed a revalidation mutation")
