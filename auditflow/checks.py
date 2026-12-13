"""Local verification against caller-supplied evidence and reference readings."""
from datetime import date
from hashlib import sha256
import json

from identity.model import encode
from policy.model import require
from validators.metadata import utc
from .engine import digest, replay


def _reading(state, target):
    return state[target["notice"]][target["lot"]][target["field"]]


def _migrate(state):
    # V1 nests fields by tender and lot. V2 stores one addressed row per value.
    records = [dict(notice=n, lot=l, field=f, value=v)
               for n, lots in sorted(state.items()) for l, fields in sorted(lots.items())
               for f, v in sorted(fields.items())]
    persisted = json.loads(encode(records))
    public = {}
    for row in persisted:
        public.setdefault(row["notice"], {}).setdefault(row["lot"], {})[row["field"]] = row["value"]
    return dict(V1=state, rows=persisted, V2=public)


def _snapshots(result, scope):
    archive = []
    for row in result["timeline"]:
        if row["revision_id"] and all(row[k] == v for k, v in scope.items()):
            state = dict(scope, field=row["field"], value=row["after"], revision=row["revision_id"])
            archive.append(dict(snapshot=state, sha256=digest(state)))
    return archive


def _schedule(stream, dates):
    previous, runs = None, []
    for stamp in dates:
        day = date.fromisoformat(stamp)
        require(day.day == 1 and (not previous or day.month + 12 * day.year ==
                                 previous.month + 12 * previous.year + 1), "Expected monthly checks")
        result = replay(json.loads(encode(stream)))
        record = dict(day=stamp, corpus_sha256=result["corpus_sha256"],
                      decision_sha256=digest(result), previous=runs[-1]["receipt"] if runs else None)
        runs.append(dict(record, receipt=digest(record)))
        previous = day
    return runs


def _release(result, candidate):
    require(candidate["tests"], "Missing release tests")
    outcomes = [dict(test=t, passed=_reading(result["state"], t) == t["value"])
                for t in candidate["tests"]]
    record = dict(version=candidate["version"], corpus_sha256=result["corpus_sha256"],
                  tests=outcomes, signed=False, approved=False)
    return dict(record, sha256=digest(record))


def _simulate(result):
    # The only sink here is an in-memory list. No real provider can be supplied.
    calls = []
    for match in result["matches"]:
        if not match["suppressed"]:
            calls.append(match["intent_id"])
    return dict(examined=len(result["matches"]), provider_calls=calls)


def _bytes(stream):
    return [sha256(e["body"].encode()).hexdigest() for e in stream["events"]]


def evaluate(sample):
    """Evaluate saved probes by their declared operations, independent of case labels."""
    stream = sample["stream"]
    if sample.get("compare_bytes"):
        before = _bytes(stream)
    result = replay(stream, None)
    out = dict(run=result)
    if sample.get("freeze"):
        out["baseline"] = dict(kind="frozen", corpus_sha256=result["corpus_sha256"],
                               originals=[r["evidence_sha256"] for r in result["timeline"]])
    if sample.get("compare_bytes"):
        out["originals"] = dict(before=before, after=_bytes(stream))
    if "as_of" in sample:
        out["slices"] = [replay(dict(stream, as_of=t)) for t in sample["as_of"]]
    if "reverse" in sample:
        out["other"] = replay(dict(stream, events=list(reversed(stream["events"]))))
    if sample.get("repeat"):
        out["other"] = replay(json.loads(encode(stream)))
    if "separate_rebid" in sample:
        out["rebid"] = replay(sample["separate_rebid"])
    if "receiver" in sample:
        require(sample["receiver"] == "simulation", "Unsupported receiver")
        out["receiver"] = _simulate(result)
    if "measurement" in sample:
        clocks = sample["measurement"]
        duration = (utc(clocks["stop"]) - utc(clocks["start"])).total_seconds()
        require(duration > 0, "Nonpositive duration")
        count = len(result["timeline"])
        out = dict(count=count, elapsed_seconds=duration, records_per_second=count/duration,
                   scope="observed_sample", guaranteed=False, source="supplied_clocks",
                   checkpoint=result["checkpoint"])
    if "stop_after" in sample:
        prefix = replay(stream, dict(through=sample["stop_after"]))
        saved = json.loads(encode(prefix["checkpoint"]))
        out.update(prefix=prefix, resumed=replay(json.loads(encode(stream)), saved))
    if "schema_upgrade" in sample:
        require(sample["schema_upgrade"] == ["V1", "V2"], "Unsupported migration")
        out["schemas"] = _migrate(result["state"])
    if "card" in sample:
        card = sample["card"]
        source = _reading(result["state"], card).split("T")[1]
        out["display"] = dict(source=source, shown=card["shown"], passed=source == card["shown"])
    if "require_coverage" in sample:
        covered = set()
        for r in result["timeline"]:
            if not r["predecessor"] or not r["revision_id"]:
                continue
            if r["field"] == "deadline" and r["before"] and r["after"] and r["after"] > r["before"]:
                covered.add("extension")
            if r["field"].startswith("award/"):
                covered.add("award_correction")
        missing = sorted(set(sample["require_coverage"]) - covered)
        out.update(minutes=replay(sample["minutes"]),
                   coverage=dict(missing=missing, status="hold" if missing else "ready_for_review"))
    if "snapshot" in sample:
        out["archive"] = _snapshots(result, sample["snapshot"])
    if "release" in sample:
        out["release"] = _release(result, sample["release"])
    if "monthly" in sample:
        out["runs"] = _schedule(stream, sample["monthly"])
    return out
