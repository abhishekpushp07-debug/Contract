"""Command-line entry point for offline evaluation and replay."""

import argparse
import json
import os
from pathlib import Path
import re
import sys
from tempfile import NamedTemporaryFile

from .checks import prove
from .coverage import evaluate


def case_numbers(case):
    if case == "all":
        return range(1, 27)
    if not re.fullmatch(r"[PC]001\.[0-9]{2}", case):
        raise ValueError("Use P001.01 to P001.26, C001.01 to C001.25 or all")
    n = int(case[-2:])
    canonical = case.startswith("C")
    if not 1 <= n <= (25 if canonical else 26):
        raise ValueError("Case number outside Phase 1")
    if canonical and n == 10:
        return (10, 11)
    return (n + 1 if canonical and n > 10 else n,)


def write_report(path, report):
    content = json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", encoding="utf-8", delete=False, dir=path.parent) as handle:
        temp = Path(handle.name)
        try:
            handle.write(content + "\n")
            handle.flush()
            os.fsync(handle.fileno())
            handle.close()
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tenderctl")
    parser.add_argument("domain", choices=["coverage"])
    parser.add_argument("operation", choices=["evaluate"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--case", metavar="ID", help="P001.nn, C001.nn or all")
    mode.add_argument("--input", type=Path, metavar="FILE", help="Declared JSON panel")
    parser.add_argument("--out", type=Path, default=Path("evidence/coverage-evaluate"),
                        help="Root directory for local evidence")
    args = parser.parse_args(argv)
    try:
        if args.input:
            path = args.out / "coverage-decision.json"
            if path.resolve() == args.input.resolve():
                raise ValueError("Use separate input and output paths")
            decision = evaluate(json.loads(args.input.read_text(encoding="utf-8")))
            write_report(path, decision)
            print(path)
        else:
            for number in case_numbers(args.case):
                report = prove(number)
                path = args.out / report["case"] / "coverage-decision.json"
                write_report(path, report)
                print(report["pocket"], report["case"], report["result"], path)
    except (ValueError, OSError, AssertionError) as exc:
        print(f"Coverage evaluation failed · {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
