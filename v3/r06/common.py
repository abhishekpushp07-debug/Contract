"""R06 shared helpers: canonical digests and a deterministic git runner for disposable repositories."""
import hashlib
import json
import os
import subprocess
from pathlib import Path

SYNTHETIC = True
_IDENTITY = {"GIT_AUTHOR_NAME": "Synthetic Builder", "GIT_AUTHOR_EMAIL": "builder@example.invalid",
             "GIT_COMMITTER_NAME": "Synthetic Builder", "GIT_COMMITTER_EMAIL": "builder@example.invalid"}


def canon(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def digest(value):
    return hashlib.sha256(canon(value)).hexdigest()


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def git_env(when="2026-12-14T10:00:00+00:00"):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(_IDENTITY, GIT_AUTHOR_DATE=when, GIT_COMMITTER_DATE=when, GIT_CONFIG_NOSYSTEM="1",
               GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT="0", LC_ALL="C")
    return env


def git(repo, *args, when="2026-12-14T10:00:00+00:00", check=True):
    """Run git in a disposable repository with a fixed identity, clock and no user config."""
    result = subprocess.run(["git", "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null",
                             "-c", "protocol.file.allow=always", *args],
                            cwd=repo, env=git_env(when), capture_output=True, text=True)
    if check and result.returncode:
        raise RuntimeError(f"git {args[0]} failed: {result.stderr.strip()}")
    return result


def init_repo(path, bare=False):
    path = Path(path)
    path.mkdir(parents=True, exist_ok=True)
    git(path, "init", "-q", "-b", "main", *(["--bare"] if bare else []))
    return path


def write_files(root, files):
    for name, data in files.items():
        target = Path(root, name)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data if isinstance(data, bytes) else data.encode())


def commit_all(repo, message, when="2026-12-14T10:00:00+00:00"):
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "--allow-empty", "-m", message, when=when)
    return git(repo, "rev-parse", "HEAD").stdout.strip()


def rev(repo, name):
    return git(repo, "rev-parse", name).stdout.strip()
