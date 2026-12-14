"""Run dated directory queries and offline geography checks."""

import argparse
import json
from pathlib import Path
import re
import sys

import safeio
from policy.cli import write_report

from . import Directory, as_of, diff, replay, worksite_filter


REPORT = "jurisdiction-resolution.json"


def case_numbers(case):
    if case == "all":
        return range(1, 27)
    if not re.fullmatch(r"[PC]002\.[0-9]{2}", case):
        raise ValueError("Use P002.01 to P002.26, C002.01 to C002.25 or all")
    canonical = case.startswith("C")
    number = int(case[-2:])
    if not 1 <= number <= (25 if canonical else 26):
        raise ValueError("Case number outside Phase 2")
    if canonical and number == 9:
        return (9, 10)
    return (number + 1 if canonical and number > 9 else number,)


def _identifier(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Expected a nonempty identifier")
    return value


def _assertions(rows):
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise ValueError("Assertions must be a list of objects")
    if len({_identifier(row.get("id")) for row in rows}) != len(rows):
        raise ValueError("Repeated assertion ID")
    return rows


def evaluate(panel):
    """Resolve independent observations or grouped notices against one frozen release."""
    required = {"releases", "as_of"}
    optional = {"assertions", "notices", "lineage", "worksite_filter", "compare", "coverage"}
    if not isinstance(panel, dict) or not required <= panel.keys() <= required | optional:
        raise ValueError("Provide releases, as_of and recognized geography queries only")
    releases = panel["releases"]
    if not isinstance(releases, list) or not releases or not all(isinstance(r, dict) for r in releases):
        raise ValueError("Expected one or more directory releases")
    by_id = {_identifier(r.get("release")): r for r in releases}
    if len(by_id) != len(releases):
        raise ValueError("Repeated release ID")
    directory = as_of(releases, panel["as_of"])
    report = {"release": directory.release, "snapshot": directory.snapshot}
    rows = _assertions(panel.get("assertions", []))
    if "compare" in panel:
        previous = _identifier(panel["compare"])
        if previous not in by_id:
            raise ValueError("Unknown comparison release")
        baseline = Directory(by_id[previous])
        if baseline.snapshot >= directory.snapshot:
            raise ValueError("Comparison requires an earlier snapshot")
        report["diff"] = diff(baseline, directory)
        report["replay"] = replay(baseline, directory, [baseline.resolve(row) for row in rows])
    if "assertions" in panel:
        # A comparison reuses unchanged rows. Do not resolve the full batch again.
        report["assertions"] = (report["replay"]["results"] if "compare" in panel
                                else [directory.resolve(row) for row in rows])
    if "notices" in panel:
        if not isinstance(panel["notices"], dict):
            raise ValueError("Notices must map IDs to groups of assertions")
        report["notices"] = {
            _identifier(key): directory.notice(_assertions(group))
            for key, group in panel["notices"].items()
        }
    if "worksite_filter" in panel:
        if "notices" not in report:
            raise ValueError("A worksite filter requires notices")
        key = _identifier(panel["worksite_filter"])
        report["matching_notices"] = sorted(
            name for name, notice in report["notices"].items() if worksite_filter([notice], key)
        )
    if "lineage" in panel:
        keys = panel["lineage"]
        if not isinstance(keys, list) or len({_identifier(key) for key in keys}) != len(keys):
            raise ValueError("Lineage expects a list of unique keys")
        report["lineage"] = {
            key: {"predecessors": directory.predecessors(key),
                  "successors": directory.successors(key)}
            for key in keys
        }
    if "coverage" in panel:
        report["coverage"] = directory.coverage(panel["as_of"], _identifier(panel["coverage"]))
    return report


def _unique_object(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Duplicate property in JSON input")
    return obj


def _invalid_number(value):
    raise ValueError(f"Invalid JSON number {value}")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tenderctl")
    parser.add_argument("domain", choices=["geo"])
    parser.add_argument("operation", choices=["resolve"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--case", metavar="ID", help="P002.nn, C002.nn or all")
    mode.add_argument("--input", metavar="FILE", type=Path, help="Local JSON directory and queries")
    parser.add_argument("--out", type=Path, default=Path("evidence/geo-resolve"),
                        help="Root directory for local evidence")
    args = parser.parse_args(argv)
    try:
        if args.input:
            path = args.out / REPORT
            if path.resolve() == args.input.resolve():
                raise ValueError("Use separate input and output paths")
            panel = json.loads(safeio.read_input(args.input).decode("utf-8"),
                               object_pairs_hook=_unique_object, parse_constant=_invalid_number)
            write_report(path, evaluate(panel))
            print(path)
        else:
            from .proofs import prove

            planned = [prove(number) for number in case_numbers(args.case)]
            safeio.publish_reports(args.out, REPORT, planned, identical="accept")
            for report in planned:
                path = args.out / report["case"] / REPORT
                print(report["pocket"], report["case"], report["result"], path)
    except (ValueError, OSError, AssertionError) as exc:
        print(f"Geography resolution failed · {safeio.describe(exc)}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
