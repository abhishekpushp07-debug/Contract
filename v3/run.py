"""Run every V3 phase suite under v3/<phase>/tests in order, then rebuild the ledger.

Usage: python3 -B v3/run.py [phase ...]   (phase ids such as r04 b01; default: all)
"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def phases(selected):
    found = sorted(p.parent.name for p in ROOT.glob("*/tests") if p.is_dir())
    return [p for p in found if not selected or p in selected]


def main(argv):
    status = 0
    for phase in phases([a.lower() for a in argv]):
        result = subprocess.run(
            [sys.executable, "-B", "-m", "unittest", "discover", "-s", f"v3/{phase}/tests", "-t", "."],
            cwd=ROOT.parent, capture_output=True, text=True)
        tail = (result.stderr.strip().splitlines() or ["(no output)"])[-1]
        print(f"{phase}: {'ok' if result.returncode == 0 else 'FAILED'} ({tail})")
        if result.returncode:
            sys.stderr.write(result.stderr[-4000:])
            status = 1
    from v3.ledger import build, problems
    print(build())
    for line in problems():
        print(f"ledger rule: {line}")
        status = 1
    return status


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT.parent))
    sys.exit(main(sys.argv[1:]))
