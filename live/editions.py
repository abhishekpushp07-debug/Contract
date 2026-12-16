"""Merge source editions into the one edition the site serves (L06.04).

    python3 -m live.editions --editions-dir E --sources gepnic bihar [--now ISO]

Each source writes its own edition and manifest to E/<source>/ (live.gepnic_export with
--editions-dir E/gepnic, live.eproc2_export with --editions-dir E, which writes E/bihar/). This
module reads E/<source>/current.json for each named source and writes the merged edition to E
itself: edition-<first 16 hex digits of its sha256>.json plus E/current.json, the manifest the site
reads (data/README.md, "Live editions"). It never opens a socket and never changes a source.

Per source: the manifest must hold exactly count, edition, file, generated_at and stale_after,
with generated_at not after `now` and stale_after at most 6 h after generated_at; the file must
be a regular file named by the manifest, at most 128 MiB, with the manifest's sha256 and count;
every record must pass gepnic_export.valid (the checks of validate() in
lib/search.ts; L10.13: it accepts a district with a state of the 36, so Bihar and GePNIC districts both pass); ids must be unique inside it. A source whose manifest is missing, whose edition
does not verify (or whose manifest is dated after `now` or claims over 6 h), or that has less than
45 minutes left before its stale_after, is dropped and counted under missing, corrupt or stale,
and the others are still served. Run this merge at least every 30 minutes: the 15 minutes of
margin left over cover a late run and the 30 s in which the site re-reads the manifest, so a
source leaves the merged edition before it expires. A merge that runs less often can still let
the site go blank. With no source left nothing is
written (the last manifest then runs out by its own stale_after).
Merge: a tender id found in two sources refuses the whole merge (L10.34: except that a record of the national
PMGSY portal, source gepnic-pmg, is left out when a state PMGSY source merged with it, gepnic-pmg<state>, has the
same portal tender id: the portals share one back end; dropped then counts these records under "shadowed", where
its other reasons count sources). Records are sorted by (first lot
deadline, id), a record with no deadline last. The merged stale_after is the earliest stale_after
of the sources merged (and never more than 6 h after `now`), and the merged generated_at is the
EARLIEST generated_at of the sources merged, so it never overstates how fresh the data is. The write
is gepnic_export's: canonical bytes named by their sha256, temp file, fsync, rename, then
current.json; nothing is written when the same bytes and the same manifest are already in place;
the 3 newest edition-*.json files are kept, the one current.json names always. This module is the
only writer of E/current.json. Run one merge at a time per directory.

Exit codes: 0 written or unchanged; 2 refused with nothing written (E missing, a bad source name,
no usable source, a duplicate id, a record the site would refuse); 3 I/O error. stdout is one JSON
line of counts: status, exported, sources (records taken from each), dropped (by reason), edition
(sha256 or null), changed, and the reasons of a refusal. It never holds tender text.
"""
import argparse
from datetime import datetime, timedelta, timezone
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
MIN_LEFT = timedelta(minutes=45)  # a source with less time left than this is dropped as stale


# L10.34 The national PMGSY portal and the state PMGSY portals show one back end (probe 20261216-l11-pmgdup: all 10 rows
# of the national feed were on four state portals, with the same work item ids), so one tender can come from both.
SHADOWS = {"gepnic-pmg": re.compile(r"gepnic-pmg[a-z]+")}  # source -> the sources whose copy of a tender wins


def _portal_ids(name, records):
    """The portal tender ids of a GePNIC source's records: each record id after "<source>-"."""
    return {r["id"][len(name) + 1:] for r in records if r["id"].startswith(name + "-")}


def _shadow(kept, dropped):
    """L10.34 Leave out each SHADOWS source's records whose portal tender id one of its winning sources also has."""
    for name, winners in SHADOWS.items():
        if name not in kept:
            continue
        seen = set().union(*(_portal_ids(n, kept[n]) for n in kept if winners.fullmatch(n)))
        left = [r for r in kept[name] if not (r["id"].startswith(name + "-") and r["id"][len(name) + 1:] in seen)]
        if len(left) < len(kept[name]):
            dropped["shadowed"] = dropped.get("shadowed", 0) + len(kept[name]) - len(left)
            kept[name] = left


class Dropped(Exception):
    """A source that cannot be served now; args[0] is missing, corrupt or stale."""


def _manifest(folder, now):
    """(generated_at, stale_after) instants of one source's manifest, or Dropped."""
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
    generated, until = ex._instant(m["generated_at"]), ex._instant(m["stale_after"])
    if generated > now or until - generated > ex.CAP:
        raise Dropped("corrupt")  # dated after the merge, or claiming more than the 6 h an export may claim
    if until - now < MIN_LEFT:
        raise Dropped("stale")
    return m, generated, until


def read_source(root, name, now):
    """(records, generated_at, stale_after) of the source's current edition, or Dropped."""
    folder = root / name
    m, generated, until = _manifest(folder, now)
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
    return records, generated, until


def _order(record):
    deadline = record["lots"][0].get("deadline")
    return deadline is None, deadline or "", record["id"]


def merge(root, names, now):
    """(records sorted, generated_at, stale_after, info); ex.Refused when nothing can be served or
    an id is in two sources. generated_at is the earliest of the sources, stale_after the earliest
    of theirs, at most CAP after `now`."""
    kept, dropped, untils, gens = {}, {}, [], []
    for name in names:
        try:
            records, generated, until = read_source(root, name, now)
        except Dropped as drop:
            dropped[drop.args[0]] = dropped.get(drop.args[0], 0) + 1
            continue
        kept[name] = records
        untils.append(until)
        gens.append(generated)
    _shadow(kept, dropped)
    taken = [r for records in kept.values() for r in records]
    by_source = {name: len(records) for name, records in kept.items()}
    info = dict(sources=by_source, dropped=dict(sorted(dropped.items())))
    if not untils:
        raise ex.Refused("no-sources", info)
    if len({r["id"] for r in taken}) != len(taken):
        raise ex.Refused("duplicate-id", info)
    return sorted(taken, key=_order), min(gens), min(min(untils), now + ex.CAP), info


def run(editions_dir, names, now):
    """Merge once. Returns (exit code, summary of counts)."""
    summary = dict(status="refused", exported=0, sources={}, dropped={}, edition=None, changed=False)
    try:
        root = Path(editions_dir)
        if not root.is_dir():
            raise ex.Refused("editions-dir-missing")
        if not names or len(set(names)) != len(names) or not all(_SOURCE.fullmatch(n) for n in names):
            raise ex.Refused("bad-source-name")
        records, generated, until, info = merge(root, names, now)
        summary |= info
        summary["edition"], summary["changed"] = files.publish(root, PREFIX, ex.render(records), len(records), generated, until)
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
