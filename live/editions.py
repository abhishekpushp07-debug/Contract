"""Merge source editions into the one edition the site serves (L06.04).

    python3 -m live.editions --editions-dir E --sources gepnic bihar [--now ISO]

Each source writes its own edition and manifest to E/<source>/ (live.gepnic_export with
--editions-dir E/gepnic, live.eproc2_export with --editions-dir E, which writes E/bihar/). This
module reads E/<source>/current.json for each named source and writes the merged edition to E
itself: edition-<first 16 hex digits of its sha256>.json plus E/current.json, the manifest the site
reads (data/README.md, "Live editions"). It never opens a socket and never changes a source.

Per source: the manifest must hold exactly count, edition, file, generated_at and stale_after; the
file must be a regular file named by the manifest, at most 64 MiB, with the manifest's sha256 and
count; every record must pass the same checks as gepnic_export.valid (the checks of validate() in
lib/search.ts); ids must be unique inside it. A source whose manifest is missing, whose edition
does not verify, or whose stale_after is not after `now` is dropped and counted under missing,
corrupt or stale, and the others are still served. With no source left nothing is written (the
last manifest then runs out by its own stale_after).
Merge: a tender id found in two sources refuses the whole merge. Records are sorted by (first lot
deadline, id), a record with no deadline last. stale_after of the merged manifest is the earliest
stale_after of the sources merged, so the merged edition is never served longer than its stalest
part; generated_at is `now`. The write is gepnic_export's: canonical bytes named by their sha256,
temp file, fsync, rename, then current.json; nothing is written when the same bytes and the same
stale_after are already in place; the 3 newest edition-*.json files are kept, the one current.json
names always. Run one merge at a time per directory.

Exit codes: 0 written or unchanged; 2 refused with nothing written (E missing, a bad source name,
no usable source, a duplicate id, a record the site would refuse); 3 I/O error. stdout is one JSON
line of counts: status, exported, sources (records taken from each), dropped (by reason), edition
(sha256 or null), changed, and the reasons of a refusal. It never holds tender text.
"""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import re
import stat
import sys

from live import edition_files as files
from live import gepnic_export as ex

PREFIX = "edition"
_SOURCE = re.compile(r"[a-z0-9][a-z0-9-]{0,31}")
_FILE = re.compile(r"[\w-][\w.-]{0,122}\.json", re.ASCII)  # manifest.file in lib/search.ts (\w is ASCII in JS)
_SHA = re.compile(r"[0-9a-f]{64}")
MANIFEST_LIMIT = 4096  # bytes


class Dropped(Exception):
    """A source that cannot be served now; args[0] is missing, corrupt or stale."""


def _manifest(folder, now):
    """(manifest, stale_after instant) of one source, or Dropped."""
    try:
        raw = (folder / "current.json").read_bytes()
    except FileNotFoundError:
        raise Dropped("missing") from None
    except OSError:
        raise Dropped("corrupt") from None
    try:
        m = json.loads(raw) if len(raw) <= MANIFEST_LIMIT else None
        if not (isinstance(m, dict) and set(m) == files.KEYS and isinstance(m["edition"], str) and _SHA.fullmatch(m["edition"])
                and isinstance(m["file"], str) and _FILE.fullmatch(m["file"]) and m["file"] != "current.json"
                and type(m["count"]) is int and m["count"] >= 0 and ex._instant(m["generated_at"]) and ex._instant(m["stale_after"])):
            raise ValueError("manifest")
    except (ValueError, TypeError, RecursionError):
        raise Dropped("corrupt") from None
    until = ex._instant(m["stale_after"])
    if now >= until:
        raise Dropped("stale")
    return m, until


def read_source(root, name, now):
    """(records, stale_after) of the source's current edition, or Dropped."""
    folder = root / name
    m, until = _manifest(folder, now)
    path = folder / m["file"]
    try:
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_size > ex.LIMIT:
            raise Dropped("corrupt")
        payload = path.read_bytes()
    except OSError:
        raise Dropped("corrupt") from None
    try:
        records = json.loads(payload)
        ids = [r["id"] for r in records]
        if (sha256(payload).hexdigest() != m["edition"] or len(records) != m["count"] or len(set(ids)) != len(ids)
                or not all(map(ex.valid, records))):
            raise ValueError("edition")
    except (ValueError, TypeError, KeyError, RecursionError, UnicodeDecodeError):
        raise Dropped("corrupt") from None
    return records, until


def _order(record):
    deadline = record["lots"][0].get("deadline")
    return deadline is None, deadline or "", record["id"]


def merge(root, names, now):
    """(records sorted, stale_after, {source: count}, {reason: dropped count}); ex.Refused when
    nothing can be served or an id is in two sources."""
    taken, dropped, by_source, untils = [], {}, {}, []
    for name in names:
        try:
            records, until = read_source(root, name, now)
        except Dropped as drop:
            dropped[drop.args[0]] = dropped.get(drop.args[0], 0) + 1
            continue
        taken += records
        by_source[name] = len(records)
        untils.append(until)
    info = dict(sources=by_source, dropped=dict(sorted(dropped.items())))
    if not untils:
        raise ex.Refused("no-sources", info)
    if len({r["id"] for r in taken}) != len(taken):
        raise ex.Refused("duplicate-id", info)
    return sorted(taken, key=_order), min(untils), info


def run(editions_dir, names, now):
    """Merge once. Returns (exit code, summary of counts)."""
    summary = dict(status="refused", exported=0, sources={}, dropped={}, edition=None, changed=False)
    try:
        root = Path(editions_dir)
        if not root.is_dir():
            raise ex.Refused("editions-dir-missing")
        if not names or len(set(names)) != len(names) or not all(_SOURCE.fullmatch(n) for n in names):
            raise ex.Refused("bad-source-name")
        records, until, info = merge(root, names, now)
        summary |= info
        summary["edition"], summary["changed"] = files.publish(root, PREFIX, ex.render(records), len(records), now, until)
    except ex.Refused as refused:
        extra = refused.args[1] if len(refused.args) > 1 else {}
        return 2, summary | extra | {"reasons": [refused.args[0]]}
    except OSError:
        return 3, summary | {"status": "io-error"}
    return 0, summary | {"status": "written" if summary["changed"] else "unchanged", "exported": len(records)}


def main(argv=None):
    ap = argparse.ArgumentParser(prog="editions", description="Merge source editions into the served edition.")
    ap.add_argument("--editions-dir", required=True, help="CONTRACT_EDITIONS_DIR of the site; each source is a folder in it")
    ap.add_argument("--sources", required=True, nargs="+", help="source folder names, such as gepnic bihar")
    ap.add_argument("--now", type=ex._now, help="the merge instant, ISO with an offset (default: now)")
    args = ap.parse_args(argv)
    now = args.now or datetime.now(timezone.utc).replace(microsecond=0)
    code, summary = run(args.editions_dir, args.sources, now)
    print(json.dumps(summary, sort_keys=True, separators=(",", ":")))
    return code


if __name__ == "__main__":
    sys.exit(main())
