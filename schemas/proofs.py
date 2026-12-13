"""Independent facts for 26 isolated exercises and their deliberate defects."""
from copy import deepcopy
import json

from identity.model import encode
from policy.model import require
from revisions.model import digest
from .examples import fixture
from .runner import apply_revision as replay


EXPECTED = {
    1: {"distinct_bindings": [2, 2, 2], "references": ["07", "07"]},
    2: {"binding": "foreign_key_rejection", "documents": 0},
    3: {"revisions": [1], "alerts": 1, "same_commit": True},
    4: {"observations.0.fields.deadline.source_time.utc": None,
        "observations.0.fields.deadline.source_time.precision": "day",
        "observations.0.fields.deadline.raw": "2026-05-04"},
    5: {"hash_labels": ["H", "H2"], "immutable": True, "linked_observations": True},
    6: {"revisions": [], "alerts": 0, "interrupted": "before_outbox_insert"},
    7: {"same_transaction": [[1, 1]], "before": [[1, 1]], "after": [[1, 1], [2, 1]],
        "isolation": "WAL snapshot"},
    8: {"timeout_ms": 2000, "held_through_budget": True, "writer": "busy", "retries": 0},
    9: {"revisions": [1, 2, 3, 4, 5], "writers": ["committed", "stale"], "chain": True, "alerts": 5},
    10: {"revisions": [1, 2], "reused": True, "acknowledgement": "lost", "pending": 2},
    11: {"plan.scan": False, "plan.search": True, "plan.indexes": ["newest_source"], "key": "S3",
         "ticks": [2995, 2987, 2979, 2971, 2963]},
    12: {"plan.sort": False, "plan.scan": False, "plan.search": True, "key": "T4",
         "plan.indexes": ["newest_tender"], "count": 1_000_000,
         "ticks": [999904, 999804, 999704, 999604, 999504]},
    13: {"parts.1.start": "2026-03-10", "parts.0.end": "2026-03-10",
         "parts.0.status": "retired", "parts.1.status": "active", "protected": 2,
         "retained.0.day": "2026-03-02"},
    14: {"regression.scan": True, "plan.search": True, "regression.search": False,
         "corrected.search": True, "corrected.indexes": ["folded_source"]},
    15: {"recommendation": "review_write_cost", "more_storage": True,
         "supplied_median_ns": [3194735, 12041242], "slower_in_sample": True},
    16: {"steps.0.old_snapshot_unchanged": True, "steps.0.readers_equal": True,
         "steps.0.version": 2, "steps.0.gap": 2, "steps.2.served": "route"},
    17: {"steps.1.committed": [dict(batch=i, rows=100) for i in range(1, 11)],
         "initial.counts.alerts": 1000, "steps.2.gap": 0, "durable": True},
    18: {"steps.1.compatible": True, "steps.1.optional_absent": True,
         "steps.1.readers_equal": True, "steps.1.served": "legacy", "steps.1.gap": 2,
         "same_snapshot": True},
    19: {"steps.2.status": "held", "initial.counts.pending": 200, "steps.1.committed.0.rows": 199,
         "steps.2.gap": 1, "blocked": True},
    20: {"steps.2.served": "legacy", "steps.2.gap": 1, "steps.2.status": "held",
         "steps.4.gap": 0, "steps.4.served": "route", "blocked": False},
    21: {"steps.3.status": "postponed", "steps.4.compatible": True, "steps.3.readers_equal": True, "same_snapshot": True},
    22: {"steps.3.committed.0.batch": 5, "steps.2.status": "reopened", "steps.2.gap": 6,
         "steps.4.gap": 0, "ten_distinct_batches": True, "same_snapshot": True},
    23: {"steps.1.status": "checksum_mismatch", "changed_schema": True, "blocked": True},
    24: {"orphans.0.id": "retained-rate-card", "orphans.0.revision": 3, "checked": 1},
    25: {"steps.4.committed.0.batch": 7, "steps.2.attempted.batch": 7, "steps.2.committed": [],
         "steps.2.status": "rolled_back", "steps.3.gap": 4, "ten_distinct_batches": True},
    26: {"release.versions": [1, 2], "release.timing_sample.elapsed_us": 73900,
         "release.counts": dict(tenders=1, revisions=2, pending=2, alerts=2),
         "release.served": "route", "same_snapshot": True},
}


def _get(value, path):
    for part in path.split("."):
        value = value[int(part)] if isinstance(value, list) else value[part]
    return value


def _fact(key, result):
    if key == "distinct_bindings":
        return [len({r[k] for r in result["natural_keys"]})
                for k in ("source_key", "record_id", "tender_id")]
    if key == "references":
        return [r["fields"]["reference"]["raw"] for r in result["observations"]]
    if key == "same_commit":
        a, b = result["receipts"]
        return a == b == result["evidence"][0]["event"]
    if key == "hash_labels":
        return [r["fields"]["extra_hash"]["raw"] for r in result["observations"]]
    if key == "linked_observations":
        a, b = result["observations"]
        return b["predecessor"] == a["observation_id"] and a["metadata"]["sha256"] != b["metadata"]["sha256"]
    if key == "chain":
        return len(set(result["prior_events"])) == 4 and result["prior_events"][-1] == result["predecessor"]
    if key == "reused":
        return result["retried"] == result["original"]
    if key == "more_storage":
        return 0 < result["baseline_bytes"] < result["indexed_bytes"] and result["extra_bytes"] > 0
    if key == "slower_in_sample":
        before, after = result["supplied_rows_per_second"]
        return 0 < after < before
    if key == "durable":
        return result["steps"][2]["checkpoint_rows"] == result["steps"][1]["committed"]
    if key == "same_snapshot":
        return all(step["snapshot_sha256"] == result["initial"]["snapshot_sha256"] for step in result["steps"])
    if key == "ten_distinct_batches":
        return result["steps"][-1]["checkpoint_rows"] == [dict(batch=i, rows=1) for i in range(1, 11)]
    if key == "changed_schema":
        return result["steps"][0]["checksum"] != result["steps"][1]["observed"]
    return _get(result, key)


def verify(n, result):
    for name, wanted in EXPECTED[n].items():
        try:
            measured = _fact(name, result)
        except (TypeError, ValueError, IndexError, KeyError) as exc:
            raise ValueError("Incorrect " + name) from exc
        require(encode(measured) == encode(wanted), "Incorrect " + name)


def _mutate(n, result):
    if n == 1:
        result["natural_keys"][1]["tender_id"] = result["natural_keys"][0]["tender_id"]
    elif n == 5:
        result["observations"] = result["observations"][:1]
        result["observations"][0]["fields"]["extra_hash"]["raw"] = "H2"
    elif n == 11:
        result["plan"] = dict(search=False, scan=True, sort=True, indexes=[])
    elif n == 14:
        result["regression"] = dict(assumed_fast=True)
    elif n == 16:
        result["steps"][0].update(old_snapshot_unchanged=False, ddl="rename")
    elif n == 18:
        result["steps"][1].update(compatible=False, legacy_error="missing column")
    elif n == 19:
        result["steps"][2].update(status="accepted", served="route")
        result["blocked"] = False
    elif n == 24:
        result["orphans"] = []
    elif n == 26:
        result["release"] = dict(passed=True)
    else:
        bad = {
            2: "accepted", 3: [1, 1], 4: "2026-05-04T00:00:00Z", 6: [1],
            7: [[1, 1], [2, 0]], 8: "unbounded", 9: [5], 10: [1, 2, 3],
            12: True, 13: "2026-03-09", 15: "accept_for_read_gain",
            17: [dict(batch=1, rows=1000)], 20: "route",
            21: "dropped", 22: 4, 23: "clean", 25: 8,
        }[n]
        path = next(iter(EXPECTED[n]))
        prefix, _, key = path.rpartition(".")
        parent = _get(result, prefix) if prefix else result
        parent[key] = bad


def prove(n):
    source = fixture(n)
    payload = encode(source)
    decision = replay(source)
    verify(n, decision)
    altered = deepcopy(decision)
    _mutate(n, altered)
    try:
        verify(n, altered)
    except ValueError as error:
        caught = str(error)
        require(caught == "Incorrect " + next(iter(EXPECTED[n])), "Unrelated negative control")
    else:
        raise AssertionError("Missed deliberate defect")
    again = replay(json.loads(payload))
    verify(n, again)
    require(encode(decision) == encode(again), "Changed on replay")
    return dict(case=f"P082.{n:02}", pocket=f"C082.{n-int(n > 16):02}", result="pass", replay="pass",
                fixture=source, input_sha256=digest(source), decision=decision, expected=EXPECTED[n],
                mutation_detected=caught)
