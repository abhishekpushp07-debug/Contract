"""Reconcile separate builder and reviewer outputs. This cannot grant sign-off."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
import json
import re


def check(condition, message):
    if not condition:
        raise ValueError(message)


def compare(builder, reviewer, phase, paired):
    """Return a reproducible manifest for one phase. The C/P mapping comes from the tracker."""
    check(re.fullmatch(r"C\d{3}", phase) and 1 <= int(phase[1:]) <= 100, "Expected C001 to C100")
    check(type(paired) is int and 1 <= paired <= 25, "Expected the number of the paired pocket")
    builder, reviewer = Path(builder).resolve(), Path(reviewer).resolve()
    check(builder != reviewer, "Use separate run directories")
    output = {}
    digest = sha256()
    for n in range(1, 27):
        case = f"P{phase[1:]}.{n:02}"
        pocket = f"{phase}.{n - int(n > paired):02}"
        paths = []
        for root in (builder, reviewer):
            folder = root / case
            matches = list(folder.glob("*.json"))
            check(len(matches) == 1, f"{case} requires one JSON decision in each output")
            path = matches[0]
            check(not folder.is_symlink() and not path.is_symlink() and path.is_file(),
                  f"{case} requires a regular output file")
            paths.append(path)
        left, right = paths
        check(not left.samefile(right), f"{case} points to the same file in both runs")
        payload = left.read_bytes()
        check(left.name == right.name and payload == right.read_bytes(), f"{case} outputs differ")
        record = json.loads(payload)
        check(isinstance(record, dict) and record.get("case") == case and record.get("pocket") == pocket,
              f"{case} mapping mismatch")
        check(record.get("result") == record.get("replay") == "pass", f"{case} missing passing replay")
        check(isinstance(record.get("mutation_detected"), str) and record["mutation_detected"].strip(),
              f"{case} missing negative control")
        check(record.get("fixture") and record.get("expected") and record.get("decision"),
              f"{case} incomplete decision")
        fixture = json.dumps(record["fixture"], ensure_ascii=False, sort_keys=True, allow_nan=False).encode()
        check(sha256(fixture).hexdigest() == record.get("input_sha256"), f"{case} input digest mismatch")
        hashed = sha256(payload)
        digest.update(case.encode())
        digest.update(hashed.digest())
        output[case] = {"pocket": pocket, "sha256": hashed.hexdigest()}
    return {"phase": phase, "matched_cases": len(output), "paired_pocket": paired,
            "decisions_sha256": digest.hexdigest(), "files": output}


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("phase", help="Work phase, such as C002")
    parser.add_argument("--paired", type=int, required=True, help="Pocket with two original cases")
    parser.add_argument("--builder", type=Path, required=True)
    parser.add_argument("--reviewer", type=Path, required=True)
    args = parser.parse_args()
    try:
        summary = compare(args.builder, args.reviewer, args.phase, args.paired)
    except (ValueError, OSError, TypeError) as error:
        parser.error(str(error))
    print(json.dumps(summary, indent=2))
