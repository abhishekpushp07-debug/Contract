"""Edition files and their manifest, for any source (L06.03): the write rules of gepnic_export
(canonical bytes named by their sha256, temp file + fsync + rename, then current.json, KEEP newest
files kept, old temp files removed) with a file prefix and an explicit stale_after.

    publish(root, prefix, payload, count, generated, until)   -> (sha256, changed)

The file is named <prefix>-<first 16 hex digits of the sha256>.json. Nothing is written while the
file is in place and current.json is exactly the manifest this call would write; if only the
manifest differs, the manifest alone is rewritten. The edition file is always written before
the manifest that names it. Run one writer at a time per directory.
"""
from datetime import timezone
from hashlib import sha256
import json
from pathlib import Path
import re
import stat
import time

from live import gepnic_export as ex
from live import gepnic_store as st

KEYS = {"count", "edition", "file", "generated_at", "stale_after"}


def stamp(moment):
    """An aware instant as the manifest writes it, in UTC."""
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _kept(root, digest, name, count, generated, until):
    """True when current.json is exactly the manifest this write would make."""
    try:
        m = json.loads((root / "current.json").read_bytes())
        return (set(m) == KEYS and (m["edition"], m["file"], m["count"], m["generated_at"], m["stale_after"])
                == (digest, name, count, stamp(generated), stamp(until)))
    except (OSError, ValueError, TypeError, KeyError):
        return False


def prune(root, prefix, current):
    """Keep `current` and the newest other regular files of this prefix, ex.KEEP in all, and remove
    temp files older than ex.TMP_AGE. Best effort."""
    pattern = re.compile(re.escape(prefix) + r"-[0-9a-f]{16}\.json")
    try:
        entries = [(p, p.lstat()) for p in root.iterdir()]
        others = sorted(((s.st_mtime_ns, p.name, p) for p, s in entries if stat.S_ISREG(s.st_mode)
                         and pattern.fullmatch(p.name) and p.name != current), reverse=True)
        old = [p for p, s in entries if stat.S_ISREG(s.st_mode) and p.name.startswith(".gepnic-")
               and p.name.endswith(".tmp") and s.st_mtime < time.time() - ex.TMP_AGE]
        for path in [p for *_, p in others[ex.KEEP - 1:]] + old:
            path.unlink(missing_ok=True)
    except OSError:
        pass  # the next write prunes again


def publish(root, prefix, payload, count, generated, until):
    """(sha256, changed): the edition file unless it is in place, then current.json unless kept."""
    digest = sha256(payload).hexdigest()
    name = f"{prefix}-{digest[:16]}.json"
    in_place = ex._bytes(root / name) == payload
    if in_place and _kept(root, digest, name, count, generated, until):
        return digest, False
    if not in_place:
        ex.write_atomic(root / name, payload)
    ex.write_atomic(root / "current.json", st.canon(
        {"count": count, "edition": digest, "file": name, "generated_at": stamp(generated), "stale_after": stamp(until)}))
    prune(root, prefix, name)
    return digest, True
