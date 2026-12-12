"""Check an offline source identity or navigation plan. No source is activated."""

import argparse
import json
from pathlib import Path
import re
import sys

from policy.cli import write_report
from .cli import _unique
from .onboarding import evaluate

REPORT = "onboarding-dossier.json"


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tenderctl", description=__doc__)
    parser.add_argument("domain", choices=["sources"])
    parser.add_argument("operation", choices=["onboard"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--case", metavar="ID", help="One offline check, P006.01 to P006.10 or its C alias")
    mode.add_argument("--input", type=Path, help="Candidate pages and agency citations, optionally with navigation evidence")
    parser.add_argument("--out", type=Path, default=Path("evidence/sources-onboard"))
    args = parser.parse_args(argv)
    try:
        if args.case is not None:
            if not re.fullmatch(r"[PC]006\.(?:0[1-9]|10)", args.case):
                raise ValueError("Select one available onboarding check (01 to 10)")
            number = int(args.case[-2:])
            if number <= 3:
                from .onboard_proofs import prove
            else:
                from .navigation_proofs import prove
            report = prove(number)
            path = args.out / report["case"] / REPORT
        else:
            path = args.out / REPORT
            if path.resolve() == args.input.resolve() or (path.exists() and path.samefile(args.input)):
                raise ValueError("Use separate input and output paths")
            panel = json.loads(args.input.read_text(encoding="utf-8"), object_pairs_hook=_unique)
            if isinstance(panel, dict) and "navigation" in panel:
                from .navigation import evaluate as review_routes
                report = review_routes(panel)
            else:
                report = evaluate(panel)
        write_report(path, report)
        print(path)
    except (ValueError, OSError, AssertionError) as exc:
        print(f"Source onboarding check failed. {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
