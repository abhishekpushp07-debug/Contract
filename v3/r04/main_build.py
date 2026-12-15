"""R04 group 5: build record controls for runtime pins, frozen installs, type checks, clean builds and receipts."""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from v3.r04.main_common import digest, sha256, tree_listing, write_exclusive

SYNTHETIC = True
ROOT = Path(__file__).resolve().parents[2]
EXCLUDE = (".next", "node_modules", ".git", "tsconfig.tsbuildinfo", "__pycache__")
PRIOR_OUTPUTS = (".next", "tsconfig.tsbuildinfo", "node_modules/.cache")


def clean_env(home):
    """R04.21 A minimal environment: only PATH entries for the pinned runtime and system tools, and a private HOME."""
    node_dir = str(Path(shutil.which("node")).resolve().parent)
    return {"PATH": os.pathsep.join([node_dir, "/usr/bin", "/bin"]), "HOME": str(home), "LANG": "C.UTF-8"}


def capture_runtime(home):
    """R04.21 Read runtime and package manager versions from a clean shell."""
    env = clean_env(home)
    out = {}
    for name, cmd in (("node", ["node", "--version"]), ("npm", ["npm", "--version"])):
        result = subprocess.run(["env", "-i", *[f"{k}={v}" for k, v in env.items()], *cmd],
                                capture_output=True, text=True, timeout=60)
        out[name] = result.stdout.strip().lstrip("v")
    return out


def compare_runtime(observed, recorded):
    """R04.21 Accept a build comparison only when every runtime's major.minor is in the recorded set."""
    outside = []
    for name in sorted(recorded):
        version = observed.get(name, "")
        if ".".join(version.split(".")[:2]) not in recorded[name]:
            outside.append(name)
    return {"valid": not outside, "outside": outside, "digest": digest([observed, recorded])}


def frozen_install(project, cache, offline=True):
    """R04.22 Run the lockfile's frozen install and compare the lockfile SHA-256 before and after."""
    project = Path(project)
    lock = project / "package-lock.json"
    before = sha256(lock.read_bytes())
    cmd = ["npm", "ci", "--no-audit", "--no-fund", "--cache", str(cache)]
    cmd.append("--offline" if offline else "--prefer-offline")
    env = dict(os.environ, npm_config_update_notifier="false")
    result = subprocess.run(cmd, cwd=project, capture_output=True, text=True, timeout=900, env=env)
    after = sha256(lock.read_bytes())
    code = re.search(r"npm error code (\w+)", result.stderr)
    missing = sorted(set(re.findall(r"Missing: (\S+) from lock file", result.stderr)))
    return {"exit": result.returncode, "stopped": result.returncode != 0, "code": code and code.group(1),
            "missing": missing, "lock_before": before, "lock_after": after, "lock_unchanged": before == after}


def type_check(project, command):
    """R04.23 Run a clean type check and list TypeScript error codes by relative file."""
    result = subprocess.run(command, cwd=project, capture_output=True, text=True, timeout=900)
    errors = sorted(set(re.findall(r"^(\S+?)\(\d+,\d+\): error (TS\d+)", result.stdout + result.stderr, re.M)))
    return {"exit": result.returncode, "errors": errors, "digest": digest([result.returncode, errors])}


FIXTURE_PAGE = "app/r04-typecheck-fixture/page.tsx"


def fresh_type_check(src, dest, fixture=False):
    """R04.23 Copy the checkout, link its installed packages, optionally add the page fixture, run typegen and tsc."""
    tree = scratch_copy(src, dest)
    (tree / "node_modules").symlink_to(Path(src).resolve() / "node_modules", target_is_directory=True)
    if fixture:
        page = tree / FIXTURE_PAGE
        page.parent.mkdir(parents=True)
        page.write_text(TYPE_FIXTURE)
    prior = prior_outputs(tree)
    result = type_check(tree, ["npm", "run", "typecheck"])
    result.update(prior_outputs=prior, route_types=(tree / ".next" / "types").is_dir())
    return tree, result


def scratch_copy(src, dest, exclude=EXCLUDE):
    """R04.24 Copy a tree without prior build output, dependencies, VCS data or caches (stands in for rsync --exclude)."""
    names = set(exclude)
    shutil.copytree(src, dest, symlinks=True, ignore=lambda d, entries: [e for e in entries if e in names])
    return Path(dest)


def prior_outputs(tree):
    return [rel for rel in PRIOR_OUTPUTS if (Path(tree) / rel).exists()]


def clean_build(tree, builder):
    """R04.24 Refuse inputs that carry earlier build output or caches; otherwise build and record routes."""
    found = prior_outputs(tree)
    if found:
        return {"decision": "refused", "reason": "prior-build-output-present", "found": found}
    source = source_manifest(tree)
    exit_code = builder(Path(tree))
    manifest = Path(tree) / ".next" / "app-path-routes-manifest.json"
    if exit_code or not manifest.is_file():
        return {"decision": "failed", "exit": exit_code}
    routes = sorted(set(json.loads(manifest.read_text()).values()))
    return {"decision": "built", "routes": routes, "digest": digest(routes), "source": source}


def synthetic_builder(tree):
    """R04.24 Stand-in builder: derive app routes from page and route files into a fresh output directory."""
    out = tree / ".next"
    out.mkdir()
    routes = {}
    for path in sorted((tree / "app").rglob("*")):
        if path.stem in ("page", "route") and path.suffix in (".tsx", ".ts"):
            rel = path.relative_to(tree / "app").parent.as_posix()
            routes["/" + (rel + "/" if rel != "." else "") + path.stem] = "/" + ("" if rel == "." else rel)
    (out / "app-path-routes-manifest.json").write_text(json.dumps(routes, sort_keys=True))
    return 0


def source_manifest(tree, exclude=EXCLUDE):
    rows = [r for r in tree_listing(tree, skip=set(exclude)) if r[0] not in exclude]
    return {"files": len(rows), "digest": digest(rows)}


def build_manifest(build_dir, lock_sha, source_digest):
    """R04.25 Build output manifest stamped with the lockfile and the source digest taken before the build."""
    rows = [r for r in tree_listing(build_dir) if not r[0].startswith("cache/")]
    return {"files": len(rows), "digest": digest(rows), "lock_sha256": lock_sha, "source_digest": source_digest}


def record_receipt(receipts, candidate, source, build, lock_sha):
    """R04.25 One receipt per candidate pairing source, build and lockfile digests; never overwritten."""
    if build["lock_sha256"] != lock_sha:
        return {"decision": "rejected", "reason": "build-from-other-lockfile"}
    if build.get("source_digest") != source["digest"]:
        return {"decision": "rejected", "reason": "build-from-other-source"}
    receipt = {"candidate": candidate, "source_digest": source["digest"], "build_digest": build["digest"],
               "lock_sha256": lock_sha}
    Path(receipts).mkdir(parents=True, exist_ok=True)
    write = write_exclusive(Path(receipts) / (candidate + ".json"), receipt)
    decision = {"written": "recorded", "identical": "already-recorded", "conflict": "rejected"}[write]
    out = {"decision": decision, "receipt": receipt, "digest": digest(receipt)}
    if write == "conflict":
        out["reason"] = "candidate-already-has-another-receipt"
    return out


def review_state(receipt, lock_sha, source_digest):
    """R04-5 A changed dependency or source invalidates the build record and asks for a new build and review."""
    reasons = []
    if receipt["lock_sha256"] != lock_sha:
        reasons.append("dependency-changed")
    if receipt["source_digest"] != source_digest:
        reasons.append("source-changed")
    return {"state": "rebuild-and-review" if reasons else "current", "reasons": reasons}


TYPE_FIXTURE = """// SYNTHETIC R04.23 fixture: a numeric value where a string property is required.
function Heading({ title }: { title: string }) {
  return <h1>{title}</h1>;
}
export default function Page() {
  return <Heading title={42} />;
}
"""


def rehearse(src, scratch, out):
    """R04-5 Hand-run rehearsal on a scratch copy; touches the home npm cache and may use the network."""
    scratch = Path(scratch)
    scratch.mkdir(parents=True, exist_ok=False)
    tree = scratch_copy(src, scratch / "candidate")
    obs = {"copy": {"excluded": list(EXCLUDE), "prior_outputs": prior_outputs(tree)}}
    obs["runtime"] = capture_runtime(scratch)
    # Not offline: npm ci --prefer-offline against the user's own ~/.npm cache, so a cache miss is fetched from the
    # npm registry and new entries are written under ~/.npm. Tests never call this; they use a temporary cache with
    # --offline. Observations still carry no absolute paths.
    cache = Path.home() / ".npm"
    obs["install_a"] = frozen_install(tree, cache, offline=False)
    manifest = tree / "package.json"
    original = manifest.read_bytes()
    extra = tree / "vendor" / "r04-extra"
    extra.mkdir(parents=True)
    (extra / "package.json").write_text('{"name":"r04-extra","version":"1.0.0"}\n')
    changed = json.loads(original)
    changed["dependencies"]["r04-extra"] = "file:vendor/r04-extra"
    manifest.write_text(json.dumps(changed, indent=2) + "\n")
    obs["install_b"] = frozen_install(tree, cache, offline=False)
    obs["install_b"]["node_modules_kept"] = (tree / "node_modules" / "next").is_dir()
    manifest.write_bytes(original)
    shutil.rmtree(tree / "vendor")
    lock_sha = sha256((tree / "package-lock.json").read_bytes())

    def next_build(path):
        return subprocess.run(["npm", "run", "build"], cwd=path, capture_output=True, text=True, timeout=1500).returncode
    obs["build"] = clean_build(tree, next_build)
    if obs["build"]["decision"] == "built":
        source = obs["build"]["source"]
        build = build_manifest(tree / ".next", lock_sha, source["digest"])
        obs["receipt_a"] = record_receipt(scratch / "receipts", "cand-scratch", source, build, lock_sha)
        obs["receipt_a2"] = record_receipt(scratch / "receipts", "cand-scratch", source, build, lock_sha)
        other = dict(build, lock_sha256=sha256(b"another lockfile (synthetic)"))
        obs["receipt_b"] = record_receipt(scratch / "receipts", "cand-scratch-b", source, other, lock_sha)
        obs["review_after_dependency_change"] = review_state(obs["receipt_a"]["receipt"], other["lock_sha256"],
                                                             source["digest"])
        obs["cache_present_after_build"] = (tree / ".next" / "cache").exists()
    shutil.rmtree(tree / ".next", ignore_errors=True)
    for leftover in ("tsconfig.tsbuildinfo",):
        (tree / leftover).unlink(missing_ok=True)
    obs["typecheck_a"] = type_check(tree, ["npm", "run", "typecheck"])
    fixture = tree / "app" / "r04-typecheck-fixture" / "page.tsx"
    fixture.parent.mkdir()
    fixture.write_text(TYPE_FIXTURE)
    obs["typecheck_b"] = type_check(tree, ["npm", "run", "typecheck"])
    shutil.rmtree(fixture.parent)
    Path(out).write_text(json.dumps(obs, indent=1, sort_keys=True) + "\n")
    return obs


def main(argv=None):
    parser = argparse.ArgumentParser(prog="r04-build")
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("rehearse")
    run.add_argument("--scratch", required=True)
    run.add_argument("--out", required=True)
    args = parser.parse_args(argv)
    rehearse(ROOT, args.scratch, args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
