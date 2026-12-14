"""Read one private PDF scan request or verify offline OCR examples."""
from argparse import ArgumentParser
from pathlib import Path
import sqlite3
import sys

import safeio
from identity.cli import _read, _write
from .worker import replay

REPORT = "ocr-decision.json"
CASES = {"all": tuple(range(1, 27)), **{f"P053.{n:02}": (n,) for n in range(1, 27)}}
for n in range(1, 26):
    CASES[f"C053.{n:02}"] = (6, 7) if n == 6 else (n+int(n > 6),)


class _Parser(ArgumentParser):
    def error(self, message):
        super().error("Check OCR command and arguments")


def main(argv=None):
    parser = _Parser(prog="tenderctl", description=__doc__, allow_abbrev=False)
    parser.add_argument("domain", choices=["ocr"])
    parser.add_argument("operation", choices=["recognise"])
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--case", choices=CASES, metavar="ID", help="P053.01–26, C053.01–25 or all")
    modes.add_argument("--input", type=Path, metavar="FILE", help="One private OCR request")
    parser.add_argument("--out", type=Path, default=Path("evidence/ocr-recognise"))
    args = parser.parse_args(argv)
    try:
        if args.case:
            from .proofs import prove
            planned = [prove(n) for n in CASES[args.case]]
            safeio.publish_reports(args.out, REPORT, planned)
            for result in planned:
                print(result["case"], result["pocket"], result["result"])
        else:
            _write(args.out/REPORT, replay(_read(args.input)))
            print("Private OCR trace saved.")
    except (ValueError, TypeError, OSError, OverflowError, RecursionError, AssertionError, sqlite3.Error):
        print("OCR failed. Check private input and output path.", file=sys.stderr)
        return 1
    return 0
