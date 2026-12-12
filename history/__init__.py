"""Deterministic, offline archive import and incremental scan simulation."""
from contextlib import closing
import sqlite3

from cadence.core import code, count, source_key
from policy.model import fields, require, rows
from .dispatch import dispatch
from .journal import Journal, Reader
from .plan import Plan, day, forecast


def observations(samples):
    data, references = {}, set()
    for part in rows(samples, "observations"):
        fields(part, "start end reported", "first_id page_count attempts")
        first = count(part["first_id"]) if "first_id" in part else None
        key = day(part["start"]), day(part["end"]), first
        require(key not in data, "Duplicated observation window")
        count(part["reported"])
        data[key] = part
        for attempt in rows(part.get("attempts", []), "attempts"):
            fields(attempt, "page rows bytes evidence", "crash restart")
            ref = code(attempt["evidence"])
            require(ref not in references, "A read needs its own evidence")
            references.add(ref)
    return data


class Importer:
    reader_type = Reader

    def __init__(self, request, db):
        fields(request, "source plan observations", "schedule throughput")
        self.key = source_key(request["source"])
        self.plan = Plan(request["plan"])
        self.data = observations(request["observations"])
        self.journal = Journal(db)
        self.work, self.windows = [], []
        self.readers, self.children = {}, {}
        self.child_indices = set()
        for window in self.plan.windows:
            self.prepare(window)
        require(not self.data, "Observation outside plan")
        self.forecast = forecast(request["throughput"]) if "throughput" in request else None
        self.dispatch = dispatch(self.work, request.get("schedule"), self.journal, self.plan)

    def prepare(self, window):
        index = len(self.windows)
        require(index < 20000, "Too many split windows")
        info = window.describe(self.plan.inclusive)
        self.link(info, index)
        self.windows.append(info)
        sample = self.data.pop(window.key, None)
        if not window.supported or sample is None:
            require(sample is None, "Unavailable window has observations")
            reason = "unsupported" if not window.supported else "unobserved"
            info.update(complete=False, unique=None, problems=[reason])
        elif self.plan.cap and sample["reported"] >= self.plan.cap:
            require("attempts" not in sample and "page_count" not in sample, "Split before reading")
            info["reported"] = sample["reported"]
            parts = self.split(window)
            if not parts:
                info.update(complete=False, unique=None, problems=["portal_cap"])
            else:
                self.children[index] = [self.prepare(child) for child in parts]
                self.child_indices.update(self.children[index])
        else:
            require("attempts" in sample and "page_count" in sample, "Missing page manifest")
            reader = self.reader_type(self.plan, self.journal, window, index, sample)
            self.readers[index] = reader
            self.work.extend((reader, attempt) for attempt in sample["attempts"])
        return index

    def split(self, window):
        return window.split()

    def evaluate(self, index):
        info = self.windows[index]
        if index in self.readers:
            result, ids = self.readers[index].result()
            info.update(result)
            return ids
        if index not in self.children:
            return set()
        children = self.children[index]
        ids = set().union(*(self.evaluate(i) for i in children))
        problems = []
        if not all(self.windows[i]["complete"] for i in children):
            problems.append("incomplete_child")
        if len(ids) != info["reported"]:
            problems.append("count_mismatch")
        info.update(children=children, unique=len(ids), complete=not problems, problems=problems)
        return ids

    def link(self, info, index):
        info["predecessor"] = index - 1 if index else None

    def coverage(self):
        # A read at the latest partition follows explicit predecessor bindings.
        cursor = len(self.windows) - 1 if self.windows else None
        gaps = []
        while cursor is not None:
            info = self.windows[cursor]
            if not info["complete"]:
                gaps.append(dict(window=cursor, start=info["start"], end=info["end"],
                                 reasons=info["problems"]))
            if cursor and info.get("predecessor") != cursor - 1:
                gaps.append(dict(window=cursor, start=info["start"], end=info["end"],
                                 reasons=["broken_predecessor"]))
                break
            cursor = info["predecessor"]
        return list(reversed(gaps))

    def approve(self, gaps):
        return bool(self.windows) and not gaps

    def report(self):
        for i in range(len(self.windows)):
            if i not in self.child_indices:
                self.evaluate(i)
        gaps = self.coverage()
        return dict(source_key=self.key, retention_floor=str(self.plan.floor), start=str(self.plan.start),
                    end=str(self.plan.end), windows=self.windows, tenders=self.journal.records(),
                    live=self.dispatch, projection=self.forecast, gaps=gaps, approved=self.approve(gaps))


def import_history(request):
    """Import one source's caller-supplied observations. Nothing persists outside the receipt."""
    with closing(sqlite3.connect(":memory:")) as db:
        return Importer(request, db).report()
