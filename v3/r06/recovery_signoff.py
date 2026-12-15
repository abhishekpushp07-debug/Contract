"""R06 group 5: recovery sign-off controls (isolated build plan, behaviour replay, private receipt, backups, handover)."""
import json
import re
from pathlib import Path

from v3.r06.common import digest

SYNTHETIC = True
EXACT = re.compile(r"^\d+\.\d+\.\d+$")


def _version(text):
    return tuple(int(x) for x in re.findall(r"\d+", text)[:3])


def plan_isolated_build(tree, env):
    """R06.21 Build only from the fetched tree: pinned runtime, exact locked dependencies, no global helpers."""
    tree = Path(tree)
    pkg = json.loads((tree / "package.json").read_text())
    problems = []
    lock_path = tree / "package-lock.json"
    if not lock_path.exists():
        return {"decision": "blocked", "problems": ["no-lockfile"]}
    lock = json.loads(lock_path.read_text())
    if lock.get("lockfileVersion", 0) < 2:
        problems.append("old-lockfile")
    packages = lock.get("packages", {})
    deps = {**pkg.get("dependencies", {}), **pkg.get("devDependencies", {})}
    for name, spec in sorted(deps.items()):
        locked = packages.get("node_modules/" + name, {}).get("version")
        if not EXACT.match(spec) or locked != spec:
            problems.append(f"unpinned:{name}")
    runtime = pkg.get("engines", {}).get("node", "")
    if not runtime:
        problems.append("no-runtime")
    elif EXACT.match(runtime):
        if env["node"] != runtime:
            problems.append("runtime-mismatch")
    elif not runtime.startswith(">=") or _version(env["node"]) < _version(runtime):
        problems.append("runtime-mismatch")
    bins = {b: f'{path.split("node_modules/")[-1]}@{meta.get("version")}'
            for path, meta in packages.items() if path.startswith("node_modules/")
            for b in (meta.get("bin") or {})}
    tools = {}
    for command in re.split(r"&&|;|\|\|", pkg.get("scripts", {}).get("build", "")):
        words = command.split()
        if not words:
            continue
        tool = words[0]
        if tool in bins:
            tools[tool] = "lock:" + bins[tool]
        else:
            problems.append("unlocked-helper:" + tool)
    plan = {"runtime": runtime, "install": "npm ci --no-audit --no-fund", "build": pkg.get("scripts", {}).get("build"),
            "tools": tools}
    body = {"decision": "blocked" if problems else "isolated-plan", "problems": problems, "plan": plan}
    return {**body, "digest": digest(body)}


def expected_routes(tree):
    app = Path(tree) / "app"
    routes = set()
    for path in app.rglob("*"):
        rel = path.relative_to(app)
        if path.name in ("page.tsx", "route.ts"):
            parts = rel.parent.parts
            routes.add("/" + "/".join(parts) if parts else "/")
        elif path.name == "icon.svg" and rel.parent == Path("."):
            routes.add("/icon.svg")
    return sorted(routes)


def inspect_routes(tree, manifest):
    """R06.21 Compare the generated route manifest with the routes the fetched tree defines."""
    built = sorted(v for v in manifest.values() if not v.startswith("/_"))
    want = expected_routes(tree)
    return {"decision": "match" if built == want else "mismatch", "missing": sorted(set(want) - set(built)),
            "unexpected": sorted(set(built) - set(want)), "routes": len(built)}


def compare_behaviour(snapshot, replay):
    """R06.22 Replay recorded search URLs; ordered IDs and detail fields must equal the reviewed snapshot."""
    problems = []
    for url, reviewed in sorted(snapshot.items()):
        got = replay(url)
        if [r["id"] for r in got] != [r["id"] for r in reviewed]:
            problems.append("order:" + url)
            continue
        for old, new in zip(reviewed, got):
            if digest(old["fields"]) != digest(new["fields"]):
                problems.append(f'fields:{url}:{old["id"]}')
    return {"decision": "mismatch" if problems else "same-as-reviewed", "problems": problems,
            "queries": len(snapshot)}


def verify_private_recovery(evidence, restricted, checkpoint_id):
    """R06.23 Only a private restore receipt resolved in restricted storage can satisfy private recovery."""
    public = [e for e in evidence if e["kind"] == "public-build-log"]
    receipts = [e for e in evidence if e["kind"] == "private-restore-receipt"]
    base = {"public_build": "present" if public else "absent", "checkpoint": checkpoint_id}
    if not receipts:
        return {**base, "decision": "not-satisfied", "reason": "no-private-receipt", "label": "public-only"}
    for receipt in receipts:
        record = restricted.get(receipt["ref"])
        if record is None:
            reason = "receipt-unresolved"
        elif record.get("storage") != "restricted":
            reason = "receipt-not-restricted"
        elif record.get("checkpoint") != checkpoint_id:
            reason = "checkpoint-mismatch"
        elif digest(record) != receipt["digest"]:
            reason = "receipt-digest-mismatch"
        else:
            return {**base, "decision": "private-recovery-verified", "receipt": receipt["ref"]}
    return {**base, "decision": "not-satisfied", "reason": reason, "label": "public-only"}


def backup_risk(copies):
    """R06.24 Group verified restorable copies by storage location; one surviving location carries a risk entry."""
    locations = {}
    for copy in copies:
        if copy.get("verified_restorable"):
            locations.setdefault(copy["component"], set()).add(copy["volume"])
    components = sorted({c["component"] for c in copies})
    risks = [{"component": c, "locations": sorted(locations.get(c, ())), "risk":
              "no-verified-copy" if not locations.get(c) else "single-location"}
             for c in components if len(locations.get(c, ())) < 2]
    return {"components": {c: sorted(locations.get(c, ())) for c in components}, "risks": risks}


def handover(revision, inventory, next_owner, rollback):
    """R06.25 Resolve the handover revision in the recovery set and name the next owner and last recoverable one."""
    recoverable = [r for r in inventory if r.get("recoverable")]
    last = max(recoverable, key=lambda r: r["at"])["revision"] if recoverable else None
    if not next_owner:
        return {"decision": "rejected", "reason": "no-next-owner", "last_recoverable": last}
    if revision not in {r["revision"] for r in recoverable}:
        return {"decision": "rejected", "reason": "revision-not-recoverable", "revision": revision,
                "last_recoverable": last, "next_owner": next_owner}
    return {"decision": "handover-ready", "revision": revision, "next_owner": next_owner,
            "last_recoverable": last, "rollback": rollback}


def recovery_label(public_reproduced, private_result, risks):
    """R06-5 Call a recovery full only once a restricted receipt verifies; otherwise it stays public-only."""
    if not public_reproduced:
        return {"label": "not-recovered", "risks": risks}
    if private_result.get("decision") != "private-recovery-verified":
        return {"label": "public-only", "reason": private_result.get("reason"), "risks": risks}
    return {"label": "full-private-recovery", "risks": risks}
