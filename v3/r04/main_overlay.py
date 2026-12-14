"""R04 group 1: stage overlays on a scratch candidate only after parent, digest, retry and review checks."""
import json
import os
import re
import shutil
import stat
import subprocess
from pathlib import Path

from v3.r04.main_common import SKIP_DIRS, append_jsonl, digest, read_jsonl, sha256, tree_digest
from v3.r04.main_fixtures import git

_BASE = re.compile(r"^base-commit: ([0-9a-f]{40})$", re.M)
_PATH = re.compile(r"^diff --git a/(\S+) b/(\S+)$", re.M)


def parse_overlay(data):
    """R04.01 Read the base commit and a header-independent digest of the diff body."""
    text = data.decode("utf-8")
    base = _BASE.search(text)
    start = text.find("diff --git ")
    if start < 0:
        return {"base": base and base.group(1), "digest": "", "paths": [], "body": ""}
    end = len(text)
    for marker in ("\nbase-commit: ", "\n-- \n"):
        at = text.find(marker, start)
        if at >= 0:
            end = min(end, at)
    body = text[start:end].rstrip("\n") + "\n"
    paths = sorted({m.group(2) for m in _PATH.finditer(body)})
    return {"base": base and base.group(1), "digest": sha256(body), "paths": paths, "body": body}


def relation(repo, base, commit):
    """R04.01 Classify an overlay parent against the candidate commit in a throwaway repository."""
    if base == commit:
        return "same"
    if repo is None:
        return "unknown"
    known = git(repo, "cat-file", "-e", base + "^{commit}")
    if known.returncode:
        return "unknown"
    older = git(repo, "merge-base", "--is-ancestor", base, commit)
    return "older" if older.returncode == 0 else "unrelated"


def _record(log_path, row):
    if not any(r.get("key") == row["key"] and r.get("decision") == row["decision"]
               for r in read_jsonl(log_path)):
        append_jsonl(log_path, row)
    return row


def stage_overlay(candidate, manifest, patch_path, log_path, repo=None):
    """R04.01/R04.03 Apply one overlay to the scratch candidate once, and only onto its own parent."""
    candidate = Path(candidate)
    overlay = parse_overlay(Path(patch_path).read_bytes())
    before = tree_digest(candidate)
    key = (overlay["base"] or "none") + ":" + overlay["digest"]
    if not overlay["base"] or not overlay["digest"]:
        return _record(log_path, {"decision": "rejected", "reason": "missing-parent", "key": key, "tree": before})
    if overlay["base"] != manifest["commit"]:
        return _record(log_path, {"decision": "rejected", "reason": "parent-mismatch", "key": key,
                                  "relation": relation(repo, overlay["base"], manifest["commit"]),
                                  "tree": before})
    applied = [r for r in read_jsonl(log_path) if r["decision"] == "applied"]
    if any(r["key"] == key for r in applied):
        return {"decision": "already-applied", "key": key, "tree": before}
    expected = applied[-1]["tree_after"] if applied else digest(sorted(manifest["files"].items()))
    if before != expected:
        return _record(log_path, {"decision": "rejected", "reason": "candidate-drift", "key": key, "tree": before})
    body = overlay["body"].encode()
    if git(candidate, "apply", "--check", "-", data=body).returncode:
        return _record(log_path, {"decision": "rejected", "reason": "does-not-apply", "key": key, "tree": before})
    if git(candidate, "apply", "-", data=body).returncode:
        raise RuntimeError("overlay apply failed after a clean check")
    after = tree_digest(candidate)
    return _record(log_path, {"decision": "applied", "key": key, "base": overlay["base"],
                              "patch_digest": overlay["digest"], "paths": overlay["paths"],
                              "tree_before": before, "tree_after": after})


_RETRY_REGISTRATION = re.compile(r"^\+(?!\+).*\bretryButton\.addEventListener\(\s*[\"']click[\"']", re.M)
_HARNESS = r"""
import { pathToFileURL } from "node:url";
const mod = await import(pathToFileURL(process.argv[1]).href);
const retryButton = new EventTarget(), moreButton = new EventTarget();
let registrations = 0;
const add = retryButton.addEventListener.bind(retryButton);
retryButton.addEventListener = (type, handler, options) => {
  if (type === "click") registrations += 1;
  return add(type, handler, options);
};
const calls = [];
mod.mount(retryButton, moreButton, (kind, signal) => { calls.push({ kind, signal }); return Promise.resolve(kind); });
const retries = () => calls.filter(c => c.kind === "retry");
retryButton.dispatchEvent(new Event("click"));
const perClick = retries().length;
retryButton.dispatchEvent(new Event("click"));
const stale = retries().slice(0, perClick), latest = retries().slice(perClick);
const staleAborted = perClick > 0 && stale.every(c => !!c.signal?.aborted) && latest.every(c => c.signal && !c.signal.aborted);
moreButton.dispatchEvent(new Event("click"));
const morePerClick = calls.filter(c => c.kind === "more").length;
console.log(JSON.stringify({ registrations, perClick, staleAborted, morePerClick }));
"""


def trace_retry(patch_path):
    """R04.02 Count retry click handlers that a patch adds."""
    return len(_RETRY_REGISTRATION.findall(parse_overlay(Path(patch_path).read_bytes())["body"]))


def click_once(page_file):
    """R04.02 Run the retry page in a disposable Node process and count requests per click."""
    result = subprocess.run(["node", "--input-type=module", "-e", _HARNESS, str(page_file)],
                            capture_output=True, text=True, timeout=30)
    if result.returncode:
        raise RuntimeError("retry harness failed")
    return json.loads(result.stdout)


def reconcile_retry(fixture, patch_paths, workdir):
    """R04.02 Apply retry patches in order to a fresh copy and keep a single, effective retry handler."""
    run = Path(workdir)
    if run.exists():
        shutil.rmtree(run)
    shutil.copytree(fixture, run)
    traced = [trace_retry(p) for p in patch_paths]
    for patch in patch_paths:
        body = parse_overlay(Path(patch).read_bytes())["body"].encode()
        if git(run, "apply", "--check", "-", data=body).returncode:
            return {"decision": "rejected", "reasons": ["does-not-apply"], "traced": traced}
        git(run, "apply", "-", data=body)
    observed = click_once(run / "web" / "retry.mjs")
    reasons = []
    if observed["registrations"] != 1 or sum(traced) > 1:
        reasons.append("second-retry-handler")
    if observed["perClick"] != 1:
        reasons.append("extra-requests-per-click")
    if not observed["staleAborted"]:
        reasons.append("earlier-fix-lost")
    return {"decision": "rejected" if reasons else "reconciled", "reasons": reasons, "traced": traced,
            "observed": observed, "tree": tree_digest(run)}


def assembled_entries(root, skip=SKIP_DIRS):
    """R04.05 Every entry under root without following links: (path, sha256, kind) for files, links and specials."""
    root = Path(root)
    rows = []
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames[:] = sorted(d for d in dirnames if d not in skip)
        for name in dirnames + filenames:
            path = Path(dirpath) / name
            rel = path.relative_to(root).as_posix()
            if path.is_symlink():
                rows.append((rel, sha256("link:" + os.readlink(path)), "link"))
            elif name in filenames:
                if stat.S_ISREG(path.lstat().st_mode):
                    rows.append((rel, sha256(path.read_bytes()), "file"))
                else:
                    rows.append((rel, sha256("special:%o" % stat.S_IFMT(path.lstat().st_mode)), "special"))
    return sorted(rows)


def join_review(tree, review_manifest, approved_merges=None):
    """R04.05 Join the assembled tree to reviewed hashes on relative path and SHA-256, links included."""
    reviewed = review_manifest["files"]
    merges = approved_merges or {}
    entries = assembled_entries(tree)
    present = {rel: sha for rel, sha, _ in entries}
    kinds = {rel: kind for rel, _, kind in entries}
    rows = []
    for rel in sorted(set(present) | set(reviewed) | set(merges)):
        sha = present.get(rel)
        if sha is None:
            status = "missing"
        elif reviewed.get(rel) == sha:
            status = "reviewed"
        elif merges.get(rel) == sha:
            status = "approved-merge"
        elif kinds[rel] != "file":
            status = "unreviewed-" + kinds[rel]
        elif rel in reviewed or rel in merges:
            status = "unreviewed-content"
        else:
            status = "unreviewed-file"
        rows.append({"path": rel, "sha256": sha, "status": status})
    problems = [r for r in rows if r["status"] not in ("reviewed", "approved-merge")]
    return {"ok": not problems, "problems": [(r["path"], r["status"]) for r in problems],
            "rows": rows, "digest": digest(rows)}
