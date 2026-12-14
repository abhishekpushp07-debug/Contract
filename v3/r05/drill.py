"""R05 exit control: two independent offline restores compared for data, behaviour, time and loss."""
import json
import shutil
from pathlib import Path

from v3.r05 import data, measure, public
from v3.r05.common import Rejected, digest


def restore_workspace(root, lock, cache, example, reads, records, allowlist, cutoffs, clock, fail_after=None,
                      build_provided=()):
    """R05-exit Restore one empty workspace from permitted inputs only and describe the result."""
    root = Path(root)
    pre = public.preflight_empty(root)
    if not pre["ok"]:
        return {"complete": False, "error": pre["reason"]}
    root.mkdir(parents=True, exist_ok=True)
    (root / "cache.json").write_text(json.dumps(cache, sort_keys=True))
    marks = {"install_start": clock()}
    plan = public.plan_from_cache(lock, json.loads((root / "cache.json").read_text()))
    marks["install_end"] = clock()
    locked = {t["name"] + "@" + t["version"] for t in public.lock_tuples(lock).values() if not t["optional"]}
    if locked - set(plan["admit"]) or plan["refuse"]:
        return {"complete": False, "error": "dependency_set_differs"}
    config = public.recreate_config(reads, example, build_provided)
    if not config["ok"]:
        return {"complete": False, "error": "unresolved_config"}
    marks["service_start"] = clock()
    try:
        current = data.import_snapshot(root, "snapshot", records, allowlist, "ws-" + root.name,
                                       fail_after=fail_after)
    except Rejected as error:
        quarantine = root / "quarantine"
        quarantine.mkdir()
        shutil.move(str(root / "snapshot.staging"), str(quarantine / "snapshot.staging"))
        return {"complete": False, "error": error.reason}
    rows = data.read_records(current)
    index = data.recover_search({"records": rows})
    api = {"/api/v1/tenders": [["%s/%d" % (r["notice_id"], r["revision"]), r["deadline"], ""] for r in rows]}
    for notice in sorted({r["notice_id"] for r in rows}):
        api["/api/v1/tenders/" + notice] = [t for t in api["/api/v1/tenders"] if t[0].startswith(notice + "/")]
    marks["first_lookup_ok"] = clock()
    observed = [{"source": r["source"], "observed": r["observed"]} for r in records if r.get("observed")]
    gaps = measure.observation_gaps(observed, cutoffs)
    return {"complete": True, "timings": measure.recovery_times(marks), "config": config["digest"],
            "rows": digest(data.row_hashes(rows)), "index": index["digest"], "api": api,
            "loss": {"missing": sorted(set(allowlist) - {data.record_key(r) for r in rows}),
                     "sources_with_gap": sorted(s for s, g in gaps.items() if g["lost"])},
            "links_outside": sorted(p.name for p in root.rglob("*") if p.is_symlink())}


def compare_workspaces(first, second):
    """R05-exit Equivalent only when both restores are complete and agree; partial copies are excluded."""
    excluded = [label for label, run in (("first", first), ("second", second)) if not run["complete"]]
    if excluded:
        return {"equivalent": False, "reason": "incomplete_restore", "excluded": excluded}
    api = measure.compare_runs(first["api"], second["api"])
    same = all(first[k] == second[k] for k in ("rows", "index", "config"))
    return {"equivalent": api["ok"] and same, "reason": None if api["ok"] and same else "differs",
            "excluded": [], "api_requests": api["requests"],
            "timings": [first["timings"], second["timings"]],
            "loss": [first["loss"], second["loss"]]}

