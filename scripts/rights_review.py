"""Inventory portal endpoints for private, offline permission review."""

import argparse
from collections import Counter
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
if not __package__:
    sys.path.insert(0, str(ROOT))

from policy.model import fields, require, rows, text
from rights.schema import canonical_origin


MISSING = {
    "terms": "Cite the terms for this origin, version, observation time and prior version if any.",
    "owner": "Verify who controls each resource and who can license it.",
    "content_classes": "Distinguish notices, bidder documents and third-party attachments.",
    "robots": "Check dated robots exclusions for this origin before any automated access.",
    "grants": "Verify each action, path, effective dates, limits, restrictions and withdrawals.",
}


def _unique(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "Duplicate directory property")
    return obj


def _origin(url):
    # References and query URLs can be outside the engine's static path grammar.
    require(text(url, "URL").startswith("https://") and url.isprintable()
            and not any(c.isspace() or c in "#\\" for c in url), "Invalid directory URL")
    return canonical_origin("https://" + urlsplit(url).netloc)


def _scope(url):
    # Even an empty query marker must not yield a candidate path.
    if "?" in url:
        return "unsupported_query", None
    try:
        canonical_origin(url)
    except ValueError:
        return "unsupported_path", None
    return "path", urlsplit(url).path


def review(data):
    directory = json.loads(data.decode("utf-8"), object_pairs_hook=_unique)
    fields(directory, "asOf entries")
    day = text(directory["asOf"], "asOf")
    require(date.fromisoformat(day).isoformat() == day, "Expected YYYY-MM-DD")
    entries = rows(directory["entries"], "entries")
    require(entries, "Empty directory")
    ids, urls, hosts, scopes = set(), set(), {}, Counter()
    for row in entries:
        fields(row, "id name area kind url evidence tags")
        key = text(row["id"], "portal ID")
        require(re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", key), "Invalid portal ID")
        require(key not in ids, f"Duplicate portal ID {key}")
        ids.add(key)
        for field in ("name", "area", "kind"):
            text(row[field], field)
        tags = [text(t, "tag") for t in rows(row["tags"], "tags")]
        require(tags and len(tags) == len(set(tags)), "Expected distinct tags")
        url = row["url"]
        origin = _origin(url)
        _origin(row["evidence"])
        # A bare origin and the same origin with '/' identify one endpoint.
        endpoint = url + "/" if url == origin else url
        require(endpoint not in urls, f"Duplicate endpoint for {key}")
        urls.add(endpoint)
        scope, path = _scope(url)
        scopes[scope] += 1
        host = urlsplit(url).hostname
        hosts.setdefault(host, []).append(dict(
            id=key, url=url, origin=origin, path=path, reference=row["evidence"],
            scope=scope, status="pending", schedule=False, mirror=False,
        ))

    counts = dict(portals=len(entries), hosts=len(hosts),
                  shared_hosts=sum(len(group) > 1 for group in hosts.values()),
                  unsupported_query=scopes["unsupported_query"], unsupported_path=scopes["unsupported_path"],
                  pending=len(entries), grants=0, scheduled=0, mirrored=0)
    return dict(as_of=day, directory_sha256=sha256(data).hexdigest(), counts=counts,
                missing_evidence=MISSING.copy(),
                groups=[dict(host=host, entries=group) for host, group in hosts.items()])


def write_review(directory, out):
    destination = out.resolve()
    if destination.is_relative_to(ROOT):
        require(any(destination.is_relative_to(ROOT / name) for name in ("private", "evidence")),
                "Use an ignored private/ or evidence/ directory inside the project")
    queue = review(directory.read_bytes())
    payload = json.dumps(queue, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    out.mkdir(mode=0o700, parents=True)
    with (out / "queue.json").open("xb") as file:
        file.write(payload.encode("utf-8"))
    return queue["counts"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=ROOT / "public/portals.json")
    parser.add_argument("--out", type=Path, required=True, help="New private directory for queue.json")
    args = parser.parse_args()
    try:
        print(json.dumps(write_review(args.directory, args.out), sort_keys=True))
    except (OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
