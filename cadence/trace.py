"""Write a complete reproducible directory, or keep the previous one intact."""
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from policy.model import require


TRACE = "cadence-trace.jsonl"
RECEIPT = "cadence-decision.json"


def encode(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False).encode()


def render(report):
    events = [dict(event="request", **report["fixture"]),
              dict(event="observation", **report["decision"])]
    if "case" in report:
        events.append(dict(event="check", case=report["case"], pocket=report["pocket"],
                           expected=report["expected"], replay=report["replay"],
                           mutation_detected=report["mutation_detected"], result=report["result"]))
    if "phase_check" in report:
        events.append(dict(event="phase_check", **report["phase_check"]))
    return b"".join(encode(event) + b"\n" for event in events)


def outputs(report):
    """The trace and its receipt, in publication order (receipt last)."""
    trace = render(report)
    receipt = dict(report, trace_sha256=sha256(trace).hexdigest())
    return {TRACE: trace, RECEIPT: encode(receipt) + b"\n"}


def publish(directory, report):
    require(not any(p.is_symlink() for p in (directory, *directory.parents)), "Invalid output path")
    files = outputs(report)
    directory.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if directory.exists() and any(directory.iterdir()):
        require(set(p.name for p in directory.iterdir()) == set(files), "Use a fresh directory")
        for name, payload in files.items():
            path = directory / name
            require(not path.is_symlink() and path.is_file() and path.read_bytes() == payload,
                    "Existing report differs")
        return
    with TemporaryDirectory(dir=directory.parent) as temp:
        staged = Path(temp) / "pair"
        staged.mkdir(mode=0o700)
        for name, content in files.items():
            path = staged / name
            path.write_bytes(content)
            path.chmod(0o600)
        staged.rename(directory)
