"""Interpret headers, row qualifications and page transitions within one selection."""
from collections import defaultdict
import re

from policy.model import require


_ROLES = {
    "srno": "serial", "sno": "serial", "serial": "serial", "serialno": "serial",
    "itemno": "serial", "slno": "serial", "item": "item", "code": "code",
    "description": "description", "specification": "description", "particulars": "description",
    "package": "package", "packageid": "package", "lot": "package", "lotno": "package",
    "packagecode": "package", "lotcode": "package", "packageno": "package",
    "packagename": "package", "lotname": "package", "lotid": "package",
    "depositamount": "deposit", "emdamount": "deposit", "bidsecurity": "deposit",
    "qty": "quantity", "quantity": "quantity", "unit": "unit", "units": "unit",
    "rate": "rate", "amount": "amount", "deposit": "deposit", "emd": "deposit",
    "earnestmoney": "deposit", "fee": "fee", "total": "total", "value": "amount",
    "supply": "supply", "installation": "installation",
}
_GROUP = re.compile(r"(?:package|lot)(?:\s+(?:code|no\.?))?\s+([A-Za-z0-9][A-Za-z0-9./_-]{0,63})", re.I)


def _role(label):
    if re.fullmatch(r"(?:qty|quantity) [A-Za-z0-9]+", label, re.I):
        return "quantity"
    return _ROLES.get(re.sub(r"[. ]", "", label.casefold()), "other")


def _mark(row, issue):
    if issue not in row["issues"]:
        row["issues"].append(issue)


def _group(cell):
    return cell["col_span"] > 1


def _package(group):
    if not group or not re.match(r"(package|lot)\b", group, re.I):
        return None
    if re.fullmatch(r"(package|lot)(?: (?:details|schedule|deposits?|amounts?|security|summary))?",
                    group, re.I):
        return None
    match = _GROUP.fullmatch(group)
    require(match, "Ambiguous package heading")
    return match[1]


def _columns(parents, leaves):
    result = []
    for col, leaf in enumerate(leaves):
        parent = parents[col] if parents and parents[col] is not leaf else None
        label = leaf["value"]
        require(not _group(leaf) and label and any(c.isalpha() for c in label),
                "Missing or ambiguous heading")
        require(leaf.get("row_span", 1) == (2 if parents and not parent else 1),
                "Header reaches into body")
        group = parent["value"] if parent else None
        if parent:
            require(group and any(c.isalpha() for c in group) and parent.get("row_span", 1) == 1,
                    "Unreadable header group")
        result.append(dict(label=label, role=_role(label), parent=group, package=_package(group)))
    require(any(c["role"] != "other" for c in result), "Unrecognised header")
    for role in ("package", "serial", "description"):
        require(sum(c["role"] == role for c in result) <= 1, "Ambiguous key column")
    require(len({(c["parent"], c["label"]) for c in result}) == len(result), "Duplicate column label")
    return result


def _header(report, parents, leaves):
    columns = _columns(parents, leaves)
    # Record physical occurrences separately to keep the original evidence for
    # every page, including repetitions of just one logical heading.
    match = next((h for h in report["headers"] if h["columns"] == columns), None)
    if not match:
        match = dict(id=len(report["headers"])+1, columns=columns, occurrences=[])
        report["headers"].append(match)
    for cell in [*parents, *leaves]:
        cell["kind"] = "header"
    match["occurrences"].append(dict(page=leaves[0]["page"], leaves=[c["id"] for c in leaves],
                                     parents=[c["id"] for c in parents]))
    return match


def _notes(report, notes, page, previous):
    cue, footnotes = None, defaultdict(list)
    for note in notes:
        text = note["run"]["text"].strip()
        continued = re.fullmatch(r"continued from (?:page )?([0-9]{1,3})", text, re.I)
        count = re.fullmatch(r"total rows\s*:\s*([0-9]{1,5})", text, re.I)
        if continued:
            require(note["position"] == "above" and previous == int(continued[1]) and not cue,
                    "Contradictory continuation")
            cue = note["run"]["id"]
            note["kind"] = "continuation"
        elif count:
            require(report["counts"]["stated"] is None, "Multiple count assertions")
            report["counts"]["stated"] = int(count[1])
            note["kind"] = "count"
        elif (marker := re.fullmatch(r"(\*{1,3})\s+(.+)", text)) and note["position"] == "below":
            footnotes[marker[1]].append(note)
            note["kind"] = "footnote"
        elif note["position"] == "above" and re.match(r"(?:schedule|annexure|table)\b", text, re.I):
            note["kind"] = "title"
            report["titles"].append(dict(page=page, text=text, span=note["run"]["id"]))
        else:
            require(not text.casefold().startswith("continued"), "Unsupported continuation")
            note["kind"] = "unclassified"
            report["warnings"].append(dict(page=page, reason="unclassified_note", span=note["run"]["id"]))
        report["notes"].append(note)
    return cue, footnotes


def _qualify(cell, notes):
    value = cell["value"]
    if not value or "*" not in value:
        return
    marker = re.search(r"(\*{1,3})$", value)
    candidates = notes.get(marker[1], []) if marker and "*" not in value[:marker.start()] else []
    if len(candidates) == 1:
        note = candidates[0]
        cell["qualifiers"].append(dict(page=cell["page"], span=note["run"]["id"],
                                       text=note["run"]["text"], marker=marker[1]))
    else:
        cell["issues"].append("ambiguous_footnote")
        cell["value"] = None


def _row(cells, header, notes):
    columns = header["columns"]
    ids = [c["id"] for c in cells]
    for cell, col in zip(cells, columns, strict=True):
        if "kind" not in cell:
            cell.update(kind="body", role=col["role"])
            _qualify(cell, notes)
            if cell.get("row_span", 1) > 1 and col["role"] != "package":
                cell["issues"].append("ambiguous_row_span")
                cell["value"] = None
            if "\n" in (cell["value"] or "") and col["role"] not in ("description", "item"):
                cell["issues"].append("ambiguous_lines")
                cell["value"] = None
    values = [c["value"] for c in cells]
    roles = [c["role"] for c in columns]
    serial = values[roles.index("serial")] if "serial" in roles else None
    packages = {c["package"] for c in columns if c["package"]}
    explicit = values[roles.index("package")] if "package" in roles else None
    package = explicit
    if "package" not in roles and len(packages) == 1:
        # A group title cannot confer its code on an adjacent amount.
        ungrouped = any(not c["package"] and c["role"] in
                        ("deposit", "rate", "quantity", "unit", "amount", "fee", "total") for c in columns)
        if not ungrouped:
            package = next(iter(packages))
    row = dict(page=cells[0]["page"], line=max(c["row"] for c in cells), cells=ids,
               header=header["id"], occurrence=len(header["occurrences"]), values=values,
               serial=serial, package=package, kind="item", issues=[], fragments=[],
               qualified=[c["id"] for c in cells if c["qualifiers"]])
    for cell in cells:
        for reason in cell["issues"]:
            _mark(row, reason)
    nonempty = [v for v in values if v]
    if not nonempty:
        _mark(row, "empty_row")
    elif any(re.fullmatch(r"sub[ -]?total|grand total|total", v, re.I) for v in nonempty):
        row["kind"] = "subtotal"
    elif ("unit" in roles and values[roles.index("unit")] and len(nonempty) == 1):
        row["kind"] = "unit"
    if row["kind"] == "item":
        if "serial" in roles and not serial:
            _mark(row, "missing_serial")
        if "package" in roles and not explicit:
            _mark(row, "missing_package")
        if "package" not in roles and len(packages) == 1 and not package:
            _mark(row, "partial_package_scope")
        if any(role == "deposit" and value is None for role, value in zip(roles, values)):
            _mark(row, "missing_deposit")
        if explicit and packages and packages != {explicit}:
            row["package"] = None
            _mark(row, "conflicting_package")
        if "description" in roles:
            description = values[roles.index("description")] or ""
            if description.endswith(("...", "…", "-", " (continued)")):
                _mark(row, "split_row")
    return row


def _link(previous, row, columns, cue):
    """Only join marked, adjacent, non-conflicting fragments of the same serial."""
    match = re.fullmatch(r"(.+?)\s+\(cont\.\)", row["serial"] or "", re.I)
    if not match:
        return False
    roles = [c["role"] for c in columns]
    if (not cue or previous is None or row["issues"] or row["qualified"] or
            previous["issues"] != ["split_row"] or previous["header"] != row["header"] or
            previous["serial"] != match[1] or previous["package"] != row["package"] or
            previous["page"]+1 != row["page"] or "description" not in roles or
            not row["values"][roles.index("description")] or
            any(v and r not in ("serial", "description", "package")
                for r, v in zip(roles, row["values"]))):
        _mark(row, "unconfirmed_fragment")
        return False
    j = roles.index("description")
    previous["fragments"].append(dict(page=row["page"], cells=row["cells"], cue=cue))
    previous["values"][j] += "\n" + row["values"][j]
    previous["issues"].remove("split_row")
    return True


def append_page(report, matrix, notes):
    p = report["pages"][-1]["page"]
    prior = report["pages"][-2]["page"] if len(report["pages"]) > 1 else None
    cue, footnotes = _notes(report, notes, p, prior)
    previous = report["rows"][-1] if report["rows"] else None
    current, at, first = None, 0, True
    title = matrix[0][0]
    if title["col_span"] == len(matrix[0]) and re.match(
            r"(?:schedule|annexure|table)\b", title["value"] or "", re.I):
        require(title.get("row_span", 1) == 1 and len(matrix) > 1, "Ambiguous table title")
        title["kind"] = "title"
        report["titles"].append(dict(page=p, text=title["value"], cell=title["id"]))
        at += 1
    require(len({t["text"] for t in report["titles"]}) <= 1, "Conflicting table titles")
    while at < len(matrix):
        cells = matrix[at]
        at += 1
        parents = []
        if any(_group(c) for c in cells):
            parents = cells
            require(at < len(matrix), "Merged row without child labels")
            cells = matrix[at]
            at += 1
        if (not current or parents or
                [c["value"] for c in cells] == [c["label"] for c in current["columns"]]):
            require(not current or not first, "Consecutive headings")
            prior_header = current
            current = _header(report, parents, cells)
            if prior_header:
                require(parents or current["id"] == prior_header["id"], "Missing group on repeated header")
            if first and previous:
                last = report["headers"][previous["header"]-1]
                before, after = last["columns"], current["columns"]
                require(len(before) == len(after) and
                        all(old["label"] == new["label"] and (old["parent"] == new["parent"] or
                            old["package"] and new["package"]) for old, new in zip(before, after)),
                        "Unconfirmed page transition")
                report["edges"].append(dict(previous=prior, page=p, marker=cue,
                                            basis="printed_marker" if cue else "repeated_header"))
                if not cue:
                    report["warnings"].append(dict(page=p, reason="inferred_continuation"))
            require(at < len(matrix), "Heading without data")
            continue
        row = _row(cells, current, footnotes)
        if not _link(previous if first else None, row, current["columns"], cue):
            report["rows"].append(row)
        first = False
    referenced = {q["span"] for row in matrix for c in row for q in c["qualifiers"]}
    for group in footnotes.values():
        for note in group:
            if note["run"]["id"] not in referenced:
                report["warnings"].append(dict(page=p, reason="unlinked_footnote", span=note["run"]["id"]))


def summarize(report):
    serials = defaultdict(list)
    rows = report["rows"]
    for i, row in enumerate(rows, 1):
        row["id"] = i
        if row["kind"] == "item" and row["serial"]:
            serials[(row["package"], row["serial"])].append(row)
    for group in serials.values():
        if len(group) > 1:
            for row in group:
                _mark(row, "duplicate_serial")
    counts = report["counts"]
    counts["extracted"] = sum(r["kind"] == "item" for r in rows)
    counts["difference"] = None
    if counts["stated"] is not None:
        counts["difference"] = counts["stated"] - counts["extracted"]
        if counts["difference"]:
            report["warnings"].append(dict(reason="row_count_mismatch", difference=counts["difference"]))
    included = [r["id"] for r in rows if not r["issues"]]
    gaps = [r["id"] for r in rows if r["issues"]]
    status = "partial" if gaps or report["warnings"] or report["unresolved"] else "candidate"
    report["preview"] = dict(status=status, included=included, gaps=gaps, verified=False,
                             qualified=[r["id"] for r in rows if r["qualified"]])
