"""Replay local pages. Only the resulting JSON is written to stdout."""

import argparse
import gzip
import json
from pathlib import Path
import re
import sys
import zlib

from .district import parse_page, register, timestamp

MAX_BYTES = 4 * 1024 * 1024


def read_local(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"Expected a regular file: {path.name}")
    opener = gzip.open if path.name.endswith(".gz") else open
    with opener(path, "rb") as handle:
        data = handle.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("Input exceeds 4 MiB uncompressed")
    return data


def digest(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-f0-9]{64}", value):
        raise ValueError("Expected lowercase SHA-256")
    return value


def replay_manifest(path):
    """Verify retained bytes separately from any upstream response digest."""
    records = json.loads(read_local(path))
    if not isinstance(records, list) or not records:
        raise ValueError("Expected a non-empty array of capture records")
    pages = []
    skipped = 0
    for item in records:
        if not isinstance(item, dict):
            raise ValueError("Expected a capture object")
        if "view" in item:
            expected = digest(item["projected_sha256"])
            if item["view"] != expected + ".html":
                raise ValueError("Projection filename must match its digest")
            data = read_local(path.parent / item["view"])
            page = parse_page(data, item["url"], item["observed_at"])
            page.update(input_kind="projection", reported_raw_sha256=digest(item["raw_sha256"]))
        else:
            listing = item["listing"]
            url = listing["url"]
            if not register(url):
                skipped += 1
                continue
            if listing["status"] != 200:
                raise ValueError("Only HTTP 200 listing captures can be parsed")
            expected = digest(listing["sha256"])
            data = read_local(path.parent / (expected + ".html.gz"))
            if listing["bytes"] != len(data):
                raise ValueError("Listing length mismatch")
            page = parse_page(data, url, listing["at"])
            page["input_kind"] = "raw"
            later = item.get("later_attempt")
            if later is not None:
                if later["url"] != url:
                    raise ValueError("Later attempt concerns a different URL")
                if timestamp(later["at"]) < timestamp(listing["at"]):
                    raise ValueError("Later attempt predates the retained capture")
                if later["status"] is not None and not (
                    type(later["status"]) is int and 100 <= later["status"] <= 599
                ):
                    raise ValueError("Expected an HTTP status or null")
                page["later_attempt"] = dict(at=later["at"], status=later["status"])
        if page["sha256"] != expected:
            raise ValueError("Capture digest mismatch")
        pages.append(page)
    return pages, skipped


def summarize(pages, skipped):
    rows = [row for page in pages for row in page["rows"]]
    files = [f for row in rows for f in row["files"]]
    return dict(
        mode="offline_private_preview",
        pages=len(pages),
        unsupported_routes=skipped,
        navigation_only_pages=sum(p["status"] == "navigation_only" for p in pages),
        explicit_empty_pages=sum(p["status"] == "explicit_empty" for p in pages),
        unrecognized_layouts=sum(p["status"] == "unrecognized_layout" for p in pages),
        pages_with_warnings=sum(bool(p["warnings"]) for p in pages),
        later_failed_attempts=sum(p["later_attempt"]["status"] is None or p["later_attempt"]["status"] >= 400
                                  for p in pages if "later_attempt" in p),
        appearances=len(rows),
        excluded_mixed_rows=sum(p["excluded_mixed_rows"] for p in pages),
        file_declarations=len(files),
        unresolved_declarations=sum(f["url"] is None for f in files),
        distinct_pointers=len({f["url"] for f in files if f["url"]}),
        multiple_file_rows=sum(len(r["files"]) > 1 for r in rows),
        rows_with_flags=sum(bool(r["flags"]) for r in rows),
    )


def main(argv=None):
    cli = argparse.ArgumentParser(prog="python3 -m collector", description=__doc__)
    inputs = cli.add_mutually_exclusive_group(required=True)
    inputs.add_argument("--manifest", type=Path, help="JSON capture or projection array")
    inputs.add_argument("--capture", type=Path, help="single local .html or .html.gz file")
    cli.add_argument("--url", help="publisher URL of a single capture")
    cli.add_argument("--observed-at", help="capture time with UTC offset, if known")
    cli.add_argument("--sha256", help="expected digest of uncompressed single capture")
    cli.add_argument("--summary", action="store_true", help="omit private row and URL details")
    args = cli.parse_args(argv)
    try:
        if args.capture:
            if not args.url:
                cli.error("--capture requires --url")
            page = parse_page(read_local(args.capture), args.url, args.observed_at)
            if args.sha256 is not None and digest(args.sha256) != page["sha256"]:
                raise ValueError("Capture digest mismatch")
            page["input_kind"] = "single_file"
            pages, skipped = [page], 0
        else:
            if any(v is not None for v in (args.url, args.sha256, args.observed_at)):
                cli.error("--url, --sha256 and --observed-at require --capture")
            pages, skipped = replay_manifest(args.manifest)
    except (ValueError, OSError, KeyError, TypeError, EOFError, zlib.error) as error:
        cli.error(str(error))
    summary = summarize(pages, skipped)
    report = summary if args.summary else dict(summary=summary, pages=pages)
    json.dump(report, sys.stdout, indent=2, ensure_ascii=False)
    print()
    return int(not pages or summary["unrecognized_layouts"] or summary["pages_with_warnings"])


if __name__ == "__main__":
    raise SystemExit(main())
