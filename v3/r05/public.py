"""R05 group 1 controls: a clean-room restore of the public tree."""
import os
import re
from pathlib import Path

from v3.r05.common import Rejected, digest

PRIVATE_PREFIXES = ("private/", "evidence/", "data/archive.local.json")


# R05.01 -------------------------------------------------------------------
def preflight_empty(root):
    """R05.01 List every path (dotfiles included) under a proposed restore root."""
    root = Path(root)
    if root.is_symlink():
        return {"ok": False, "reason": "restore_root_is_link", "entries": []}
    if not root.exists():
        return {"ok": True, "reason": None, "entries": []}
    if not root.is_dir():
        return {"ok": False, "reason": "restore_root_not_directory", "entries": []}
    entries = []
    for current, dirs, files in os.walk(root, followlinks=False):
        rel = Path(current).relative_to(root)
        for name in sorted(dirs) + sorted(files):
            entries.append((rel / name).as_posix())
    entries.sort()
    return {"ok": not entries, "reason": "restore_root_not_empty" if entries else None,
            "entries": entries}


# R05.02 -------------------------------------------------------------------
def lock_tuples(lock):
    """R05.02 Expand a v2/v3 npm lockfile into path -> (name, version, integrity)."""
    out = {}
    for path, entry in (lock.get("packages") or {}).items():
        if not path or entry.get("link"):
            continue
        name = entry.get("name") or path.rsplit("node_modules/", 1)[-1]
        out[path] = {"name": name, "version": entry.get("version"),
                     "integrity": entry.get("integrity"), "optional": bool(entry.get("optional"))}
    return out


def plan_from_cache(lock, cache):
    """R05.02 Admit cache tarballs only when their exact tuple is in the lockfile."""
    allowed = {(t["name"], t["version"], t["integrity"]) for t in lock_tuples(lock).values()}
    names = {t["name"] for t in lock_tuples(lock).values()}
    admit, refuse = [], []
    for item in sorted(cache, key=lambda c: (c["name"], c["version"])):
        key = (item["name"], item["version"], item["integrity"])
        label = item["name"] + "@" + item["version"]
        if key in allowed:
            admit.append(label)
        elif item["name"] in names:
            refuse.append({"package": label, "reason": "integrity_or_version_not_locked"})
        else:
            refuse.append({"package": label, "reason": "unlisted_package"})
    return {"admit": admit, "refuse": refuse}


def unpacked_tuples(tree):
    """R05.02 Walk node_modules (nested too) and read each package's name and version."""
    import json
    tree = Path(tree)
    found = {}

    def visit(modules, prefix):
        if not modules.is_dir():
            return
        for child in sorted(modules.iterdir()):
            if child.name.startswith("."):
                continue
            if child.name.startswith("@") and child.is_dir():
                for sub in sorted(child.iterdir()):
                    take(sub, prefix + child.name + "/" + sub.name)
            else:
                take(child, prefix + child.name)

    def take(pkg, rel):
        manifest = pkg / "package.json"
        if pkg.is_symlink() or not manifest.is_file():
            return
        data = json.loads(manifest.read_text(encoding="utf-8"))
        found[rel] = {"name": data.get("name"), "version": data.get("version")}
        visit(pkg / "node_modules", rel + "/node_modules/")

    visit(tree / "node_modules", "node_modules/")
    return found


def compare_unpacked(lock, unpacked):
    """R05.02 Every unpacked package must be a locked path with the locked name and version."""
    locked = lock_tuples(lock)
    unlisted = sorted(set(unpacked) - set(locked))
    mismatched = sorted(p for p in set(unpacked) & set(locked)
                        if (unpacked[p]["name"], unpacked[p]["version"])
                        != (locked[p]["name"], locked[p]["version"]))
    absent = set(locked) - set(unpacked)
    missing = sorted(p for p in absent if not locked[p]["optional"])
    skipped_optional = sorted(p for p in absent if locked[p]["optional"])
    return {"ok": not (unlisted or mismatched or missing), "unlisted": unlisted,
            "mismatched": mismatched, "missing": missing, "skipped_optional": skipped_optional,
            "locked": len(locked), "unpacked": len(unpacked)}


# R05.03 -------------------------------------------------------------------
ENV_READ = re.compile(r"process\.env(?:\.([A-Z][A-Z0-9_]*)|\[\s*['\"]([A-Z][A-Z0-9_]*)['\"]\s*\])")
EXAMPLE_LINE = re.compile(r"^\s*([A-Z][A-Z0-9_]*)=(.*)$")


def config_reads(sources):
    """R05.03 Collect environment keys read by application sources (name -> text)."""
    keys = set()
    for text in sources.values():
        for a, b in ENV_READ.findall(text):
            keys.add(a or b)
    return sorted(keys)


def example_values(text):
    """R05.03 Parse KEY=value lines of a documented example, ignoring comments."""
    values = {}
    for line in text.splitlines():
        if line.lstrip().startswith("#"):
            continue
        m = EXAMPLE_LINE.match(line)
        if m:
            values[m.group(1)] = m.group(2).strip()
    return values


def recreate_config(reads, example_text, build_provided=(), inherited=None):
    """R05.03 Build the public config from the example only; inherited values are never used."""
    example = example_values(example_text)
    inherited = dict(inherited or {})
    env = {k: example[k] for k in sorted(example)}
    resolved = set(example) | set(build_provided)
    unresolved = sorted(k for k in reads if k not in resolved)
    ignored = sorted(k for k in inherited if k in reads)
    return {"env": env, "unresolved": unresolved, "ignored_inherited": ignored,
            "ok": not unresolved, "digest": digest(env)}


# R05.04 -------------------------------------------------------------------
def launch_plan(container, required_at_start):
    """R05.04 Decide whether the site starts from public and runtime mounts alone."""
    mounts = container.get("mounts", [])
    private = sorted(m["name"] for m in mounts if m.get("kind") == "private")
    usable = {}
    for m in mounts:
        if m.get("kind") in ("public", "runtime"):
            for f in m.get("files", []):
                usable[f] = m["name"]
    private_reads = sorted(f for f in required_at_start if f.startswith(PRIVATE_PREFIXES))
    missing = sorted(f for f in required_at_start if f not in usable)
    starts = not missing
    return {"starts": starts, "private_mounts": private, "private_reads": private_reads,
            "missing": missing,
            "clean": starts and not private and not private_reads}


def private_paths_present(paths):
    """R05.04 Report which private folders or files exist in a restored tree listing."""
    return sorted(p for p in paths if p.startswith(PRIVATE_PREFIXES) or p in ("private", "evidence"))


# R05.05 -------------------------------------------------------------------
def projection(record):
    """R05.05 Fields compared between an API detail and its source fixture record."""
    lots = [(lot.get("id"), lot.get("deadline"), lot.get("status", ""))
            for lot in record.get("lots", [])]
    return {"id": record.get("id"), "reference": record.get("reference"),
            "title": record.get("title"), "lots": sorted(lots, key=lambda x: str(x[0]))}


def verify_detail(health_status, requested_id, status, body, fixture):
    """R05.05 Healthy is not enough: the detail must be the requested archive record."""
    if health_status != 200:
        return {"ok": False, "reason": "unhealthy"}
    if status != 200 or not isinstance(body, dict):
        return {"ok": False, "reason": "detail_unavailable"}
    if body.get("id") != requested_id:
        return {"ok": False, "reason": "wrong_record", "returned": body.get("id")}
    source = next((r for r in fixture if r.get("id") == requested_id), None)
    if source is None:
        return {"ok": False, "reason": "not_in_fixture"}
    if digest(projection(body)) != digest(projection(source)):
        return {"ok": False, "reason": "record_differs"}
    return {"ok": True, "reason": None, "projection": digest(projection(body))}


# R05-1 --------------------------------------------------------------------
def clean_room_run(root, lock, cache, example_text, reads, container, required, service, probe_id, fixture,
                   build_provided=()):
    """R05-1 Compose the five public controls; a missing package stops the run visibly."""
    steps = []
    pre = preflight_empty(root)
    steps.append(("R05.01", pre["ok"]))
    if not pre["ok"]:
        return {"ok": False, "failed": "R05.01", "error": pre["reason"], "steps": steps, "service_started": False}
    plan = plan_from_cache(lock, cache)
    locked = {t["name"] + "@" + t["version"] for t in lock_tuples(lock).values() if not t["optional"]}
    missing = sorted(locked - set(plan["admit"]))
    ok = not missing and not plan["refuse"]
    steps.append(("R05.02", ok))
    if not ok:
        error = "missing_package: " + ", ".join(missing) if missing else "refused_package: " + plan["refuse"][0]["package"]
        return {"ok": False, "failed": "R05.02", "error": error, "steps": steps, "service_started": False}
    cfg = recreate_config(reads, example_text, build_provided)
    steps.append(("R05.03", cfg["ok"]))
    if not cfg["ok"]:
        return {"ok": False, "failed": "R05.03", "error": "unresolved_config", "steps": steps, "service_started": False}
    launch = launch_plan(container, required)
    steps.append(("R05.04", launch["clean"]))
    if not launch["clean"]:
        return {"ok": False, "failed": "R05.04", "error": "not_clean_launch", "steps": steps, "service_started": False}
    health, status, body = service(probe_id)
    detail = verify_detail(health, probe_id, status, body, fixture)
    steps.append(("R05.05", detail["ok"]))
    return {"ok": detail["ok"], "failed": None if detail["ok"] else "R05.05",
            "error": detail["reason"], "steps": steps, "service_started": True}
