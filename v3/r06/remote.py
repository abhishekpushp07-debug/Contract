"""R06 group 4: remote verification against disposable local repositories (read-only toward any real remote)."""
import re
from pathlib import Path

from v3.r06.common import digest, git

SYNTHETIC = True
FULL_ID = re.compile(r"^[0-9a-f]{40}$")


def ls_remote(remote, branch):
    """Read one branch with git ls-remote; returns the raw output text."""
    return git(Path(remote).resolve().parent, "ls-remote", str(remote), "refs/heads/" + branch).stdout


def tip_from(output, branch):
    for line in output.splitlines():
        sha, _, ref = line.partition("\t")
        if ref == "refs/heads/" + branch:
            return sha
    return None


def check_publication(record, candidate, branch, observed_tip, now):
    """R06.16 Release authority, scope, validity and the observed tip must all match before a proposal."""
    reasons = []
    if not record or not record.get("authority"):
        reasons.append("no-release-authority")
    else:
        if record["branch"] != branch:
            reasons.append("scope-branch-mismatch")
        if record["candidate"] != candidate:
            reasons.append("candidate-mismatch")
        if not record["valid_from"] <= now < record["valid_until"]:
            reasons.append("authority-not-valid-now")
        if observed_tip != record["reviewed_tip"]:
            reasons.append("unexpected-remote-tip")
    body = {"decision": "blocked" if reasons else "may-propose", "reasons": reasons, "observed_tip": observed_tip}
    return {**body, "digest": digest(body)}


def _refs(repo):
    return git(repo, "for-each-ref", "--format=%(refname) %(objectname)").stdout


def fast_forward_possible(repo, observed_tip, candidate):
    """R06.17 git merge-base --is-ancestor <observed tip> <candidate>; nothing is rewritten either way."""
    before = _refs(repo)
    result = git(repo, "merge-base", "--is-ancestor", observed_tip, candidate, check=False)
    if result.returncode not in (0, 1):
        return {"decision": "unknown-object", "rewrote": False}
    return {"decision": "fast-forward" if result.returncode == 0 else "divergent",
            "rewrote": _refs(repo) != before}


def dry_run(repo, observed_tip, candidate, approval):
    """R06.18 Diff the observed tip against the candidate and match each path's blob to the approval scope."""
    rows = git(repo, "diff", "--name-status", "--no-renames", observed_tip, candidate).stdout.splitlines()
    outgoing, uncovered = [], []
    for row in rows:
        status, path = row.split("\t", 1)
        blob = None if status == "D" else git(repo, "rev-parse", f"{candidate}:{path}").stdout.strip()
        outgoing.append([status, path, blob])
        if path not in approval or approval[path] != blob:
            uncovered.append(path)
    body = {"decision": "blocked" if uncovered else "within-approval", "outgoing": outgoing,
            "uncovered": sorted(uncovered)}
    return {**body, "digest": digest(body)}


def read_back(output, branch, recorded):
    """R06.19 The named remote branch must carry exactly the full recorded release commit ID."""
    if not FULL_ID.match(recorded or ""):
        return {"decision": "blocked", "reason": "recorded-id-not-full"}
    tip = tip_from(output, branch)
    if tip is None:
        return {"decision": "blocked", "reason": "branch-missing"}
    if tip != recorded:
        return {"decision": "blocked", "reason": "remote-commit-mismatch", "remote": tip, "recorded": recorded,
                "same_short_prefix": tip[:7] == recorded[:7]}
    return {"decision": "exact-match", "remote": tip}


def verify_checkout(target, recorded, approved_tree):
    target = Path(target)
    problems = []
    if (target / ".git/objects/info/alternates").exists():
        problems.append("shared-object-directory")
    commit = git(target, "rev-parse", "--verify", "-q", recorded + "^{commit}", check=False).stdout.strip()
    if commit != recorded:
        problems.append("recorded-commit-absent")
        return {"decision": "blocked", "problems": problems}
    tree = git(target, "write-tree").stdout.strip()
    if tree != approved_tree:
        problems.append("tree-mismatch")
    if git(target, "diff-files", "--quiet", check=False).returncode:
        problems.append("worktree-differs")
    return {"decision": "blocked" if problems else "reproduced", "problems": problems, "tree": tree}


def fresh_fetch(remote, branch, recorded, approved_tree, target, no_cache=False):
    """R06.20 Fetch the recorded revision into an empty repository (no shared objects) and verify its tree."""
    target = Path(target)
    target.mkdir(parents=True)
    git(target, "init", "-q")
    cache = ["-c", "core.commitGraph=false", "-c", "fetch.writeCommitGraph=false", "-c", "gc.auto=0"] if no_cache else []
    git(target, *cache, "fetch", "-q", "--no-tags", Path(remote).resolve().as_uri(), "refs/heads/" + branch)
    git(target, "read-tree", "-u", "--reset", recorded)
    return verify_checkout(target, recorded, approved_tree)
