"""Export an offline register, replay synthetic checks or inspect a recorded refresh."""
import argparse
import json
from pathlib import Path
import sys

import safeio
from policy.cli import write_report
from .demo import demo, example
from .engine import publish
from .refresh import rehearse


CASES = {
    "all": range(1, 27),
    **{f"P010.{i:02}": (i,) for i in range(1, 27)},
    "C010.01": (1, 2),
    **{f"C010.{i:02}": (i + 1,) for i in range(2, 26)},
}


def _unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Repeated key")
    return obj


def _load(path, target):
    if target.resolve() == path.resolve() or (target.exists() and target.samefile(path)):
        raise ValueError("Use separate input and output paths")
    return json.loads(safeio.read_input(path).decode("utf-8"), object_pairs_hook=_unique)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["coverage"])
    parser.add_argument("operation", choices=["publish"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--case", choices=CASES, metavar="ID", help="P010.nn, C010.nn or all")
    mode.add_argument("--demo", action="store_true", help="Regenerate the public archive sample")
    mode.add_argument("--input", type=Path, help="Private panel for the reviewed public directory")
    mode.add_argument("--refresh", type=Path, help="Private directory with captured observations")
    parser.add_argument("--source", help="Collector ID for --refresh")
    parser.add_argument("--listing", help="Exact approved URL for --refresh, never fetched")
    parser.add_argument("--out", type=Path, default=Path("evidence/coverage-publish"))
    args = parser.parse_args(argv)
    if args.refresh and not (args.source and args.listing):
        parser.error("A refresh requires both --source and --listing")
    if not args.refresh and (args.source is not None or args.listing is not None):
        parser.error("Only --refresh takes --source and --listing")
    try:
        if args.case:
            from .proofs import prove
            planned = [prove(n) for n in CASES[args.case]]
            safeio.publish_reports(args.out, "public-coverage.json", planned, identical="accept")
            for report in planned:
                target = args.out / report["case"] / "public-coverage.json"
                print(report["pocket"], report["case"], report["result"], target)
        else:
            if args.refresh:
                target = args.out / "retention.json"
                report = rehearse(example()[0], args.source, args.listing,
                                   _load(args.refresh / "explorer.json", target),
                                   _load(args.refresh / "frozen/http.json", target))
            elif args.input:
                target = args.out / "public-coverage.json"
                report = publish(example()[0], _load(args.input, target))
            else:
                target = args.out / "public.json"
                report = demo()
            write_report(target, report)
            print(target)
    except (OSError, ValueError, LookupError, TypeError, AssertionError, OverflowError, RecursionError) as error:
        reason = safeio.describe(error) if args.case else "Check inputs, approved scope and separate paths."
        print(f"Coverage publication failed. {reason}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
