"""Read and restore named cadence snapshots in a supplied, linear journal."""
from copy import deepcopy

from policy.model import fields, require, rows

from .core import clock, code, count
from .plan import channel


class BrokenHistory(ValueError):
    """A plan no longer links to the preceding revision."""


def _record(history, snapshot):
    fields(snapshot, "revision previous intervals", "restored_from")
    name = code(snapshot["revision"])
    require(name not in history, "Repeated revision")
    if snapshot["previous"] != next(reversed(history), None):
        raise BrokenHistory("Missing or incorrect predecessor")
    intervals = snapshot["intervals"]
    require(isinstance(intervals, dict) and intervals, "Missing cadence settings")
    for kind, minutes in intervals.items():
        channel(kind)
        count(minutes, 1)
    if "restored_from" in snapshot:
        ref = code(snapshot["restored_from"])
        require(ref in history and intervals == history[ref]["intervals"], "Invalid restoration")
    history[name] = deepcopy(snapshot)


def versions(args):
    fields(args, "history read pending", "restore_as")
    history = {}
    for snapshot in rows(args["history"], "history"):
        _record(history, snapshot)
    name = code(args["read"])
    require(name in history, "Revision absent")
    pending = set()
    for job in rows(args["pending"], "pending"):
        fields(job, "id channel due_at", "priority worker")
        key = code(job["id"])
        require(key not in pending, "Duplicate pending job")
        pending.add(key)
        channel(job["channel"])
        clock(job["due_at"])
        count(job.get("priority", 0))
        if "worker" in job:
            code(job["worker"])

    if "restore_as" in args:
        _record(history, dict(revision=args["restore_as"], previous=next(reversed(history)),
                              restored_from=name, intervals=history[name]["intervals"]))
    return dict(history=list(history.values()), retrieved=deepcopy(history[name]),
                active=next(reversed(history)), pending=deepcopy(args["pending"]))
