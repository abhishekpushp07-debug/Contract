"""R32.09 Bounded parser worker: separate process, page cap, memory cap, time cap, slot release."""
import json
from pathlib import Path
import resource
import subprocess
import sys

from .child import KINDS, MEMORY_EXIT
from .core import Rejected

ROOT = str(Path(__file__).resolve().parents[2])
LAUNCH = ("import sys; sys.path.insert(0, sys.argv[1]); "
          "from v3.r32.child import main; main(sys.argv[2:])")


class BoundedWorker:
    """R32.09 Each job runs in its own isolated interpreter; a slot is always released."""

    def __init__(self, slots=1, *, pages=64, memory_bytes=768 * 2**20, seconds=10.0):
        self.slots = slots
        self.limits = dict(pages=pages, memory_bytes=memory_bytes, seconds=seconds)
        self.busy = 0
        self.log = []

    def run(self, kind, data, **override):
        if kind not in KINDS:
            raise Rejected("unknown_parser", kind=kind)
        if self.busy >= self.slots:
            raise Rejected("no_free_slot")
        limits = dict(self.limits, **override)
        memory = limits["memory_bytes"]

        def bound():
            resource.setrlimit(resource.RLIMIT_AS, (memory, memory))
            resource.setrlimit(resource.RLIMIT_CORE, (0, 0))

        self.busy += 1
        try:
            proc = subprocess.Popen(
                [sys.executable, "-I", "-B", "-c", LAUNCH, ROOT, kind, json.dumps(limits)],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                preexec_fn=bound, cwd=ROOT)
            try:
                out, _ = proc.communicate(data, timeout=limits["seconds"])
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.communicate()
                result = dict(outcome="limit", reason="time_limit")
            else:
                if proc.returncode == 0:
                    result = json.loads(out)
                elif proc.returncode == MEMORY_EXIT:
                    result = dict(outcome="limit", reason="memory_limit")
                else:
                    result = dict(outcome="error", reason="parser_crash", code=proc.returncode)
        finally:
            self.busy -= 1
        self.log.append(dict(kind=kind, outcome=result["outcome"], reason=result["reason"]))
        return result
