"""Write a private, offline queue for lots missing a state. Never assign a worksite."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
from tempfile import NamedTemporaryFile

if __package__:
    from .district_phrases import candidates
    from .worksites import DIRECTORY, ROOT
else:
    from district_phrases import candidates
    from worksites import DIRECTORY, ROOT


def review(archive, directory=DIRECTORY):
    records = json.loads(archive)
    queue = []
    for tender in records:
        for lot in tender["lots"]:
            if (lot.get("state") or "").strip():
                continue
            title = lot["title"]
            queue.append({
                "id": tender["id"], "lotId": lot["id"], "reference": tender["reference"],
                "source": tender["source"], "title": title, "notes": lot.get("notes", []),
                "status": "unconfirmed", "candidates": list(candidates(title, directory)),
            })
    matches = sum(bool(item["candidates"]) for item in queue)
    collisions = sum(any(c["nameCollision"] for c in item["candidates"]) for item in queue)
    return {
        "scope": "Private review only. Check each lot against issuer evidence. "
                 "The partial directory cannot establish historical boundaries or rule out namesakes.",
        "archiveSha256": sha256(archive).hexdigest(),
        "directory": {"snapshot": directory.snapshot, "revision": directory.revision},
        "counts": {"lotsWithoutState": len(queue), "withCandidates": matches,
                   "withoutCandidates": len(queue) - matches, "withNameCollisions": collisions},
        "queue": queue,
    }


def write_review(archive, out):
    destination = out / "review.json"
    if destination.exists() and destination.samefile(archive):
        raise ValueError("Refusing to overwrite the input archive")
    result = review(archive.read_bytes())
    out.mkdir(mode=0o700, parents=True, exist_ok=True)
    with NamedTemporaryFile("w", encoding="utf-8", dir=out, delete=False) as file:
        json.dump(result, file, ensure_ascii=False, indent=2, allow_nan=False)
        file.write("\n")
    Path(file.name).replace(destination)
    return result["counts"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, default=ROOT / "data/archive.local.json")
    parser.add_argument("--out", type=Path, default=ROOT / "evidence/geography-review",
                        help="Private directory for review.json")
    args = parser.parse_args()
    try:
        counts = write_review(args.archive, args.out)
    except (ValueError, OSError, KeyError, TypeError, AttributeError) as error:
        parser.error(str(error))
    print(json.dumps(counts, sort_keys=True))


if __name__ == "__main__":
    main()
