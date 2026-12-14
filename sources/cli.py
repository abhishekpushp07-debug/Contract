"""Review cited procurement channels and trace archived instructions offline."""

import argparse
import json
from pathlib import Path
import re
import sys

import safeio
from policy.cli import write_report
from .graph import evaluate


REPORT = "channel-graph.json"


def case_numbers(case):
    if case == "all":
        return tuple(range(1, 27))
    if not re.fullmatch(r"[PC]004\.[0-9]{2}", case):
        raise ValueError("Use P004.01 to P004.26, C004.01 to C004.25 or all")
    n = int(case[-2:])
    canonical = case.startswith("C")
    if not 1 <= n <= (25 if canonical else 26):
        raise ValueError("Case number outside Phase 4")
    if canonical and n == 17:
        return (17, 18)
    return (n + int(canonical and n > 17),)


def _unique(pairs):
    row = dict(pairs)
    if len(row) != len(pairs):
        raise ValueError("Duplicate property in JSON input")
    return row


def _trace():
    from .trace import run
    report = run()
    if report.get("result") != "pass" or not report.get("mutation_detected"):
        raise ValueError("Trace did not verify the archived routes")
    return report


def _case(number):
    from .proofs import prove
    report = prove(number)
    if number == 26:
        report["phase_check"] = _trace()
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tenderctl", description=__doc__)
    parser.add_argument("domain", choices=["sources"])
    parser.add_argument("operation", choices=["discover"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--case", metavar="ID", help="P004.nn, C004.nn or all")
    mode.add_argument("--input", metavar="FILE", type=Path, help="Local registry of channel editions")
    mode.add_argument("--trace", action="store_true", help="Check the three archived routes")
    parser.add_argument("--revision", metavar="ID", help="Select an edition in the input registry")
    parser.add_argument("--out", type=Path, default=Path("evidence/sources-discover"))
    args = parser.parse_args(argv)
    if args.revision is not None and not args.input:
        parser.error("--revision needs --input")
    try:
        if args.case:
            reports = [_case(n) for n in case_numbers(args.case)]
            safeio.publish_reports(args.out, REPORT, reports, identical="accept")
            for report in reports:
                path = args.out / report["case"] / REPORT
                print(report["pocket"], report["case"], report["result"], path)
        else:
            path = args.out / ("trace.json" if args.trace else REPORT)
            if args.trace:
                result = _trace()
            else:
                if path.resolve() == args.input.resolve():
                    raise ValueError("Use separate input and output paths")
                panel = json.loads(safeio.read_input(args.input).decode("utf-8"), object_pairs_hook=_unique)
                result = evaluate(panel, revision=args.revision)
            write_report(path, result)
            print(path)
    except (ValueError, OSError, AssertionError) as exc:
        print(f"Channel discovery failed · {safeio.describe(exc)}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
