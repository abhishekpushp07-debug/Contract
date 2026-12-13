"""One bounded private rehearsal. The output is a decision, never a live command."""
import json
import sqlite3

from budget.model import code, fields
from dispatch.evidence import instant
from identity.model import encode
from policy.model import require
from revisions.model import digest

from .alerts import reconcile
from .checks import access, bounded, durations, items, queues, regions, sha
from .records import recover


def _check_backup(p, issues):
    backup, marker, tail = p["backup"], p["marker_sha256"], p["tail"]
    fields(backup, "scope at key_ref requests files")
    fields(tail, "for_marker through wal newer links deletions dispatch transport_audit registry")
    fields(p["scope"], "tenant source_id buyer job")
    for v in p["scope"].values():
        code(v)
    require(backup["scope"] == p["scope"], "Wrong restoration job")
    valid = digest(backup) == marker
    if not valid:
        issues.append("missing_or_invalid_marker")
    if marker != tail["for_marker"] or digest(tail) != p["tail_sha256"]:
        issues.append("unverified_tail")
    trials = {}
    for trial in items(p["key_trials"], 16):
        fields(trial, "key_ref plaintext_sha256")
        ref = code(trial["key_ref"])
        require(ref not in trials, "Repeated key trial")
        result = trial["plaintext_sha256"]
        trials[ref] = sha(result) if result is not None else None
    expected = code(backup["key_ref"])
    verified = valid and [ref for ref, value in trials.items() if value == marker] == [expected]
    if not verified:
        issues.append("decryption_unverified")
    return dict(at=backup["at"], marker_valid=valid, usable_key_ref=expected if verified else None,
                key_trials=len(trials), usable=not issues)


def _run(p):
    fields(p, "scope backup marker_sha256 tail tail_sha256 key_trials operations")
    ops = p["operations"]
    fields(ops, "clock targets weekly_full weeks available primary alternate on_duty steps "
                "registry_at worker_at queues regions")
    issues = []
    backup = _check_backup(p, issues)
    measured = durations(ops, instant(backup["at"]), issues)
    through = ops["clock"]["verified"]
    require(p["tail"]["through"] == through, "Incomplete recovery interval")
    operator = access(ops, issues)
    region = regions(ops, p["marker_sha256"], issues)
    if not backup["usable"]:
        region["target"] = None
        measured["objectives"]["metadata"]["met"] = None
    plan = queues(ops, p["scope"], p["tail"]["registry"], issues)
    result = dict(scope=p["scope"], backup=backup, measured=measured, access=operator, region=region,
                  checkpoint_sha256=digest(p), offline=True, publication_allowed=False,
                  warning="Private rehearsal. Independently verify issuer, grants, inventory, key trials, "
                          "timestamps, receipts and consent. No live changes or sends.")
    candidates = []
    if backup["usable"] and operator["operator"] and not operator["unavailable"]:
        records, snapshot = recover(p, issues)
        result.update(records)
        result["dispatch"], candidates = reconcile(p, snapshot, issues)
    ok = not issues
    result.update(blockers=sorted(set(issues)), drill_signed_off=ok, resume_alerts=ok,
                  resume_keys=candidates if ok else [], production_sends=0,
                  acquisition=dict(paused=not ok, registered=len(plan),
                                   region=region["target"] if ok else None,
                                   batch=plan[:2] if ok else [], deferred=len(plan[2:] if ok else plan)))
    # Seal the entire decision (excluding this receipt), including every hold.
    result["archive"] = dict(at=through, region=region["target"], decision_sha256=digest(result),
                             backup_sha256=digest(p["backup"]), tail_sha256=digest(p["tail"]))
    return result


def restore(checkpoint):
    """Reconstruct one private, dated ledger and return a gated resumption plan."""
    try:
        bounded(checkpoint)
        return _run(json.loads(encode(checkpoint)))
    except (ValueError, KeyError, IndexError, TypeError, AttributeError, AssertionError, RecursionError,
            OverflowError, OSError, sqlite3.Error):
        raise ValueError("Invalid recovery evidence or inaccessible scratch space") from None


replay = restore


def validate(checkpoint, decision):
    """Recompute from the original scoped inputs before relying on any decision."""
    require(encode(restore(checkpoint)) == encode(decision), "Changed recovery decision")
    return True
