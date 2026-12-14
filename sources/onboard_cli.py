"""Check offline source identities, evidence and import samples. No source is activated."""

import argparse
import json
from pathlib import Path
import re
import sys

import safeio
from policy.cli import write_report
from .cli import _unique

REPORT = "onboarding-dossier.json"


def case_numbers(case):
    if case == "all":
        return tuple(range(1, 27))
    if not re.fullmatch(r"[PC]006\.[0-9]{2}", case):
        raise ValueError("Use P006.01 to P006.26, C006.01 to C006.25 or all")
    n = int(case[-2:])
    canonical = case.startswith("C")
    if not 1 <= n <= (25 if canonical else 26):
        raise ValueError("Case number outside Phase 6")
    if canonical and n == 12:
        return (12, 13)
    return (n + int(canonical and n > 12),)


def _prove(number):
    if number <= 3:
        from .onboard_proofs import prove
    elif number <= 10:
        from .navigation_proofs import prove
    elif number <= 23:
        from .sample_proofs import prove
    else:
        from .rehearsal_proofs import prove
    report = prove(number)
    if number == 26:
        check = report.get("phase_check", {})
        if check.get("result") != "pass" or not check.get("mutation_detected"):
            raise ValueError("The source onboarding exit check failed")
    return report


def _evaluate(panel):
    if not isinstance(panel, dict):
        raise ValueError("Expected an onboarding panel")
    if "rehearsals" in panel:
        from .rehearsal import evaluate
    elif "samples" in panel:
        from .samples import evaluate
    elif "navigation" in panel:
        from .navigation import evaluate
    else:
        from .onboarding import evaluate
    return evaluate(panel)


def _nonfinite(_):
    raise ValueError("Expected a finite number")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tenderctl", description=__doc__)
    parser.add_argument("domain", choices=["sources"])
    parser.add_argument("operation", choices=["onboard"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--case", metavar="ID", help="One P006 or C006 check, or all")
    mode.add_argument("--input", type=Path, help="Local identity, navigation, sample or rehearsal panel")
    parser.add_argument("--out", type=Path, default=Path("evidence/sources-onboard"))
    args = parser.parse_args(argv)
    try:
        if args.case is not None:
            reports = [_prove(number) for number in case_numbers(args.case)]
            safeio.publish_reports(args.out, REPORT, reports, identical="accept")
            for report in reports:
                path = args.out / report["case"] / REPORT
                print(path)
        else:
            path = args.out / REPORT
            if path.resolve() == args.input.resolve() or (path.exists() and path.samefile(args.input)):
                raise ValueError("Use separate input and output paths")
            panel = json.loads(safeio.read_input(args.input).decode("utf-8"), object_pairs_hook=_unique,
                               parse_constant=_nonfinite)
            write_report(path, _evaluate(panel))
            print(path)
    except (ValueError, OSError, AssertionError, OverflowError) as exc:
        # Validation messages can include untrusted input such as a pasted session URL.
        why = safeio.describe(exc) if args.case is not None else "Check the supplied panel and paths."
        print(f"Source onboarding check failed. {why}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
