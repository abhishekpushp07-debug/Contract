"""Independent expectations and one intentionally wrong projection per example."""
from copy import deepcopy
from hashlib import sha256
import json
from policy.model import require

FIRST = "2027-04-11T15:30"
SECOND = "2027-04-18T15:30"
THIRD = "2027-04-25T15:30"
EXPECTED = {
    1: dict(kind="frozen", bound=True, originals=2),
    2: dict(deadlines=[FIRST, SECOND], changes=[1, 2]),
    3: dict(A="active", B=["active", "cancelled"]),
    4: dict(duplicates=1, revisions=["C2"]),
    5: dict(timeline_equal=True, deadlines=[THIRD, THIRD]),
    6: dict(missing=[[2, 2]], review=True, unresolved=["missing_predecessor"]),
    7: dict(deadlines=[FIRST, SECOND], late_days=2, dispatch="suppressed"),
    8: dict(changes=["document"], changed_bytes=True, readings=[FIRST, FIRST]),
    9: dict(statuses=dict(A="open", B="cancelled", C="open"), consistent=True),
    10: dict(statuses=["cancelled", "reopened"], lineage=True, separate_rebid=["cancelled", "open"]),
    11: dict(M9=dict(A={"status": "awarded", "award/A7": "INR 5900"})),
    12: dict(M9=dict(D={"status": "cancelled"})),
    13: dict(identical=True, originals=2),
    14: dict(pending=1, count=1, same_intents=True),
    15: dict(examined=1, provider_calls=[], external_sends=0),
    16: dict(order=["C1", "C2", "C3"], repeated=["C1", "C2", "C3"]),
    17: dict(count=1000, elapsed_seconds=20.0, records_per_second=50.0, guaranteed=False,
             scope="observed_sample", source="supplied_clocks"),
    18: dict(stopped=12, emitted=[13, 14, 15], matches=[13, 14, 15], identical=True),
    19: dict(original=SECOND, same_state=True, persisted_rows=1),
    20: dict(policy="V4", status=["unknown", "unknown"], same=True, consistent=True,
             conflicts=[dict(lot="B", events=["C2", "active-B"], priority="critical")]),
    21: dict(unlinked=["C1", "C2", "C3", "C4"], published={}, matches=[]),
    22: dict(shown="15:00", source="15:30", passed=False),
    23: dict(status="hold", missing=["award_correction"], minutes_changes=[]),
    24: dict(values=[FIRST, SECOND], digests=2, intact=True),
    25: dict(version="v4", bound=True, outcomes=[True], approved=False, signed=False),
    26: dict(days=["2027-04-01", "2027-05-01"], chained=True, same=True),
}
ERRORS = (
    "", "Mutable or unbound baseline", "Missing before or after view", "Cancellation spread to A",
    "Duplicate logical revision", "Arrival order changed deadline", "Missing C2 reported as complete",
    "Late discovery claimed on-time dispatch", "Document replacement became an extension",
    "Cancellation disabled unrelated lots", "Earlier cancellation erased", "Correction created a tender",
    "Lot decision widened to parent", "Original evidence changed", "Intent ID changed on replay",
    "Replay sent an alert", "Equal clocks yielded inconsistent order", "Observation became a guarantee",
    "Checkpoint emitted event 12 twice", "Migration changed a deadline", "Conflict acquired a winner",
    "Unlinked amendments disappeared", "Visible mismatch passed", "Incomplete baseline approved",
    "Earlier snapshot overwritten", "Release lost test bindings", "Previous dated run overwritten",
)


def _hash(item):
    return sha256(json.dumps(item, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def _deadline(run):
    return run["state"]["M9"]["A"]["deadline"]


def _consistent_projection(run):
    """Independently compare last transitions, primary replay and reader summary."""
    latest = {}
    notices = set()
    for row in run["timeline"]:
        if row["field"] != "projected_status" or row["unresolved"] or not row["revision_id"]:
            return False
        if row["before"] != latest.get(row["lot"]):
            return False
        notices.add(row["notice"])
        latest[row["lot"]] = row["after"]
    projected = {lot: dict(projected_status=value) for lot, value in latest.items()}
    return (len(notices) == 1 and latest == run["upstream"]["states"]
            and run["state"] == {next(iter(notices)): projected})


def facts(n, d):
    if n == 17:
        return {k: d[k] for k in EXPECTED[n]}
    run = d["run"]
    history, state, matches = run["timeline"], run["state"], run["matches"]
    if n == 1:
        b = d["baseline"]
        intact = (b["corpus_sha256"] == run["checkpoint"]["corpus_sha256"] and
                  b["originals"] == [r["evidence_sha256"] for r in history])
        return dict(kind=b["kind"], bound=intact, originals=len(b["originals"]))
    if n == 2:
        return dict(deadlines=list(map(_deadline, d["slices"])), changes=[len(v["timeline"]) for v in d["slices"]])
    if n == 3:
        return dict(A=state["M9"]["A"]["status"], B=[history[-1]["before"], state["M9"]["B"]["status"]])
    if n == 4:
        return dict(duplicates=run["duplicates"], revisions=[e["id"] for e in history if e["revision_id"]])
    if n == 5:
        return dict(timeline_equal=history == d["other"]["timeline"],
                    deadlines=[_deadline(run), _deadline(d["other"])])
    if n == 6:
        return dict(missing=run["gaps"], review=run["review_required"],
                    unresolved=[r["reason"] for r in run["unresolved"]])
    if n == 7:
        return dict(deadlines=list(map(_deadline, d["slices"])), late_days=history[-1]["discovery_days"],
                    dispatch=run["dispatch"])
    if n == 8:
        return dict(changes=[r["field"] for r in history], changed_bytes=history[0]["before"] != history[0]["after"],
                    readings=run["upstream"]["deadline_readings"])
    if n == 9:
        return dict(statuses=run["upstream"]["states"], consistent=_consistent_projection(run))
    if n == 10:
        link = d["rebid"]["upstream"]["lineage"][0]
        return dict(statuses=[r["after"] for r in history],
                    lineage=history[-1]["predecessor"] == history[0]["revision_id"],
                    separate_rebid=[link["old"], link["new"]])
    if n in (11, 12):
        return state
    if n == 13:
        originals = d["originals"]
        return dict(identical=originals["before"] == originals["after"] == [r["evidence_sha256"] for r in history],
                    originals=len(originals["before"]))
    if n == 14:
        return dict(pending=run["upstream"]["pending"], count=len(matches),
                    same_intents=matches == d["other"]["matches"])
    if n == 15:
        return dict(d["receiver"], external_sends=run["external_sends"])
    if n == 16:
        return dict(order=[r["id"] for r in history], repeated=[r["id"] for r in d["other"]["timeline"]])
    if n == 18:
        resume = d["resumed"]
        positions = {r["event_id"]: r["cursor"] for r in history}
        attempts = {m["intent_id"]: m["cursor"] for m in matches}
        return dict(stopped=d["prefix"]["checkpoint"]["cursor"],
                    emitted=[positions[k] for k in resume["new_events"]],
                    matches=[attempts[k] for k in resume["new_matches"]],
                    identical=resume["checkpoint"] == run["checkpoint"])
    if n == 19:
        versions = d["schemas"]
        return dict(original=versions["V1"]["M9"]["A"]["deadline"],
                    same_state=versions["V1"] == versions["V2"], persisted_rows=len(versions["rows"]))
    if n == 20:
        left, right = run["upstream"], d["other"]["upstream"]
        return dict(policy=left["policy"], status=[r["states"]["B"] for r in (left, right)],
                    same=left == right and state == d["other"]["state"], conflicts=left["conflicts"],
                    consistent=_consistent_projection(run) and _consistent_projection(d["other"]))
    if n == 21:
        return dict(unlinked=[r["id"] for r in run["unresolved"] if r["reason"] == "unlinked"],
                    published=state, matches=matches)
    if n == 22:
        return d["display"]
    if n == 23:
        return dict(d["coverage"], minutes_changes=d["minutes"]["upstream"]["applied_changes"])
    if n == 24:
        return dict(values=[r["snapshot"]["value"] for r in d["archive"]],
                    digests=len({r["sha256"] for r in d["archive"]}),
                    intact=all(_hash(r["snapshot"]) == r["sha256"] for r in d["archive"]))
    if n == 25:
        record = dict(d["release"])
        receipt = record.pop("sha256", None)
        return dict(version=record.get("version"), approved=record.get("approved"), signed=record.get("signed"),
                    outcomes=[t["passed"] for t in record.get("tests", [])],
                    bound=_hash(record) == receipt and record.get("corpus_sha256") == run["corpus_sha256"])
    if n == 26:
        runs = d["runs"]
        return dict(days=[r["day"] for r in runs], chained=runs[-1]["previous"] == runs[0]["receipt"],
                    same=all(r["decision_sha256"] == _hash(run) for r in runs))
    raise ValueError("Unknown case")


def verify(n, decision):
    require(_hash(facts(n, decision)) == _hash(EXPECTED[n]), ERRORS[n])


def mutate(n, d):
    run = d.get("run")
    if n == 1:
        d["baseline"]["kind"] = "live_portal"
    elif n == 2:
        d["slices"].pop(0)
    elif n == 3:
        run["state"]["M9"]["A"]["status"] = "cancelled"
    elif n == 4:
        run["timeline"].append(deepcopy(run["timeline"][0]))
    elif n == 5:
        d["other"]["state"]["M9"]["A"]["deadline"] = FIRST
    elif n == 6:
        run.update(gaps=[], unresolved=[], review_required=False)
    elif n == 7:
        run["dispatch"] = "on_time"
    elif n == 8:
        run["timeline"][0]["field"] = "extension"
    elif n == 9:
        for lot in next(iter(run["state"].values())).values():
            lot["projected_status"] = "cancelled"
        run["upstream"]["states"].update(A="cancelled", C="cancelled")
    elif n == 10:
        run["timeline"].pop(0)
    elif n == 11:
        run["state"]["M10"] = dict(A=dict(status="active"))
    elif n == 12:
        run["state"]["M9"].update(status="cancelled")
    elif n == 13:
        d["originals"]["after"][0] = sha256(b"rewritten").hexdigest()
    elif n == 14:
        d["other"]["matches"][0]["intent_id"] = "fresh-message"
    elif n == 15:
        d["receiver"]["provider_calls"].append(run["matches"][0]["intent_id"])
        run["external_sends"] = 1
    elif n == 16:
        d["other"]["timeline"].reverse()
    elif n == 17:
        d.update(guaranteed=True, scope="future_jobs")
    elif n == 18:
        d["resumed"]["new_events"].insert(0, run["timeline"][11]["event_id"])
        d["resumed"]["new_matches"].insert(0, run["matches"][11]["intent_id"])
    elif n == 19:
        d["schemas"]["V2"]["M9"]["A"]["deadline"] = FIRST
    elif n == 20:
        next(iter(d["other"]["state"].values()))["B"]["projected_status"] = "open"
        d["other"]["upstream"]["states"]["B"] = "open"
    elif n == 21:
        run["unresolved"].clear()
    elif n == 22:
        d["display"]["passed"] = True
    elif n == 23:
        d["coverage"]["status"] = "complete"
    elif n == 24:
        d["archive"].pop(0)
    elif n == 25:
        d["release"] = dict(status="passed", signed=False)
    elif n == 26:
        d["runs"].pop(0)
    return ERRORS[n]
