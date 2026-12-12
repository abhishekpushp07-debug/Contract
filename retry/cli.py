"""Simulate failure recovery without contacting any publisher."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

from policy.model import require
from . import simulate
from .trace import TRACE, encode, publish


CASES = {
    "all": tuple(range(1, 27)),
    **{f"P016.{i:02}": (i,) for i in range(1, 27)},
    **{f"C016.{i:02}": (i,) for i in range(1, 5)},
    "C016.05": (5, 6),
    **{f"C016.{i:02}": (i + 1,) for i in range(6, 26)},
}


def _unique(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "Duplicate field")
    return obj


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["retry"])
    parser.add_argument("operation", choices=["simulate"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--case", choices=CASES, metavar="ID", help="P016.nn, C016.nn or all")
    mode.add_argument("--input", type=Path, help="Private JSON scenario")
    parser.add_argument("--out", type=Path, default=Path("evidence/retry-simulate"))
    args = parser.parse_args(argv)
    try:
        if args.case:
            from .proofs import prove
            for n in CASES[args.case]:
                report = prove(n)
                directory = args.out / report["case"]
                publish(directory, report)
                print(report["pocket"], report["case"], report["result"], directory / TRACE)
        else:
            path = args.input
            require(path.is_file() and not path.is_symlink() and path.stat().st_size <= 8 * 1024**2,
                    "Expected a small regular file")
            panel = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique)
            decision = simulate(panel)
            # A private input can contain body text. Bind it without echoing it into either output.
            publish(args.out, dict(kind="simulation", input_sha256=sha256(encode(panel)).hexdigest(),
                                   decision=decision))
            print("Private retry simulation written.")
    except (ValueError, OSError, AssertionError, RecursionError, OverflowError):
        print("Retry simulation failed. Check the input and output directory.", file=sys.stderr)
        return 1
    return 0
