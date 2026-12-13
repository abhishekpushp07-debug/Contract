"""Run independent offline checks in order, with TENDER_TEST_JOBS=1 for serial runs."""
from concurrent.futures import ThreadPoolExecutor
import os
import subprocess
import sys


def ordered(worker, items):
    jobs = os.environ.get("TENDER_TEST_JOBS", "2")
    if jobs not in ("1", "2"):
        raise ValueError("TENDER_TEST_JOBS must be 1 or 2")
    with ThreadPoolExecutor(max_workers=int(jobs)) as pool:
        # map yields results (and raises worker exceptions) in input order.
        yield from pool.map(worker, items)


def discover(folder):
    return subprocess.run(["python3", "-B", "-m", "unittest", "discover", "-s", folder],
                          capture_output=True)


def main(folders):
    if not folders:
        raise ValueError("expected at least one test folder")
    status = 0
    for result in ordered(discover, folders):
        sys.stdout.buffer.write(result.stdout)
        sys.stdout.buffer.flush()
        sys.stderr.buffer.write(result.stderr)
        sys.stderr.buffer.flush()
        if result.returncode:
            print(f"{result.args[-1]} failed ({result.returncode})", file=sys.stderr)
            status = status or result.returncode
    return status


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except (ValueError, OSError) as error:
        sys.exit(str(error))
