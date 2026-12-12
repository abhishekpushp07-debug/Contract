"""Append-only reviewed projections. No raw dossiers in the archive."""
from dataclasses import dataclass
from hashlib import sha256
import json

from .engine import moment, publish, require


@dataclass(frozen=True)
class Edition:
    previous: str | None
    payload: bytes
    digest: str


def _digest(previous, payload):
    return sha256((previous or "").encode("ascii") + b"\n" + payload).hexdigest()


def _check(history):
    previous, effective, seen = None, None, set()
    for entry in history:
        require(entry.previous == previous and entry.digest == _digest(previous, entry.payload))
        snapshot = json.loads(entry.payload)
        at, revision = moment(snapshot["asOf"]), snapshot["revision"]
        require((effective is None or effective < at) and revision not in seen)
        seen.add(revision)
        previous, effective = entry.digest, at


def approve(history, directory, panel):
    """Call only after external review. Never change a previously returned edition."""
    payload = json.dumps(publish(directory, panel), sort_keys=True, ensure_ascii=False,
                         allow_nan=False).encode("utf-8")
    previous = history[-1].digest if history else None
    editions = (*history, Edition(previous, payload, _digest(previous, payload)))
    _check(editions)
    return editions


def read(history, *, revision=None, as_of=None):
    """Verify the complete predecessor chain before resolving any historical read."""
    require(revision is None or as_of is None)
    _check(history)
    for entry in reversed(history):
        snapshot = json.loads(entry.payload)
        if revision is not None and snapshot["revision"] != revision:
            continue
        if as_of is not None and moment(as_of) < moment(snapshot["asOf"]):
            continue
        return snapshot
    raise LookupError("No reviewed publication at that revision or time")
