"""R06 group 1: regression record controls (baseline, ordered replay, private pending checks, negative paths, diff)."""
import inspect
import json
import subprocess
import sys
from pathlib import Path

from v3.r06.common import digest, sha256

SYNTHETIC = True


def refresh_baseline(register, fixtures, cutoff):
    """R06.01 Keep the latest decision per case at the cutoff; export approved cases with fixture digests."""
    latest = {}
    for row in register:
        if row["at"] > cutoff:
            continue
        key = (row["at"], row["seq"])
        if row["case"] not in latest or key > (latest[row["case"]]["at"], latest[row["case"]]["seq"]):
            latest[row["case"]] = row
    approved, excluded = [], {}
    for case in sorted(latest):
        row = latest[case]
        if row["decision"] == "approved":
            approved.append({"case": case, "approval_seq": row["seq"], "fixture_digest": sha256(fixtures[case])})
        else:
            excluded[case] = "latest-" + row["decision"]
    approved.sort(key=lambda r: r["approval_seq"])
    body = {"cutoff": cutoff, "approved": approved, "excluded": excluded}
    return {**body, "digest": digest(body)}


def replay_in_order(baseline, runner):
    """R06.02 Replay approved cases by approval sequence; each failure is recorded and never stops the run."""
    out = []
    for row in sorted(baseline["approved"], key=lambda r: r["approval_seq"]):
        try:
            out.append({"seq": row["approval_seq"], "case": row["case"], "ok": True, "result": runner(row["case"])})
        except Exception as error:  # the run must continue past any single failing case
            out.append({"seq": row["approval_seq"], "case": row["case"], "ok": False,
                        "error": f"{type(error).__name__}: {error}"})
    return {"results": out, "digest": digest(out)}


_CHILD = r"""
import json, sys
data = json.loads(sys.stdin.read())
register = {r["case"]: r for r in data["register"]}
out = {}
for case, checks in sorted(data["pending"].items()):
    out[case] = {"status": register[case]["decision"], "checks": checks, "passed": all(checks.values())}
print(json.dumps(out, sort_keys=True))
"""


def run_private_pending(register_path, pending_checks, after_hook=None):
    """R06.03 Run pending checks in a separate process fed a copy of the register; the file hash must not move."""
    path = Path(register_path)
    before = sha256(path.read_bytes())
    register = json.loads(path.read_bytes())
    payload = json.dumps({"register": register, "pending": pending_checks})
    child = subprocess.run([sys.executable, "-I", "-B", "-c", _CHILD], input=payload, capture_output=True,
                           text=True, timeout=30)
    if child.returncode:
        return {"decision": "error", "reason": "private-run-failed"}
    results = json.loads(child.stdout)
    if after_hook:
        after_hook(path)
    after = sha256(path.read_bytes())
    if after != before:
        return {"decision": "rejected", "reason": "register-modified", "before": before, "after": after}
    status = {r["case"]: r["decision"] for r in json.loads(path.read_bytes())}
    return {"decision": "unchanged", "results": results, "register_hash": after,
            "status": {case: status[case] for case in sorted(pending_checks)}}


def lookup_lot(notice, lot_id, writes):
    """Synthetic revised lot lookup used as the changed path for R06.04."""
    if not lot_id:  # changed: a revised lookup refuses a missing lot ID
        raise ValueError("missing-lot-id")  # changed
    for lot in notice["lots"]:
        if lot["id"] == lot_id:
            writes.append({"notice": notice["id"], "lot": lot_id})
            return lot
    raise LookupError("unknown-lot-id")


def changed_lines(func=lookup_lot):
    lines, start = inspect.getsourcelines(func)
    return sorted(start + i for i, text in enumerate(lines) if "# changed" in text)


def exercise_changed_path(fixture, func=lookup_lot):
    """R06.04 Run one negative fixture, record which changed lines ran, the error and the write count."""
    code, hit, writes = func.__code__, set(), []

    def tracer(frame, event, arg):
        if frame.f_code is code:
            if event == "line":
                hit.add(frame.f_lineno)
            return tracer
        return None

    old = sys.gettrace()
    sys.settrace(tracer)
    try:
        lot = func(fixture["notice"], fixture.get("lot_id"), writes)
        error = None
    except (ValueError, LookupError) as exc:
        lot, error = None, str(exc)
    finally:
        sys.settrace(old)
    changed = changed_lines(func)
    covered = [line for line in changed if line in hit]
    return {"fixture": fixture["name"], "error": error, "lot": lot and lot["id"], "writes": len(writes),
            "changed_lines": len(changed), "changed_covered": len(covered),
            "safe": error is not None and not writes if fixture.get("negative") else error is None}


def compare_with_baseline(historical, replayed, explanations):
    """R06.05 Join outcomes on case ID; every difference needs a change reference and a rationale."""
    diffs, unexplained = [], []
    for case in sorted(set(historical) | set(replayed)):
        old, new = historical.get(case), replayed.get(case)
        if old == new:
            continue
        note = explanations.get(case) or {}
        row = {"case": case, "historical": old, "replayed": new,
               "change_ref": note.get("change_ref", ""), "rationale": note.get("rationale", "")}
        if not (row["change_ref"] and row["rationale"] and note.get("case") == case):
            unexplained.append(case)
        diffs.append(row)
    decision = "blocked" if unexplained else "accepted"
    body = {"decision": decision, "differences": diffs, "unexplained": unexplained}
    return {**body, "digest": digest(body)}


def regression_record(register, fixtures, cutoff, runner, historical, explanations):
    """R06-1 One pass through baseline, ordered replay and comparison."""
    baseline = refresh_baseline(register, fixtures, cutoff)
    replay = replay_in_order(baseline, runner)
    replayed = {r["case"]: (r["result"] if r["ok"] else "error") for r in replay["results"]}
    hist = {case: historical[case] for case in replayed}
    return {"baseline": baseline["digest"], "replay": replay["digest"],
            "comparison": compare_with_baseline(hist, replayed, explanations)}
