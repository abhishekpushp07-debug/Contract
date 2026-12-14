"""R37 group 3 (file replacement): content identity, section hashes, reverse dependencies and dated evidence."""
from collections import deque
import json

from v3.r37.core import Rejected, digest, sha


def file_bytes(doc):
    """R37 Canonical bytes of a synthetic workbook/PDF stand-in (sheets of cells plus page texts)."""
    return json.dumps({"pages": doc["pages"], "sheets": doc["sheets"]}, sort_keys=True).encode()


def content_identity(previous, replacement):
    """R37.11 Decide field reuse from verified byte digests, never from the filename."""
    if sha(replacement["bytes"]) != replacement["sha256"]:
        raise Rejected("digest_unverified", filename=replacement["filename"])
    same = previous["sha256"] == replacement["sha256"]
    return {"filename": replacement["filename"], "same_name": previous["filename"] == replacement["filename"],
            "previous": previous["sha256"], "replacement": replacement["sha256"], "same_content": same,
            "decision": "reuse_fields" if same else "re_extract"}


def section_hashes(doc):
    """R37.12 One hash per page and per worksheet, addressed by logical section name."""
    out = {f"page:{n}": digest(text) for n, text in enumerate(doc["pages"], 1)}
    out.update({f"sheet:{name}": digest(cells) for name, cells in doc["sheets"].items()})
    return out


def review_set(old, new):
    """R37.12 Only sections whose matching logical hash differs (or appear/disappear) need review."""
    a, b = section_hashes(old), section_hashes(new)
    changed = sorted(n for n in a.keys() & b.keys() if a[n] != b[n])
    cells = {n: sorted(c for c in old["sheets"][n[6:]].keys() | new["sheets"][n[6:]].keys()
                       if old["sheets"][n[6:]].get(c) != new["sheets"][n[6:]].get(c))
             for n in changed if n.startswith("sheet:")}
    return {"changed": changed, "added": sorted(b.keys() - a.keys()), "removed": sorted(a.keys() - b.keys()),
            "cells": cells}


def changed_locators(old, new):
    rs = review_set(old, new)
    locs = [f"{name[6:]}!{cell}" for name, cells in rs["cells"].items() for cell in cells]
    return sorted(locs + [n for n in rs["changed"] + rs["added"] + rs["removed"] if n.startswith("page:")])


def affected(changed, dependencies):
    """R37.13 Reverse-dependency walk from changed locators to every dependent derived field."""
    reverse = {}
    for field, inputs in dependencies.items():
        for item in inputs:
            reverse.setdefault(item, set()).add(field)
    seen, queue = set(), deque(changed)
    while queue:
        for field in sorted(reverse.get(queue.popleft(), ())):
            if field not in seen:
                seen.add(field)
                queue.append(field)
    return sorted(seen)


class Extractor:
    """R37.13 Re-extract only invalidated fields; untouched results are carried over unchanged."""

    def __init__(self, dependencies, formulas):
        self.dependencies, self.formulas, self.calls = dependencies, formulas, []

    def run(self, doc, previous=None, old_doc=None):
        if previous is None:
            todo = list(self.dependencies)
        else:
            todo = affected(changed_locators(old_doc, doc), self.dependencies)
        values = dict(previous or {})
        for field in self._order(todo):
            values[field] = self.formulas[field](doc, values)
            self.calls.append(field)
        return values, todo

    def _order(self, fields):
        done, out = set(), []

        def visit(f):
            if f in done:
                return
            done.add(f)
            for dep in self.dependencies[f]:
                if dep in self.dependencies and dep in fields:
                    visit(dep)
            out.append(f)
        for f in sorted(fields):
            visit(f)
        return out


class FileRefs:
    """R37.15 Validity interval per file reference, closed at the replacement's effective date when known."""

    def __init__(self):
        self.refs = {}

    def add(self, name, file_digest, valid_from, discovered):
        self.refs.setdefault(name, []).append({"digest": file_digest, "valid_from": valid_from, "valid_to": None,
                                               "discovered": discovered, "effective_known": True})

    def current(self, name):
        return next(r for r in self.refs[name] if r["valid_to"] is None)

    def replace(self, name, file_digest, *, effective, discovered):
        prior = self.current(name)
        if prior["digest"] == file_digest:
            return None
        boundary = effective or discovered
        prior["valid_to"] = boundary
        self.refs[name].append({"digest": file_digest, "valid_from": boundary, "valid_to": None,
                                "discovered": discovered, "effective_known": effective is not None})
        return boundary

    def at(self, name, day):
        return next((r["digest"] for r in self.refs[name]
                     if r["valid_from"] <= day and (r["valid_to"] is None or day < r["valid_to"])), None)

    def is_open(self, file_digest):
        return any(r["digest"] == file_digest and r["valid_to"] is None for rs in self.refs.values() for r in rs)


class EvidenceLinks:
    """R37.14 One open evidence link per field; superseding closes the prior link at the replacement boundary."""

    def __init__(self, files):
        self.files, self.links = files, []

    def link(self, field, value, file_digest, valid_from):
        if not self.files.is_open(file_digest):
            raise Rejected("cites_superseded_schedule", field=field, file=file_digest)
        for row in self.links:
            if row["field"] == field and row["valid_to"] is None:
                if (row["value"], row["file"]) == (value, file_digest):
                    return None
                row["valid_to"] = valid_from
        row = {"field": field, "value": value, "file": file_digest, "valid_from": valid_from, "valid_to": None}
        self.links.append(row)
        return row

    def current(self, field):
        return next((r for r in self.links if r["field"] == field and r["valid_to"] is None), None)

    def history(self, field):
        return [r for r in self.links if r["field"] == field]

    def audit(self):
        """R37.14 Current links that still cite a closed file reference (an obsolete schedule)."""
        return [{"field": r["field"], "file": r["file"], "reason": "cites_superseded_schedule"}
                for r in self.links if r["valid_to"] is None and not self.files.is_open(r["file"])]
