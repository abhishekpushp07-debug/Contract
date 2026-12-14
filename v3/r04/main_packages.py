"""R04 group 2: offline package controls for checks, rehearsal, comparison, promotion and missed notices."""
import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

from v3.r04.main_common import (append_jsonl, canonical, digest, read_jsonl, sha256, tree_digest,
                                tree_listing, write_exclusive)

SYNTHETIC = True
ROOT = Path(__file__).resolve().parents[2]
CHECKS = {"journey": "steps", "capacity": "slots"}


def _check(name, manifest_path):
    """R04.06 One recovered check: read only its own manifest and name any missing input by relative path."""
    manifest_path = Path(manifest_path)
    try:
        manifest = json.loads(manifest_path.read_text())
    except (OSError, ValueError):
        sys.stderr.write(f"{name}: unreadable fixture manifest {manifest_path.name}\n")
        return 2
    if manifest.get("check") != name:
        sys.stderr.write(f"{name}: fixture manifest belongs to another check\n")
        return 2
    total = 0
    for rel in manifest["inputs"]:
        path = manifest_path.parent / rel
        if not path.is_file():
            sys.stderr.write(f"{name}: missing test input {rel}\n")
            return 2
        total += sum(row[CHECKS[name]] for row in json.loads(path.read_text()))
    sys.stdout.write(canonical({"check": name, "total": total}) + "\n")
    return 0


def run_check(name, manifest_path):
    """R04.06 Invoke a check in its own process and capture what it reports on standard error."""
    result = subprocess.run([sys.executable, "-B", "-m", "v3.r04.main_packages", "check", name,
                             "--manifest", str(manifest_path)], cwd=ROOT, capture_output=True, text=True,
                            timeout=60)
    missing = re.findall(rf"^{name}: missing test input (\S+)$", result.stderr, re.M)
    return {"name": name, "exit": result.returncode, "stdout": result.stdout, "stderr": result.stderr,
            "missing": missing, "stdout_digest": sha256(result.stdout)}


def default_reader(package_dir, config_dir):
    package = json.loads((Path(package_dir) / "package.json").read_text())
    (Path(config_dir) / "schedule.json").write_text(canonical({"cron": package["schedule"]}) + "\n")
    return package


def rehearse_package(package_dir, active_dir, scratch, reader=default_reader):
    """R04.07 Read a sample package into a temporary copy of the configuration; active hashes must not move."""
    before = tree_listing(active_dir)
    copy = Path(scratch) / "config-copy"
    if copy.exists():
        shutil.rmtree(copy)
    shutil.copytree(active_dir, copy)
    package = reader(package_dir, copy)
    after = tree_listing(active_dir)
    if after != before:
        return {"accepted": False, "reason": "active-config-changed",
                "changed": sorted({p for p, _ in set(before) ^ set(after)})}
    active = json.loads((Path(active_dir) / "schedule.json").read_text())["cron"]
    sample = json.loads((copy / "schedule.json").read_text())["cron"]
    if len(sample.split()) != 5:
        return {"accepted": False, "reason": "invalid-schedule"}
    return {"accepted": True, "package": package["name"], "schedule": {"active": active, "sample": sample},
            "schedule_differs": active != sample, "active_digest": digest(after),
            "rehearsal_digest": tree_digest(copy)}


def compare_districts(left_path, right_path, report_path):
    """R04.08 Join two immutable snapshots by notice ID and write district mismatches to a separate report."""
    shas = [sha256(Path(p).read_bytes()) for p in (left_path, right_path)]
    left = {r["notice_id"]: r for r in json.loads(Path(left_path).read_text())}
    right = {r["notice_id"]: r for r in json.loads(Path(right_path).read_text())}
    rows = []
    for notice in sorted(set(left) & set(right)):
        if left[notice]["district_code"] != right[notice]["district_code"]:
            rows.append({"notice_id": notice, "left": left[notice]["district_code"],
                         "right": right[notice]["district_code"]})
    report = {"mismatches": rows, "joined": len(set(left) & set(right)),
              "only_left": sorted(set(left) - set(right)), "only_right": sorted(set(right) - set(left)),
              "sources": shas}
    if [sha256(Path(p).read_bytes()) for p in (left_path, right_path)] != shas:
        raise RuntimeError("a source snapshot changed during comparison")
    return {"write": write_exclusive(report_path, report), "report": report, "digest": digest(report)}


class CandidateStore:
    """R04.09 Content-addressed candidates with a current pointer and a rollback record."""

    def __init__(self, root):
        self.root = Path(root)
        (self.root / "candidates").mkdir(parents=True, exist_ok=True)

    def current(self):
        path = self.root / "current"
        return path.read_text().strip() if path.exists() else ""

    def keep(self, tree):
        ident = tree_digest(tree)
        dest = self.root / "candidates" / ident
        if not dest.exists():
            shutil.copytree(tree, dest)
        return ident

    def resolve(self, ident):
        dest = self.root / "candidates" / ident
        if not dest.is_dir() or tree_digest(dest) != ident:
            return None
        return dest


def promote(store, proposed, manifest):
    """R04.09 Save the current digest first, then promote only a proposal whose manifest checksum matches."""
    previous = store.current()
    if previous and manifest["checksum"] == previous and tree_digest(proposed) == previous:
        return {"decision": "already-current", "current": previous, "rollback": rollback_point(store)}
    point = {"previous": previous, "proposed": manifest["checksum"]}
    if read_jsonl(store.root / "rollback.jsonl")[-1:] != [point]:
        append_jsonl(store.root / "rollback.jsonl", point)
    actual = tree_digest(proposed)
    if actual != manifest["checksum"]:
        return {"decision": "rejected", "reason": "manifest-checksum-mismatch", "current": store.current(),
                "rollback": previous}
    ident = store.keep(proposed)
    (store.root / "current").write_text(ident + "\n")
    return {"decision": "promoted", "current": ident, "rollback": previous}


def rollback_point(store):
    rows = read_jsonl(store.root / "rollback.jsonl")
    return rows[-1]["previous"] if rows else ""


def rollback_target(store):
    """R04.09 Resolve the rollback candidate by the digest saved before the last promotion check."""
    point = rollback_point(store)
    return store.resolve(point) if point else None


def review_key(notice):
    """R04.10 Review key from issuer, notice reference with whitespace collapsed, and issue year."""
    from identity.model import comparison, key
    return key("missed", notice["issuer"], comparison(notice["reference"]), notice["issued"][:4])


def intake(queue_path, notice):
    """R04.10 Add a missed notice to the review queue once per key."""
    ident = review_key(notice)
    if any(r["review_id"] == ident for r in read_jsonl(queue_path)):
        return {"decision": "duplicate", "review_id": ident}
    append_jsonl(queue_path, {"review_id": ident, "issuer": notice["issuer"],
                              "reference": " ".join(notice["reference"].split()), "issued": notice["issued"]})
    return {"decision": "queued", "review_id": ident}


TOOLS = ("journey", "capacity", "rehearsal", "comparison", "district", "promotion", "rollback", "missed-notice")


def tool(name, input_path):
    """R04-exit One of eight synthetic isolated tools; each reads only its own input file."""
    path = Path(input_path)
    if not path.is_file():
        sys.stderr.write(f"{name}: missing input {path.name}\n")
        return 2
    data = json.loads(path.read_text())
    if data.get("tool") != name:
        sys.stderr.write(f"{name}: input belongs to another tool\n")
        return 2
    sys.stdout.write(canonical({"tool": name, "candidate": data.get("candidate"), "digest": digest(data)}) + "\n")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(prog="r04-packages")
    sub = parser.add_subparsers(dest="command", required=True)
    check = sub.add_parser("check")
    check.add_argument("name", choices=sorted(CHECKS))
    check.add_argument("--manifest", required=True)
    run = sub.add_parser("tool")
    run.add_argument("name", choices=TOOLS)
    run.add_argument("--input", required=True)
    args = parser.parse_args(argv)
    if args.command == "check":
        return _check(args.name, args.manifest)
    return tool(args.name, args.input)


if __name__ == "__main__":
    sys.exit(main())
