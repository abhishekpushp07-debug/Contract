"""R32 group 3: archive inventory, nesting and expansion limits, safe paths, passive workbooks."""
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat

from inspection.archive import _expand, directory
from inspection.limits import Budget, Hold, check
from workbook import inspect_sheets

from .core import Rejected, digest, sha

MEMBER_HOLDS = ("rejected", "encrypted", "unsupported")  # a single member is refused; others continue


def inventory(data, budget=None):
    """R32.11 Validate the whole central directory and return the member manifest; opens nothing."""
    entries = directory(data, {}, budget or Budget({}))
    return [dict(ordinal=e.ordinal, path=e.path, size=e.size, method=e.method, offset=e.offset)
            for e in entries]


def safe_target(root, path, mode):
    """R32.13 Resolve a member under its isolated root; refuse links and escaping names."""
    if stat.S_ISLNK(mode):
        raise Rejected("link_refused", path=path)
    if PurePosixPath(path).is_absolute() or "\\" in path or ":" in path:
        raise Rejected("path_escape", path=path)
    candidate = (root / path).resolve()
    if not candidate.is_relative_to(root):
        raise Rejected("path_escape", path=path)
    return candidate


def member_key(parent_sha, ordinal):
    """R32.15 Stable member identity: parent container digest plus directory ordinal."""
    return f"{parent_sha}:{ordinal}"


class Extractor:
    """R32.11-15 Plan the whole tree in memory under one budget, then commit files at once."""

    def __init__(self, root, *, depth=2, expanded_bytes=1_000_000, members=100):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.plan_root = self.root / ".plan"  # never created: member names are resolved against it
        self.limits = dict(depth=depth, expanded_bytes=expanded_bytes, members=members)
        self.events = []
        self.writes = 0
        self.done = {}
        self.provenance = {}

    def _plan(self, data, folder, depth, budget, rows, files):
        check(depth <= budget.limits["depth"], "depth_limit", "held")  # before opening the container
        parent = sha(data)
        entries = directory(data, {}, budget)
        self.events.append(("inventory", parent[:12], depth, len(entries)))
        for entry in entries:
            row = dict(key=member_key(parent, entry.ordinal), container=parent, ordinal=entry.ordinal,
                       path=entry.path, depth=depth, events=["check"], decision="reject")
            rows.append(row)
            try:
                target = safe_target(self.plan_root, (folder / entry.path).as_posix(), entry.mode)
                payload = _expand(data, entry, budget, row)  # charges the shared expansion budget first
            except Rejected as refused:
                row.update(state="rejected", reason=refused.reason)
                continue
            except Hold as hold:
                if hold.state not in MEMBER_HOLDS:
                    raise
                row.update(state=hold.state, reason=hold.reason)
                continue
            row.update(state="planned", reason=None, sha256=sha(payload), bytes=len(payload))
            if entry.path.endswith("/"):
                row["state"] = "directory"
            elif payload.startswith(b"PK\x03\x04") and entry.path.casefold().endswith(".zip"):
                row["state"] = "container"
                self._plan(payload, folder / (entry.path + ".contents"), depth + 1, budget, rows, files)
            elif target.relative_to(self.plan_root) in {f[0] for f in files}:
                row.update(state="rejected", reason="duplicate_target")  # never overwrite a sibling
            else:
                files.append((target.relative_to(self.plan_root), payload, row))

    def extract(self, container_id, data):
        """R32.11-13 Whole archive or nothing for structural and limit failures; bad members alone are refused."""
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", container_id):
            raise Rejected("bad_container_id")
        parent = sha(data)
        if parent in self.done:
            return self.done[parent]
        budget = Budget(self.limits)
        rows, files = [], []
        result = dict(container=container_id, sha256=parent)
        try:
            self._plan(data, PurePosixPath("."), 1, budget, rows, files)
        except Hold as stop:
            self.events.append(("stopped", parent[:12], stop.reason))
            result.update(outcome="stopped", reason=stop.reason, written=0, members=rows,
                          expanded_bytes=budget.used["expanded_bytes"])
            return result
        staging = self.root / ".staging" / container_id
        final = self.root / container_id
        if final.exists():
            raise Rejected("destination_exists", container=container_id)
        try:
            for relative, payload, row in files:
                target = staging / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                with open(target, "xb") as stream:
                    stream.write(payload)
                self.writes += 1
                row["state"] = "written"
                self.events.append(("write", parent[:12], str(relative)))
            staging.mkdir(parents=True, exist_ok=True)
            os.rename(staging, final)
        except BaseException:
            shutil.rmtree(staging, ignore_errors=True)
            raise
        for row in rows:
            self.provenance[row["key"]] = dict(container_id=container_id, container=row["container"],
                                               path=row["path"], ordinal=row["ordinal"])
        refused = [r for r in rows if r["state"] in ("rejected",) + MEMBER_HOLDS]
        result.update(outcome="partial" if refused else "complete", reason=None, written=len(files),
                      members=rows, expanded_bytes=budget.used["expanded_bytes"],
                      digest=digest([(r["key"], r["path"], r["state"], r.get("sha256")) for r in rows]))
        self.done[parent] = result
        return result

    def trace(self, key):
        """R32.15 Return the container a member key came from."""
        return self.provenance.get(key)


def passive_workbook(data):
    """R32.14 Read cell values only; macro and external parts are listed inert and their bytes withheld."""
    book = inspect_sheets(data)
    if book["macros_executed"] or book["formulas_executed"] or book["external_refresh"]:
        raise Rejected("active_content_executed")
    cells = {s["name"]: {ref: c["value"] for ref, c in sorted(s["cells"].items())} for s in book["sheets"]}
    inert = [dict(path=o["path"], sha256=o["sha256"], kind=o["kind"], state="inactive")
             for o in book["objects"]]
    return dict(sha256=book["sha256"], kind=book["kind"], cells=cells, inert_parts=inert,
                external=sorted(book["external_relationships"]) if book["external_relationships"] else [],
                macros_executed=False, external_refresh=False, warnings=book["warnings"])
