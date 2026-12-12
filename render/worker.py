"""Private subprocess. Consume exactly one job then release all session state."""
import json
import resource
import sys

from .session import Session, blank


def main():
    # The Python reader has its own ceiling. Chromium needs a large virtual
    # address reservation, so the optional adapter separately caps its JS heap.
    rule, job, browser = json.load(sys.stdin)
    if not browser:
        resource.setrlimit(resource.RLIMIT_AS, (192 * 1024**2, 192 * 1024**2))
    try:
        outcome = Session(job, rule).run(browser=browser)
    except MemoryError:
        outcome = blank(job, "memory-budget")
        outcome["status"] = "terminated"
    json.dump(outcome, sys.stdout, allow_nan=False)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        # Never forward input, parser details or browser diagnostics.
        sys.exit(1)
