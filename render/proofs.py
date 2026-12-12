"""Explicit expected observations and damaging controls for synthetic recordings."""
from copy import deepcopy
from hashlib import sha256
import json

from . import _inspect, inspect
from .fixtures import fixture
from .session import Session


_TITLE = [{"cells": ["Ferry ropes"], "href": None}]
_HREF = "https://wharf.example/public/notices/QA_007"
_PARTIAL = "8c5a3f053ae5f80dbb73f8d234a6dfae9fcd1982dca34fc8ba1ae98260a33a36"

# j0 and j1 select the first and second jobs in the report.
_FACTS = {
    1: {"j0.status": "complete", "j0.requests": 1, "j1.status": "blocked",
        "j1.reason": "route", "j1.requests": 0, "j1.processed": []},
    2: {"j0.trace": ["view"], "j0.status": "blocked", "j0.reason": "submission",
        "j0.processed": ["click", "click"], "j0.rows": []},
    3: {"j0.context": "context-1", "j1.context": "context-2",
        "j0.source_key": "wharf-east", "j1.source_key": "wharf-west",
        "j0.controls": {"year": "2025"}, "j1.controls": {}, "j0.disposed": True,
        "j1.disposed": True, "success": "2/2"},
    4: {"j0.trace": ["permission-withheld"], "j0.status": "complete"},
    5: {"j0.trace": ["asset-read", "resource-blocked"], "j0.requests": 3, "j0.status": "complete"},
    6: {"j0.reason": "request-budget", "j0.status": "terminated", "j0.requests": 2,
        "j0.trace": ["asset-read"], "j0.rows": [], "j0.disposed": True},
    7: {"j0.status": "incomplete", "j0.reason": "timeout", "j0.count": None, "j0.rows": []},
    8: {"j0.admitted_at_ms": 30, "j0.frames.0.state": "waiting", "j0.frames.1.state": "ready",
        "j0.rows": _TITLE, "j0.status": "complete"},
    9: {"j0.consent": "essential", "j0.status": "complete", "j0.rows": _TITLE},
    10: {"j0.status": "paused", "j0.reason": "challenge", "j0.rows": [],
         "j0.processed": ["document", "document"], "j0.frames.1.state": "blocked"},
    11: {"j0.status": "paused", "j0.reason": "sign-in", "j0.details": "restricted",
         "j0.rows": [{"cells": ["Ferry ropes"], "href": _HREF}], "j0.count": 1,
         "j0.processed": ["document", "document"], "j0.frames.1.state": "blocked"},
    12: {"j0.status": "incomplete", "j0.reason": "unsupported-control",
         "j0.unsupported": ["date"], "j0.count": None},
    13: {"j0.reason": "loading", "j0.status": "incomplete", "j0.count": None, "j0.rows": []},
    14: {"j0.locale": "hi", "j0.controls.locale": "hi",
         "j0.rows": [{"cells": ["नाव की रस्सी"], "href": None}]},
    15: {"j0.controls.year": "2024", "j0.status": "complete"},
    16: {"j0.rows": _TITLE, "j0.count": 1},
    17: {"j0.rows.0.href": _HREF, "j0.details": "links-only"},
    18: {"j0.trace": ["download-blocked"], "j0.requests": 1, "j0.status": "complete"},
    19: {"j0.status": "blocked", "j0.reason": "submission", "j0.processed": ["focus"],
         "j0.trace": [], "j0.rows": []},
    20: {"j0.trace": ["headers-discarded"], "j0.status": "complete"},
    21: {"j0.status": "terminated", "j0.reason": "memory-budget", "j0.frames": [],
         "j0.disposed": True, "j0.processed": ["memory"]},
    22: {"j0.reason": "timeout", "j0.context": "context-1", "j0.disposed": True,
         "j1.context": "context-2", "j1.status": "complete", "j1.rows": _TITLE},
    23: {"j0.trace": ["notice-dismissed"], "j0.status": "complete", "j0.rows": _TITLE},
    24: {"j0.status": "partial", "j0.reason": "missing-final-marker", "j0.count": None,
         "j0.frames.0.sha256": _PARTIAL, "j0.frames.0.state": "partial"},
    25: {"success": "20/25", "attempted": 25, "complete": 20},
    26: {"retirement.eligible": True, "retirement.matched": True,
         "retirement.source_key": "wharf-east", "retirement.revision": "rules-8",
         "retirement.url": "https://wharf.example/public/archive",
         "retirement.feed": "https://wharf.example/public/feed", "success": "2/2"},
}
_DROP = {
    1: "j1.status", 2: "j0.reason", 5: "j0.trace", 7: "j0.status",
    9: "j0.consent", 10: "j0.status", 12: "j0.unsupported", 13: "j0.count",
    14: "j0.locale", 15: "j0.controls.year", 16: "j0.rows", 18: "j0.trace",
    19: "j0.processed", 20: "j0.trace", 21: "j0.disposed", 22: "j1.context",
    23: "j0.trace", 26: "retirement.eligible",
}


def _freeze(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False)


def _parent(record, path):
    *parts, key = path.split(".")
    for part in parts:
        if part in ("j0", "j1"):
            record = record["jobs"][int(part[1])]
        elif part.isdigit():
            record = record[int(part)]
        else:
            record = record[part]
    return record, key


def verify(n, decision):
    try:
        for path, expected in _FACTS[n].items():
            obj, key = _parent(decision, path)
            if _freeze(obj[key]) != _freeze(expected):
                raise AssertionError(f"Unexpected observation at {path}")
        jobs = decision["jobs"]
        if n == 25 and (len(jobs) != 25 or
                        sum(row["status"] == "complete" for row in jobs) != 20):
            raise AssertionError("Population mismatch")
        for forbidden in ("?session=", "synthetic-session", "Cookie", "After boundary"):
            if forbidden in _freeze(decision):
                raise AssertionError("Retained a restricted value")
    except (IndexError, TypeError, KeyError) as exc:
        raise AssertionError("Missing observation") from exc
    return deepcopy(_FACTS[n])


def corrupt(n, panel, decision):
    # Changed policy variants execute only in these in-memory, synthetic trials.
    def trial(cls):
        return _inspect(panel, False, lambda rule, job, browser: cls(job, rule).run())

    if n == 3:
        merged = deepcopy(panel)
        first, second = merged["jobs"]
        first["events"].extend(second["events"])
        merged["jobs"] = [first]
        return inspect(merged), "Combined both tenants in one context before reading"
    if n == 4:
        class Granted(Session):
            def permission(self, event):
                self.out["trace"].append("permission-granted")
        return trial(Granted), "Granted the same location request in the session reader"
    if n == 6:
        class Unbounded(Session):
            def resource(self, event):
                self.out["trace"].append("asset-read")
                self.out["requests"] += 1
        return trial(Unbounded), "Dispatched both assets before checking the request ceiling"
    if n == 8:
        class Immediate(Session):
            def admit(self, state):
                return True
        return trial(Immediate), "Dispatched extraction at table boot without a completion check"
    if n == 11:
        class Public(Session):
            def access(self, prompt):
                terminal = super().access(prompt)
                if prompt == "sign-in":
                    self.out["details"] = "public"
                return terminal
        return trial(Public), "Applied a public default to sign-in details on the same listing"
    damaged = deepcopy(decision)
    if n == 17:
        damaged["jobs"][0]["rows"][0]["href"] = ""
        return damaged, "Emptied the preserved public detail URL"
    if n == 24:
        del damaged["jobs"][0]["frames"][0]["sha256"]
        return damaged, "Detached the partial table from its recorded source digest"
    if n == 25:
        damaged["attempted"] = damaged["complete"]
        damaged["success"] = f'{damaged["complete"]}/{damaged["attempted"]}'
        return damaged, "Used only completed jobs as the denominator"
    path = _DROP[n]
    obj, key = _parent(damaged, path)
    del obj[key]
    return damaged, f"Removed {path} from the observation"


def prove(n):
    panel = fixture(n)
    frozen = _freeze(panel)
    decision = inspect(panel)
    expected = verify(n, decision)
    if _freeze(panel) != frozen or _freeze(inspect(json.loads(frozen))) != _freeze(decision):
        raise AssertionError("Input drift or failed replay")
    mutant, description = corrupt(n, json.loads(frozen), decision)
    try:
        verify(n, mutant)
    except AssertionError:
        return dict(kind="synthetic", case=f"P017.{n:02}", pocket=f"C017.{n - int(n > 10):02}",
                    fixture=panel, input_sha256=sha256(frozen.encode()).hexdigest(),
                    expected=expected, decision=decision, replay="pass",
                    mutation_detected=description, result="pass")
    raise AssertionError("Undetected render mutation")
