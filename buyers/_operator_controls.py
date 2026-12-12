"""Exercise reversed rules in a separate process, only on two built-in examples."""

import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from . import cli, organization, registry
from .fixtures import fixture


def reversed_lookup(number, panel):
    """Inspect the actual CLI file. Never replace a rule in the calling process."""
    with TemporaryDirectory() as folder:
        path = Path(folder) / "request.json"
        frozen = json.dumps(panel, ensure_ascii=False, sort_keys=True, allow_nan=False).encode()
        path.write_bytes(frozen)
        run = subprocess.run(
            [sys.executable, "-B", "-m", "buyers._operator_controls", str(number), str(path)],
            cwd=Path(__file__).resolve().parents[1], capture_output=True, text=True,
        )
        if run.returncode or path.read_bytes() != frozen:
            raise AssertionError(f"Operator control failed for case {number}: {run.stderr.strip()}")
        return json.loads((path.parent / cli.REPORT).read_bytes())


def _approve(proposals, buyers):
    return [dict(row, status="approved", reason="assumed_duplicate")
            for row in organization.review_merges(proposals, buyers)]


def _allow_cycle(buyers, offices):
    try:
        organization.validate_hierarchy(buyers, offices)
    except ValueError as exc:
        if str(exc) != "Hierarchy cycle":
            raise


if __name__ == "__main__":
    case, request = int(sys.argv[1]), Path(sys.argv[2])
    if case not in (21, 24) or json.loads(request.read_bytes()) != fixture(case):
        raise ValueError("Only the built-in control fixtures are accepted")
    if case == 21:
        registry.review_merges = _approve
    else:
        registry.validate_hierarchy = _allow_cycle
    sys.exit(cli.main(["buyers", "lookup", "--input", str(request), "--out", str(request.parent)]))
