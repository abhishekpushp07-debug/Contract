"""Publish the ordered trace and its receipt together in a private directory."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from budget.model import encode as json_string
from policy.model import require


TRACE = "recovery-schedule.jsonl"
RECEIPT = "retry-decision.json"


def encode(value):
    return json_string(value).encode()


def render(report):
    header = {k: v for k, v in report.items() if k not in ("decision", "expected", "mutation_detected",
                                                            "replay", "result")}
    summary = {k: v for k, v in report["decision"].items() if k != "events"}
    lines = [dict(event="request", **header)]
    lines.extend(dict(event="step", **e) for e in report["decision"]["events"])
    lines.append(dict(event="summary", **summary))
    if "case" in report:
        lines.append(dict(event="check", expected=report["expected"], replay=report["replay"],
                          mutation_detected=report["mutation_detected"], result=report["result"]))
    return b"".join(encode(row) + b"\n" for row in lines)


def outputs(report):
    """The trace and its receipt, in publication order (receipt last)."""
    trace = render(report)
    receipt = dict(report, trace_sha256=sha256(trace).hexdigest())
    return {TRACE: trace, RECEIPT: encode(receipt) + b"\n"}


def publish(directory, report):
    require(not any(p.is_symlink() for p in (directory, *directory.parents)), "Unsafe output")
    files = outputs(report)
    directory.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if directory.exists() and any(directory.iterdir()):
        require({p.name for p in directory.iterdir()} == set(files), "Use a new directory")
        for name, data in files.items():
            path = directory / name
            require(not path.is_symlink() and path.is_file() and path.read_bytes() == data,
                    "Existing report differs")
        return
    with TemporaryDirectory(dir=directory.parent) as temp:
        staged = Path(temp) / "pair"
        staged.mkdir(mode=0o700)
        for name, data in files.items():
            path = staged / name
            path.write_bytes(data)
            path.chmod(0o600)
        staged.rename(directory)
