"""R04 synthetic fixtures: throwaway git repositories, overlays, retry patches, packages and archive records."""
import io
import json
import os
import subprocess
import tarfile
from pathlib import Path

from v3.r04.main_common import tree_listing

SYNTHETIC = True
GIT_ENV = {
    "GIT_AUTHOR_NAME": "synthetic", "GIT_AUTHOR_EMAIL": "synthetic@example.invalid",
    "GIT_COMMITTER_NAME": "synthetic", "GIT_COMMITTER_EMAIL": "synthetic@example.invalid",
    "GIT_AUTHOR_DATE": "2026-12-01T00:00:00+0000", "GIT_COMMITTER_DATE": "2026-12-01T00:00:00+0000",
    "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1", "GIT_TERMINAL_PROMPT": "0",
}


def git_env(cwd):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_ENV)
    env["GIT_CEILING_DIRECTORIES"] = str(Path(cwd).resolve().parent)
    return env


def git(cwd, *args, data=None):
    return subprocess.run(["git", *args], cwd=cwd, input=data, capture_output=True, env=git_env(cwd))


def _out(cwd, *args):
    result = git(cwd, *args)
    if result.returncode:
        raise RuntimeError("synthetic git step failed: " + args[0])
    return result.stdout.decode().strip()


def _write(root, files):
    for rel, text in files.items():
        path = Path(root) / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)


def _commit(repo, files, message):
    _write(repo, files)
    _out(repo, "add", "-A")
    _out(repo, "commit", "-q", "-m", message)
    return _out(repo, "rev-parse", "HEAD")


def _patch(repo, base, files, message, branch):
    _out(repo, "checkout", "-q", "-b", branch, base)
    _commit(repo, files, message)
    text = _out(repo, "format-patch", "-1", "--stdout", "--no-signature", "--base=" + base)
    _out(repo, "checkout", "-q", "main")
    return text + "\n"


def export_tree(repo, commit, dest):
    data = subprocess.run(["git", "archive", "--format=tar", commit], cwd=repo, capture_output=True,
                          env=git_env(repo), check=True).stdout
    Path(dest).mkdir(parents=True, exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(data)) as archive:
        archive.extractall(dest, filter="data")
    return Path(dest)


RELEASE_1 = {
    "app/bihar/page.txt": "Bihar listing (synthetic)\n",
    "lib/notices.txt": "notice detail\nsource trace\n",
    "data/sample.txt": "synthetic archive records\n",
    "commands.json": '{"commands": ["audit", "ops", "pages", "retry"], "synthetic": true}\n',
}
RELEASE_2 = {"lib/notices.txt": "notice detail\nsource trace\nbidding route\n"}
ACCEPTED = {"app/bihar/page.txt": "Bihar listing (synthetic)\npreview link\n",
            "app/bihar/preview.txt": "Bihar preview (synthetic)\n"}
OLDER = {"app/bihar/page.txt": "Bihar listing (synthetic)\nolder preview link\n",
         "app/bihar/legacy.txt": "older Bihar preview (synthetic)\n"}
DOCS = {"data/sample.txt": "synthetic archive records\nsynthetic note\n"}


def overlay_repo(tmp):
    """R04.01 Two releases, an accepted overlay on release 2, an older overlay on release 1 and a sibling overlay."""
    tmp = Path(tmp)
    repo = tmp / "repo"
    repo.mkdir()
    _out(repo, "init", "-q", "-b", "main")
    r1 = _commit(repo, RELEASE_1, "release 1 (synthetic)")
    r2 = _commit(repo, RELEASE_2, "release 2 (synthetic)")
    patches = tmp / "patches"
    patches.mkdir()
    texts = {
        "accepted": _patch(repo, r2, ACCEPTED, "Bihar overlay (synthetic)", "accepted"),
        "older": _patch(repo, r1, OLDER, "older Bihar overlay (synthetic)", "older"),
        "docs": _patch(repo, r2, DOCS, "sibling overlay (synthetic)", "docs"),
    }
    paths = {}
    for name, text in texts.items():
        paths[name] = patches / ("0001-" + name + ".patch")
        paths[name].write_text(text)
    candidate = export_tree(repo, r2, tmp / "candidate")
    manifest = {"candidate": "cand-r2-synthetic", "commit": r2, "synthetic": True,
                "files": dict(tree_listing(candidate))}
    return {"repo": repo, "r1": r1, "r2": r2, "candidate": candidate, "manifest": manifest,
            "patches": paths, "log": tmp / "rehearsal.jsonl"}


RETRY_BASE = """// SYNTHETIC retry fixture for R04.02.
export function mount(retryButton, moreButton, load) {
  function retry() {
    return load("retry", undefined);
  }
  function more() {
    return load("more", undefined);
  }
  retryButton.addEventListener("click", retry);
  moreButton.addEventListener("click", more);
}
"""
RETRY_EARLIER = RETRY_BASE.replace("""  function retry() {
    return load("retry", undefined);
  }""", """  let current = null;
  function retry() {
    current?.abort();
    current = new AbortController();
    return load("retry", current.signal);
  }""")
RETRY_LATER = RETRY_EARLIER.replace("""  let current = null;
  function retry() {
""", """  let current = null;
  let attempts = 0;
  function retry() {
    attempts += 1;
""")
RETRY_NAIVE = RETRY_BASE.replace("""  moreButton.addEventListener("click", more);
}""", """  moreButton.addEventListener("click", more);
  retryButton.addEventListener("click", () => load("retry", new AbortController().signal));
}""")


def retry_fixture(tmp):
    """R04.02 A base retry page, the earlier fix, a reconciled later fix and an unreconciled later fix."""
    tmp = Path(tmp)
    repo = tmp / "retry-repo"
    repo.mkdir()
    _out(repo, "init", "-q", "-b", "main")
    base = _commit(repo, {"web/retry.mjs": RETRY_BASE}, "retry base (synthetic)")
    fixture = export_tree(repo, base, tmp / "retry-fixture")
    earlier_text = _patch(repo, base, {"web/retry.mjs": RETRY_EARLIER}, "earlier retry fix", "earlier")
    earlier_commit = _out(repo, "rev-parse", "earlier")
    later_text = _patch(repo, earlier_commit, {"web/retry.mjs": RETRY_LATER}, "later retry fix", "later")
    naive_text = _patch(repo, base, {"web/retry.mjs": RETRY_NAIVE}, "unreconciled retry fix", "naive")
    patches = {}
    for name, text in (("earlier", earlier_text), ("later", later_text), ("naive", naive_text)):
        patches[name] = tmp / ("retry-" + name + ".patch")
        patches[name].write_text(text)
    return {"fixture": fixture, "patches": patches}


ARCHIVE = [
    {"id": "bsbccl-nit43-2026", "state": "Bihar", "district": "Patna", "synthetic": True,
     "title": "Construction at Patna Civil Court", "hi": "पटना सिविल कोर्ट में निर्माण"},
    {"id": "meghalaya-crif-61", "state": "Meghalaya", "district": "East Garo Hills", "synthetic": True,
     "title": "Construction of a district road", "hi": "सड़क निर्माण"},
    {"id": "iitk-dec-47", "state": "Uttar Pradesh", "district": "Kanpur Nagar", "synthetic": True,
     "title": "Cleaning campus water tanks", "hi": "पानी की टंकी की सफाई"},
]


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, sort_keys=True, indent=1) + "\n")
    return path
