"""Recover rectangular faces in the original, unrotated PDF coordinate system."""
from collections import defaultdict
from itertools import pairwise

from budget.model import fields, number
from policy.model import require


def inside(inner, outer):
    x, y, r, t = inner
    l, b, right, top = outer
    return l <= x and b <= y and r <= right and t <= top


def overlaps(a, b):
    # Also select thin rule segments with an endpoint inside the selection.
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def rectangle(box, outer):
    require(type(box) is list and len(box) == 4 and all(type(x) in (int, float) for x in box)
            and box[0] < box[2] and box[1] < box[3] and inside(box, outer), "Invalid region")
    return box


def _cover(segments, a, b):
    """A shared edge can be absent or complete. Never extend a partial rule."""
    parts = sorted((max(a, lo), min(b, hi)) for lo, hi in segments if lo < b and a < hi)
    if not parts:
        return False
    cursor = a
    for left, right in parts:
        require(left <= cursor, "Broken grid rule")
        cursor = max(cursor, right)
    require(cursor == b, "Short grid rule")
    return True


def _dimensions(xs, ys):
    require(3 <= len(xs) <= 17 and 2 <= len(ys) <= 65, "Unsupported grid dimensions")
    require(all(b-a >= 4 for a, b in pairwise(xs)) and all(a-b >= 4 for a, b in pairwise(ys)),
            "Indistinct boundaries")


def _ruled(lines):
    horizontal, vertical = defaultdict(list), defaultdict(list)
    for line in lines:
        l, b, r, t = line["box"]
        require((l == r) != (b == t), "Unsupported rule orientation")
        if l == r:
            vertical[l].append((b, t))
        else:
            horizontal[b].append((l, r))
    xs, ys = sorted(vertical), sorted(horizontal, reverse=True)
    _dimensions(xs, ys)
    frame = [xs[0], ys[-1], xs[-1], ys[0]]
    require(all(inside(line["box"], frame) for line in lines), "Rule outside grid")
    # Connect adjacent squares only across absent edges. A merged face must
    # cover a rectangle, and cannot contain even a single internal rule.
    joins = defaultdict(set)
    cuts = []
    slots = [(i, j) for i in range(len(ys)-1) for j in range(len(xs)-1)]

    def boundary(first, second, present, exterior):
        if exterior:
            require(present, "Open grid frame")
        elif present:
            cuts.append((first, second))
        else:
            joins[first].add(second)
            joins[second].add(first)

    for i, y in enumerate(ys):
        for j, (l, r) in enumerate(pairwise(xs)):
            boundary((i-1, j), (i, j), _cover(horizontal[y], l, r), i in (0, len(ys)-1))
    for j, x in enumerate(xs):
        for i, (t, b) in enumerate(pairwise(ys)):
            boundary((i, j-1), (i, j), _cover(vertical[x], b, t), j in (0, len(xs)-1))
    owners, faces = {}, []
    for start in slots:
        if start in owners:
            continue
        group, pending = set(), [start]
        while pending:
            spot = pending.pop()
            if spot not in group:
                group.add(spot)
                owners[spot] = start
                pending.extend(joins[spot])
        i, j = start
        rows, cols = zip(*group)
        h, w = max(rows)-i+1, max(cols)-j+1
        require(j == min(cols) and len(group) == h*w, "Irregular merged cell")
        faces.append((i, j, h, w))
    require(all(owners[a] != owners[b] for a, b in cuts), "Ambiguous merged cell")
    return dict(method="ruled", x=xs, y=ys, confidence="ruled_edges"), faces


def _unruled(spans, box):
    """Infer gutters only for repeated left anchors and separated lines."""
    grouped = defaultdict(list)
    for run in spans:
        grouped[run["box"][3]].append(run["box"])
    bands = [sorted(grouped[top]) for top in sorted(grouped, reverse=True)]
    require(len(bands) >= 2 and len({len(row) for row in bands}) == 1, "Unaligned rows")
    xs, ys = [box[0]], [box[3]]
    columns = list(zip(*bands))
    for col in columns:
        anchors = [b[0] for b in col]
        require(max(anchors)-min(anchors) <= 2, "Unaligned columns")
    for left, right in pairwise(columns):
        end, start = max(b[2] for b in left), min(b[0] for b in right)
        require(start-end >= 8, "Insufficient gutter")
        xs.append((end+start)/2)
    for above, below in pairwise(bands):
        end, start = min(b[1] for b in above), max(b[3] for b in below)
        require(end-start >= 2, "Overlapping bands")
        ys.append((end+start)/2)
    xs.append(box[2])
    ys.append(box[1])
    _dimensions(xs, ys)
    confidence = "moderate" if len(bands) >= 3 else "low"
    return dict(method="inferred", x=xs, y=ys, confidence=confidence, aligned_bands=len(bands)), [
        (i, j, 1, 1) for i in range(len(bands)) for j in range(len(columns))]


def _run(s):
    return {k: s[k] for k in ("id", "stream", "offset", "end", "box", "upright", "text", "glyphs")}


def _read_cell(spans):
    """Preserve wraps and adjoining font changes. Flag overprints and wide gaps."""
    spans.sort(key=lambda s: (-s["box"][3], s["box"][0], s["id"]))
    text = ""
    prior = None
    for run in spans:
        x, _, _, y = run["box"]
        if prior:
            _, bottom, end, top = prior["box"]
            if top != y:
                if y > bottom:
                    return None
                text += "\n"
            elif x < end or x-end > run["size"]:
                return None
            elif x-end > run["size"]*0.2:
                text += " "
        prior = run
        text += run["text"]
    return text.strip() or None


def extract_region(page, box, report, observations):
    rectangle(box, page["crop"])
    require(page["rotation"] == 0 and page["status"] in ("complete", "partial") and
            not page["images"], "Use unrotated text evidence")
    lines, spans = [], []
    for items, selected in ((page["lines"], lines), (page["spans"], spans)):
        for item in items:
            if inside(item["box"], box):
                selected.append(item)
            else:
                require(not overlaps(item["box"], box), "Selection cuts evidence")
    require(spans and all(s["role"] in ("body", "unmapped") for s in spans), "Unsafe text layer")
    axes, faces = _ruled(lines) if lines else _unruled(spans, box)
    xs, ys = axes["x"], axes["y"]
    p = page["page"]
    base = {k: page[k] for k in ("hash", "scope_id", "page", "object_id", "crop", "version")}
    meta = dict(base, axes=axes, box=box, job_id=page["job_id"], label=page["label"],
                rules=lines, status=page["status"], warnings=page["warnings"])
    matrix = [[None]*(len(xs)-1) for _ in ys[1:]]
    local = []
    for i, j, h, w in faces:
        rect = [xs[j], ys[i+h], xs[j+w], ys[i]]
        ident = len(report["cells"])+1
        locator = dict(base, selection=report["selection"], cell=ident, box=rect, runs=[])
        cell = dict(id=ident, page=p, row=i+1, column=j+1, col_span=w,
                    locator=locator, issues=[], qualifiers=[])
        if report["schema"] == "V2":
            cell["row_span"] = h
        else:
            require(h == 1, "V1 cannot represent row spans")
        report["cells"].append(cell)
        local.append(cell)
        for r in range(i, i+h):
            for c in range(j, j+w):
                matrix[r][c] = cell

    def hits(area):
        return [c for c in local if overlaps(area, c["locator"]["box"])]

    def dispute(reason, run, affected, observation=None):
        raw = dict(base, reason=reason, run=_run(run), cells=[c["id"] for c in affected])
        if observation:
            raw["observation"] = observation
        report["unresolved"].append(raw)
        for c in affected:
            if reason not in c["issues"]:
                c["issues"].append(reason)

    groups = defaultdict(list)
    notes = []
    for run in spans:
        area = run["box"]
        native = hits(area)
        observation = observations.pop((p, run["id"]), None)
        if observation:
            require(observation["scope_id"] == page["scope_id"] and
                    observation["text"] == run["text"] and len(native) == 1,
                    "Unbound OCR observation")
            observed = rectangle(observation["box"], box)
            claimed = hits(observed)
            if not inside(observed, native[0]["locator"]["box"]):
                affected = native + [c for c in claimed if c not in native]
                dispute("ocr_drift", run, affected, observation)
        if not native:
            require(not run.get("unmapped"), "Unreadable table note")
            position = "above" if area[1] >= ys[0] else "below" if area[3] <= ys[-1] else "side"
            notes.append(dict(position=position, page=p, run=_run(run)))
        elif len(native) != 1 or not inside(area, native[0]["locator"]["box"]):
            dispute("straddles_boundary", run, native)
        else:
            groups[native[0]["id"]].append(run)
            if run.get("unmapped"):
                dispute("unmapped_glyph", run, native)
    for cell in local:
        source = groups[cell["id"]]
        value = _read_cell(source)
        if source and value is None:
            for run in source:
                dispute("unclear_text", run, [cell])
        cell["locator"]["runs"] = [_run(s) for s in source]
        cell["text"] = value
        cell["value"] = None if cell["issues"] else value
    report["pages"].append(meta)
    return matrix, notes


def ocr_index(observations, reader):
    require(type(observations) is list and len(observations) <= 256, "Invalid OCR list")
    result = {}
    for o in observations:
        fields(o, "page scope_id span text box")
        require("ocr" in reader.scope["reader_grant"]["readers"], "Missing OCR grant")
        ident = number(o["page"], reader.page_count), number(o["span"], 128)
        require(ident not in result, "Duplicate OCR observation")
        result[ident] = o
    return result
