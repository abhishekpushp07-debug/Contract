"""Create a fresh private source-health report from a local batch."""
from argparse import ArgumentParser
import os
from pathlib import Path
import sys

import safeio
from identity.cli import _read, _write
from .collector import observe_source_run

REPORT = "telemetry-decision.json"
CASES = {
    "all": tuple(range(1, 27)),
    **{f"P084.{n:02}": (n,) for n in range(1, 27)},
    "C084.01": (1,), "C084.02": (2,), "C084.03": (3, 4),
    **{f"C084.{n:02}": (n + 1,) for n in range(4, 26)},
}


def main(argv=None):
    parser = ArgumentParser(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["telemetry"])
    parser.add_argument("operation", choices=["observe-source-run"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--input", type=Path, metavar="FILE", help="Private JSON batch")
    mode.add_argument("--case", choices=CASES, metavar="ID", help="P084.01–26, C084.01–25, all")
    parser.add_argument("--out", type=Path, default=Path("evidence/telemetry"))
    args = parser.parse_args(argv)
    old = os.umask(0o077)
    try:
        if args.case:
            from .proofs import prove
            planned = [prove(n) for n in CASES[args.case]]
            safeio.publish_reports(args.out, REPORT, planned)
            for result in planned:
                print(result["pocket"], result["case"], result["result"])
        else:
            _write(args.out / REPORT, observe_source_run(_read(args.input)))
            print("Private telemetry report written.")
    except (ValueError, OSError, RecursionError, OverflowError, AssertionError):
        print("Telemetry failed. Check local evidence and use a fresh output.", file=sys.stderr)
        return 1
    finally:
        os.umask(old)
    return 0
