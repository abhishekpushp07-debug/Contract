"""R06 group 3: change control in disposable git trees (reversible groups, staged diff, rights, findings, digest)."""
import os
import re
import stat
import subprocess
import sys
from pathlib import Path

from v3.r06.common import digest, git, sha256

SYNTHETIC = True
SECRET_PATTERNS = {
    "private-key": r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    "github-token": r"\bgh[pousr]_[A-Za-z0-9]{36}\b",
    "aws-key-id": r"\bAKIA[0-9A-Z]{16}\b",
    "bearer-token": r"(?i)authorization:\s*bearer\s+[A-Za-z0-9._-]{20,}",
}


def _check(tree, code):
    result = subprocess.run([sys.executable, "-I", "-B", "-c", "import sys; sys.path.insert(0, '.')\n" + code],
                            cwd=tree, capture_output=True, text=True, timeout=30)
    return "pass" if result.returncode == 0 else "fail"


def reverse_group(repo, groups, name, scratch):
    """R06.11 Revert one reviewed group in a disposable clone and rerun every other group's focused check."""
    blockers = sorted(g for g, spec in groups.items() if name in spec.get("depends_on", ()))
    if blockers:
        return {"decision": "refused", "reason": "dependent-groups", "groups": blockers}
    tree = Path(scratch) / ("reverse-" + name)
    git(scratch, "clone", "-q", "--no-local", str(repo), str(tree))
    for commit in reversed(groups[name]["commits"]):
        git(tree, "revert", "--no-edit", commit)
    base = groups[name]["base"]
    restored = all(git(tree, "diff", "--quiet", base, "HEAD", "--", path, check=False).returncode == 0
                   for path in groups[name]["paths"])
    checks = {g: _check(tree, spec["check"]) for g, spec in sorted(groups.items()) if g != name}
    untouched = {g: digest(sorted((p, sha256((tree / p).read_bytes())) for p in spec["paths"]))
                 for g, spec in sorted(groups.items()) if g != name}
    ok = restored and all(v == "pass" for v in checks.values())
    return {"decision": "independent" if ok else "entangled", "reverted": name, "restored": restored,
            "checks": checks, "untouched": untouched, "tree": git(tree, "rev-parse", "HEAD^{tree}").stdout.strip()}


def check_all(repo, groups):
    return {g: _check(repo, spec["check"]) for g, spec in sorted(groups.items())}


def staged_changes(repo):
    out = git(repo, "diff", "--cached", "--name-status", "-M").stdout
    rows = []
    for line in out.splitlines():
        parts = line.split("\t")
        rows.append({"status": parts[0][0], "score": parts[0][1:], "paths": parts[1:]})
    return rows


def inspect_staged(repo, reviewed):
    """R06.12 Every staged add, delete, modify and rename (both names) must be on the reviewed change list."""
    allowed = {(r[0], tuple(r[1:])) for r in reviewed}
    unlisted, matched = [], []
    for row in staged_changes(repo):
        key = (row["status"], tuple(row["paths"]))
        (matched if key in allowed else unlisted).append(row["status"] + " " + " -> ".join(row["paths"]))
    missing = sorted(" ".join([s, " -> ".join(p)]) for s, p in allowed - {
        (r["status"], tuple(r["paths"])) for r in staged_changes(repo)})
    decision = "blocked" if unlisted or missing else "matches-review"
    return {"decision": decision, "matched": sorted(matched), "unlisted": sorted(unlisted), "missing": missing}


def second_review(artifact, reuse_record):
    """R06.13 Rescan the assembled artifact for secrets and join each asset hash to the current reuse record."""
    artifact = Path(artifact)
    secrets, assets, unrecorded = [], [], []
    compiled = {k: re.compile(v.encode()) for k, v in SECRET_PATTERNS.items()}
    for path in sorted(p for p in artifact.rglob("*") if p.is_file()):
        rel, data = path.relative_to(artifact).as_posix(), path.read_bytes()
        secrets += [{"path": rel, "kind": k} for k, rx in compiled.items() if rx.search(data)]
        if path.suffix.lower() in (".woff", ".woff2", ".ttf", ".otf", ".svg", ".png", ".jpg", ".webp"):
            record = reuse_record.get(sha256(data))
            assets.append({"path": rel, "record": record and record["id"]})
            if not record or not record.get("reuse_allowed"):
                unrecorded.append(rel)
    reasons = (["secret:" + s["path"] for s in secrets] + ["no-reuse-record:" + p for p in unrecorded])
    return {"decision": "fail" if reasons else "pass", "reasons": reasons, "assets": assets}


def resolve_findings(findings, candidate_digest, fixtures):
    """R06.14 Each finding needs a disposition and a retest of its own failing fixture on this candidate."""
    rows, problems = [], []
    for f in sorted(findings, key=lambda f: f["id"]):
        retest = f.get("retest") or {}
        issue = None
        if f.get("disposition") not in ("fixed", "accepted-risk") or not f.get("rationale"):
            issue = "no-disposition"
        elif retest.get("candidate") != candidate_digest:
            issue = "retest-candidate-mismatch"
        elif retest.get("fixture") != f["failing_fixture"]:
            issue = "retest-fixture-mismatch"
        else:
            rerun = fixtures[f["failing_fixture"]](candidate_digest)
            if rerun != retest.get("result") or (f["disposition"] == "fixed" and rerun != "pass"):
                issue = "retest-result-mismatch"
        if issue:
            problems.append(f'{issue}:{f["id"]}')
        rows.append({"id": f["id"], "resolved": issue is None})
    return {"decision": "blocked" if problems else "resolved", "problems": problems, "findings": rows}


def freeze_manifest(root, paths):
    """R06.15 Sorted manifest of reviewed paths with git-style modes and content hashes, plus its digest."""
    rows = []
    for rel in sorted(paths):
        st = os.stat(Path(root, rel))
        mode = "100755" if st.st_mode & stat.S_IXUSR else "100644"
        rows.append([rel, mode, sha256(Path(root, rel).read_bytes())])
    return {"entries": rows, "digest": digest(rows)}


def compare_frozen(root, frozen):
    current = freeze_manifest(root, [r[0] for r in frozen["entries"]])
    changed = sorted(a[0] for a, b in zip(frozen["entries"], current["entries"]) if a != b)
    return {"decision": "match" if current["digest"] == frozen["digest"] else "post-review-edit",
            "changed": changed, "digest": current["digest"]}
