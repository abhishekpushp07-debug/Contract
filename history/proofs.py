"""Independent observations, replay and isolated fault injection."""
from contextlib import closing
from copy import deepcopy
from hashlib import sha256
import json
import sqlite3

from . import Importer, import_history
from .fixtures import fixture
from .journal import Reader


_LIVE = [
    {"id": "lift", "kind": "notice", "revision": 1, "slot": 1, "visible_at": "2026-07-05T00:03:00Z"},
    {"id": "bridge", "kind": "extension", "revision": 2, "slot": 2, "visible_at": "2026-07-05T00:06:00Z"},
]
_FACTS = {
    1: {"start": "2026-07-01", "windows.0.query_start": "2026-07-01",
        "windows.0.reads.0.excluded": 1, "ids": ["open"]},
    2: {"retention_floor": "2026-07-03", "start": "2026-07-03", "windows.0.query_start": "2026-07-03",
        "end": "2026-10-01", "ids": ["allowed"]},
    3: {"dates": [[f"2026-07-{i:02}", f"2026-07-{i+1:02}"] for i in range(1, 11)]},
    4: {"windows.0.first_id": 10, "windows.0.after_id": 13, "windows.0.last_id": 12,
        "windows.1.first_id": 13, "windows.1.after_id": 16, "windows.1.last_id": 15, "approved": True},
    5: {"windows.1.query_start": "2026-07-02", "windows.0.unique": 2, "windows.1.unique": 2,
        "ids": ["early", "edge", "late"], "versions": [1, 1, 1]},
    6: {"windows.0.inclusive_midnight": True, "windows.0.reads.0.excluded_midnight": 1,
        "windows.1.query_start": "2026-07-03", "tenders.1.revisions.0.published": "2026-07-03T00:00:00Z",
        "ids": ["early", "edge", "late"], "versions": [1, 1, 1]},
    7: {"live.committed": 100, "live.scans.0.admitted": [], "live.scans.1.at": "2026-07-05T00:10:00Z",
        "live.scans.1.committed_before": 1, "live.scans.1.remaining_attempts": 99,
        "live.scans.1.admitted": _LIVE, "live.scans.1.queued_live": 0,
        "tenders.0.revisions.1.deadline": "2026-07-17T12:00:00Z", "windows.0.cursor": 100,
        "windows.0.complete": True},
    8: {"live.live_slots": 2, "live.archive_capacity": 1, "live.scans.1.admitted": _LIVE,
        "archive_leases": [[3]] * 9, "live.committed": 8},
    9: {"windows.0.reads.3.after": 4, "windows.0.reads.4.resume_at": 4,
        "windows.0.reads.4.result": "confirmed", "windows.0.reads.5.after": 5, "approved": True},
    10: {"windows.0.reads.4.before": 4, "windows.0.reads.4.after": 4, "windows.0.reads.4.result": "rolled_back",
         "windows.0.cursor": 4, "windows.0.markers": [1, 2, 3, 4], "ids": ["1", "2", "3", "4"]},
    11: {"windows.0.reads.1.result": "boundary_changed", "windows.0.reads.1.recheck": 1,
         "windows.0.cursor": 1, "approved": False},
    12: {"windows.0.reads.1.page": 2, "windows.0.reads.2.page": 2,
         "windows.0.reads.2.evidence": "read-2026-07-01-all-3", "windows.0.reads.2.recheck": 2,
         "windows.0.reads.2.result": "boundary_changed", "approved": False},
    13: {"windows.0.complete": False, "windows.0.resume_at": 1,
         "windows.0.reads.1.result": "rolled_back", "approved": False},
    14: {"windows.0.markers": [1, 2, 4, 5], "windows.0.cursor": 2, "windows.0.expected_pages": 5,
         "windows.0.complete": False, "approved": False},
    15: {"windows.0.reported": 20, "windows.0.unique": 19, "windows.0.difference": 1,
         "windows.0.problems": ["count_mismatch"], "approved": False},
    16: {"ids": ["retired", "shared"], "tenders.0.archive_only": True, "tenders.1.archive_only": False},
    17: {"tenders.0.revisions.0.precision": "month", "tenders.0.revisions.0.published": "2026-07",
         "tenders.0.revisions.0.day": None},
    18: {"live.scans.1.since": "2026-07-04T00:00:00Z", "live.scans.1.admitted.0.id": "retro",
         "live.scans.1.admitted.0.visible_at": "2026-07-05T00:07:00Z",
         "tenders.0.revisions.0.day": "2026-07-04", "tenders.0.archive_only": False},
    19: {"ids": ["works"], "versions": [2], "tenders.0.revisions.0.kind": "notice",
         "tenders.0.revisions.1.kind": "amendment", "tenders.0.revisions.1.revision": 2,
         "tenders.0.revisions.1.day": "2026-03-08", "live.scans.1.admitted.0.id": "works"},
    20: {"windows.0.spent": 256, "windows.0.reads.1.page": 2, "windows.0.reads.1.result": "deferred",
         "windows.0.markers": [1], "approved": False},
    21: {"windows.0.children": [1, 2], "windows.0.unique": 4, "windows.1.end": "2026-07-03",
         "windows.2.start": "2026-07-03", "windows.1.complete": True, "windows.2.complete": True,
         "windows.1.unique": 2, "windows.2.unique": 2, "approved": True},
    22: {"windows.0.unique": None, "windows.0.problems": ["unsupported"], "approved": False,
         "windows.0.start": "2025-01-01", "windows.0.end": "2026-01-01"},
    23: {"projection.backlog": 100, "projection.per_hour": 20.0, "projection.hours": 5.0,
         "projection.observed_through": "2026-07-05T07:30:00Z"},
    24: {"windows.0.reads.1.staged": 2, "windows.0.reads.1.result": "rolled_back",
         "windows.0.reads.2.resume_at": 1, "windows.0.reads.3.result": "committed",
         "ids": ["1", "2", "3"], "versions": [1, 1, 1], "approved": True},
    25: {"gaps": [dict(window=0, start="2025-07-01", end="2025-10-01", reasons=["unobserved"])],
         "windows.1.complete": True, "approved": False},
    26: {"windows.0.complete": True, "windows.1.complete": False,
         "windows.1.problems": ["boundary_unconfirmed"], "approved": False},
}
_REMOVE = {
    1: "start", 2: "windows.0.query_start", 3: "windows.9", 4: "windows.1.last_id",
    7: "live.scans.1.admitted", 8: "live.scans.1.archive_slots", 9: "windows.0.reads.4.resume_at",
    10: "windows.0.cursor", 11: "windows.0.reads.1.recheck", 13: "windows.0.complete",
    15: "windows.0.difference", 16: "tenders.0.archive_only", 18: "live.scans.1.admitted",
    19: "tenders.0.revisions.1", 24: "tenders",
}


def _freeze(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, allow_nan=False)


def _path(obj, path):
    for part in path.split("."):
        obj = obj[int(part) if part.isdigit() else part]
    return obj


def verify(n, result):
    try:
        for path, expected in _FACTS[n].items():
            if path == "dates":
                observed = [[w["start"], w["end"]] for w in result["windows"]]
            elif path == "ids":
                observed = [t["id"] for t in result["tenders"]]
            elif path == "versions":
                observed = [len(t["revisions"]) for t in result["tenders"]]
            elif path == "archive_leases":
                observed = [s["archive_slots"] for s in result["live"]["scans"]]
            else:
                observed = _path(result, path)
            if _freeze(observed) != _freeze(expected):
                raise AssertionError(f"Unexpected {path}")
    except (KeyError, TypeError, IndexError) as exc:
        raise AssertionError("Missing import observation") from exc
    return deepcopy(_FACTS[n])


def corrupt(n, original, result):
    if n in _REMOVE:
        changed = deepcopy(result)
        prefix, _, name = _REMOVE[n].rpartition(".")
        owner = _path(changed, prefix) if prefix else changed
        del owner[int(name) if name.isdigit() else name]
        return changed, f"Removed {_REMOVE[n]} from the receipt"
    if n in (5, 6):
        changed = deepcopy(result)
        changed["tenders"].append(deepcopy(changed["tenders"][1]))
        return changed, "Duplicated the boundary tender in the projection"
    if n in (17, 22):
        changed = deepcopy(result)
        if n == 17:
            changed["tenders"][0]["revisions"][0]["day"] = "2026-07-01"
            return changed, "Filled an unknown day with the first of the month"
        changed["windows"][0]["unique"] = 0
        return changed, "Reported a definitive zero for the unavailable year"
    if n == 23:
        altered = deepcopy(original)
        altered["throughput"]["through_at"] = altered["throughput"]["processed_at"]
        return import_history(altered), "Computed throughput using processing time"
    if n == 21:
        altered = deepcopy(original)
        root, left, right = altered["observations"]
        for a, b in zip(left["attempts"], right["attempts"]):
            a["rows"].extend(b["rows"])
            a["bytes"] += b["bytes"]
        altered["observations"] = [dict(root, attempts=left["attempts"], page_count=1)]
        del altered["plan"]["portal_cap"]
        return import_history(altered), "Combined both ranges into one read with one verification"

    class FaultyReader(Reader):
        def bind(self, read, evidence):
            if n != 12 or read["page"] not in self.markers:
                super().bind(read, evidence)

        def complete(self, problems):
            return n == 14 or super().complete(problems)

        def eligible(self, size):
            return n == 20 or super().eligible(size)

    class FaultyImporter(Importer):
        reader_type = FaultyReader

        def link(self, info, index):
            super().link(info, index)
            if n == 25 and index:
                del info["predecessor"]

        def approve(self, gaps):
            return n == 26 or super().approve(gaps)

    with closing(sqlite3.connect(":memory:")) as db:
        damaged = FaultyImporter(original, db).report()
    return damaged, {
        12: "Detached evidence before reporting the repeated read",
        14: "Accepted the missing marker and read the window decision again",
        20: "Dispatched the next page without the byte admission check",
        25: "Severed predecessor links before reading historical coverage",
        26: "Granted approval despite the incomplete partition and read the decision again",
    }[n]


def prove(n):
    trial = fixture(n)
    frozen = _freeze(trial)
    decision = import_history(trial)
    expected = verify(n, decision)
    if _freeze(trial) != frozen or _freeze(import_history(json.loads(frozen))) != _freeze(decision):
        raise AssertionError("Input drift or failed replay")
    mutant, control = corrupt(n, json.loads(frozen), decision)
    try:
        verify(n, mutant)
    except AssertionError:
        return dict(kind="synthetic", case=f"P018.{n:02}", pocket=f"C018.{n-int(n > 9):02}",
                    fixture=trial, input_sha256=sha256(frozen.encode()).hexdigest(), expected=expected,
                    decision=decision, replay="pass", mutation_detected=control, result="pass")
    raise AssertionError("Undetected import mutation")
