"""Run an ordered, bounded, offline original-storage panel."""
import json
import sqlite3

from budget.model import fields
from identity.model import MAX_INPUT, encode
from policy.model import require
from transfers.stream import CHUNK, unpack
from .store import BlobStore


def _stream(chunks, interrupted):
    for chunk in chunks:
        yield unpack(chunk, CHUNK)
    if interrupted:
        raise ConnectionResetError("End of saved parts")


def replay(panel):
    try:
        raw = encode(panel).encode()
        require(len(raw) <= MAX_INPUT, "Panel too large")
        panel = json.loads(raw)
        fields(panel, "scope steps")
        steps = panel["steps"]
        require(isinstance(steps, list) and 1 <= len(steps) <= 256, "Invalid steps")
        events = []
        with BlobStore(panel["scope"]) as store:
            for step in steps:
                if step["op"] == "commit":
                    fields(step, "op manifest parts_b64", "interrupted rollback")
                    parts = step["parts_b64"]
                    cut = step.get("interrupted", False)
                    require(isinstance(parts, list) and len(parts) <= 1024 and type(cut) is bool,
                            "Invalid saved stream")
                    result = store.commit_stream(step["manifest"], _stream(parts, cut),
                                                 rollback=step.get("rollback", False))
                else:
                    result = store.action(step)
                events.append(result)
            return dict(store.report(), events=events)
    except (TypeError, KeyError, IndexError, AttributeError, ValueError, RecursionError, AssertionError,
            OSError, OverflowError, sqlite3.Error):
        raise ValueError("Invalid offline blob evidence or action") from None


def validate(panel, decision):
    """Recompute all decisions, rejecting even type-only changes at the first affected path."""
    def compare(actual, supplied, path):
        require(type(actual) is type(supplied), "Incorrect " + path)
        if isinstance(actual, dict):
            require(actual.keys() == supplied.keys(), "Incorrect " + path)
            for name in sorted(actual):
                compare(actual[name], supplied[name], path + "." + name)
        elif isinstance(actual, list):
            require(len(actual) == len(supplied), "Incorrect " + path)
            for i, (left, right) in enumerate(zip(actual, supplied)):
                compare(left, right, f"{path}.{i}")
        else:
            require(actual == supplied, "Incorrect " + path)
    compare(replay(panel), decision, "report")
    return True
