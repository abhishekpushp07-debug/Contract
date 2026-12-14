"""R04 shared helpers: content digests, tree listings and exclusive JSON writes for the R04 controls."""
import hashlib
import json
import os
from pathlib import Path

SYNTHETIC = True
SKIP_DIRS = {".git", "__pycache__"}


def sha256(data):
    return hashlib.sha256(data if isinstance(data, bytes) else data.encode()).hexdigest()


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def digest(value):
    return sha256(canonical(value))


def tree_listing(root, skip=SKIP_DIRS):
    """R04 Sorted (relative path, sha256) pairs for every regular file under root."""
    root = Path(root)
    rows = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in skip)
        for name in filenames:
            path = Path(dirpath) / name
            if path.is_symlink() or not path.is_file():
                continue
            rows.append((path.relative_to(root).as_posix(), sha256(path.read_bytes())))
    return sorted(rows)


def tree_digest(root, skip=SKIP_DIRS):
    return digest(tree_listing(root, skip))


def write_exclusive(path, value):
    """R04 Create path once; return 'written', 'identical' or 'conflict' without replacing earlier bytes."""
    data = (canonical(value) + "\n").encode()
    path = Path(path)
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        return "identical" if path.read_bytes() == data else "conflict"
    with os.fdopen(fd, "wb") as handle:
        handle.write(data)
    return "written"


def read_jsonl(path):
    path = Path(path)
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def append_jsonl(path, row):
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(canonical(row) + "\n")
