"""Prepare a private, offline buyer review queue and a replayable lookup panel."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
if not __package__:
    sys.path.insert(0, str(ROOT))

from buyers import evaluate
from policy.model import fields, instant, link, require, rows, text


def _unique(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "Duplicate property in JSON input")
    return obj


def _observation(row, links):
    require(isinstance(row, dict), "Expected a notice object")
    source = link(row["source"])
    obs = dict(id=text(row["id"], "notice ID"), printed_name=row["buyer"], source=source)
    if "issued" in row:
        obs["notice_date"] = row["issued"]
    if obs["id"] in links:
        claim = links[obs["id"]]
        fields(claim, "source printed_name reference office_id evidence", "issued buyer_id")
        require(claim["source"] == source and claim["printed_name"] == row["buyer"]
                and claim["reference"] == row["reference"] and claim.get("issued") == row.get("issued"),
                f"Link does not match archived notice {obs['id']}")
        text(claim["evidence"], "link evidence")
        obs["office_id"] = text(claim["office_id"], "office_id")
        if "buyer_id" in claim:
            obs["buyer_id"] = text(claim["buyer_id"], "buyer_id")
    return obs


def review(archive, edition=None):
    """Read input bytes once. Match only by explicit ID and exact notice assertions."""
    records = rows(json.loads(archive, object_pairs_hook=_unique), "archive")
    panel = (json.loads(edition, object_pairs_hook=_unique) if edition is not None
             else dict(legal_buyers=[], offices=[], links={}))
    fields(panel, "legal_buyers offices links", "official_names successors")
    links = panel.pop("links")
    require(isinstance(links, dict), "Expected links keyed by notice ID")
    observations = [_observation(row, links) for row in records]
    require(links.keys() <= {obs["id"] for obs in observations},
            "Edition links refer to notices outside this archive")
    panel.update(observations=observations, reports=["coverage", "reconciliation"])
    decision = evaluate(panel)

    groups = {}
    for row, result in zip(records, decision["results"], strict=True):
        host = urlsplit(row["source"]).hostname
        group = groups.setdefault((row["buyer"], host),
                                  dict(printed_name=row["buyer"], source_host=host, notices=[]))
        item = dict(id=row["id"], source=row["source"], reference=text(row["reference"], "reference"),
                    issued=row.get("issued"), checked=row.get("checked"), status=result["status"],
                    office_id=result["office_id"], buyer_id=result["buyer_id"])
        if "checked" in row:
            instant(row["checked"])
        if "reason" in result:
            item["reason"] = result["reason"]
        if row["id"] in links:
            item["link"] = links[row["id"]]
        item["lots"] = [dict(id=lot["id"], evidence=rows(lot["evidence"], "evidence"))
                        for lot in rows(row.get("lots", []), "lots")]
        group["notices"].append(item)

    resolved = sum(row["status"] == "resolved" for row in decision["results"])
    counts = dict(notices=len(records), groups=len(groups), resolved=resolved,
                  unresolved=len(records) - resolved, dated=sum("issued" in row for row in records))
    queue = dict(archive_sha256=sha256(archive).hexdigest(), counts=counts, groups=list(groups.values()))
    if edition is not None:
        queue["edition_sha256"] = sha256(edition).hexdigest()
    return queue, panel


def write_review(archive, out, edition=None):
    destination = out.resolve()
    if destination.is_relative_to(ROOT):
        require(any(destination.is_relative_to(ROOT / path) for path in ("evidence", "private")),
                "Use an ignored evidence/ or private/ directory inside the project")
    queue, panel = review(archive.read_bytes(), edition.read_bytes() if edition else None)
    outputs = {"queue.json": queue, "panel.json": panel}
    # Validate JSON and encoding before claiming a fresh directory.
    payloads = {name: (json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode()
                for name, data in outputs.items()}
    out.mkdir(mode=0o700, parents=True)
    for name, payload in payloads.items():
        with (out / name).open("xb") as file:
            file.write(payload)
    return queue["counts"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, default=ROOT / "data/sample.json")
    parser.add_argument("--edition", type=Path, help="Trusted local registry and per-notice links")
    parser.add_argument("--out", type=Path, default=ROOT / "evidence/buyer-review",
                        help="New private directory for queue.json and panel.json")
    args = parser.parse_args()
    try:
        counts = write_review(args.archive, args.out, args.edition)
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error(str(error))
    print(json.dumps(counts, sort_keys=True))


if __name__ == "__main__":
    main()
