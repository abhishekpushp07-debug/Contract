"""Map bounded C054 and C055 observations into rows without executing cell contents."""
from collections import defaultdict
from decimal import Decimal
from hashlib import sha256
import re

import lots
import tables
import workbook
from budget.model import fields
from inspection.archive import unpack
from inspection.limits import Budget
from inspection.workbook import _MAIN as M, _parse
from policy.model import require
from transfers.stream import CAP, _blocks, unpack as decode
from .scope import check_attachment, check_label, check_pdf

LABELS = {
    "serial": "serial", "sr no": "serial", "item no": "serial", "item number": "serial",
    "description": "description", "specification": "description", "particulars": "description",
    "code": "code", "sor code": "code", "unit": "unit", "qty": "quantity", "quantity": "quantity",
    "rate": "rate", "bidder rate": "rate", "amount": "amount", "alternative to": "alternate",
    "package": "package", "lot": "lot", "package cover": "cover", "gst": "gst",
    "convert to": "target", "parent": "parent",
}


def _role(value):
    return LABELS.get(" ".join((value or "").casefold().replace(".", "").split()))


def _header(labels):
    roles = {k: _role(v) for k, v in labels.items() if v}
    names = set(roles.values())
    if not ({"serial", "description", "quantity", "unit"} <= names or
            {"cover", "quantity", "unit", "amount"} <= names):
        return None
    require(None not in names and len(names) == len(roles), "Ambiguous BOQ columns")
    if "cover" in names:
        require(names <= {"cover", "quantity", "unit", "amount", "package", "lot"},
                "Ambiguous cover")
    else:
        require("rate" in names or "amount" in names, "No financial columns")
    return roles


def _fills(saved, digest):
    # C055 records direct style indexes. Read literal solid fills from those
    # same verified bytes for evidence only. Colour never assigns a role.
    if "body_b64" in saved:
        blob = decode(saved["body_b64"], CAP)
    else:
        chunks = saved["transfer"]["steps"][-1]["response"]["chunks"]
        blob = b"".join(data for _, data in _blocks(chunks))
    require(sha256(blob).hexdigest() == digest, "Unbound style evidence")
    parts = unpack(blob, dict(members=[]), Budget({}))
    data = next((b for entry, b in parts if entry["path"] == "xl/styles.xml"), None)
    result = {}
    if data:
        styles = _parse(data)
        fills = styles.findall(M+"fills/"+M+"fill")
        for i, xf in enumerate(styles.findall(M+"cellXfs/"+M+"xf")):
            if xf.get("applyFill") not in ("1", "true"):
                continue
            idx = int(xf.get("fillId", "0"))
            require(0 <= idx < len(fills), "Bad fill index")
            pattern = fills[idx].find(M+"patternFill")
            if pattern is not None and pattern.get("patternType") == "solid":
                color = pattern.find(M+"fgColor")
                if color is not None and re.fullmatch("[a-fA-F0-9]{8}", color.get("rgb", "")):
                    result[i] = color.get("rgb").upper()
    return result


def _text(cell):
    if cell["cache"] is not None or cell["type"] in ("d", "e", "b"):
        return None
    if cell["type"] != "n" or cell["blank"]:
        return cell["value"]
    raw, fmt = cell["raw"], cell["number_format"]
    if fmt == "General":
        return raw
    if fmt and re.fullmatch(r"0(?:\.0{1,9})?", fmt):
        # Do not use a rounded display as an exact financial observation.
        places = len(fmt.partition(".")[2])
        shown = format(Decimal(raw), f".{places}f")
        if Decimal(shown) == Decimal(raw):
            return shown
    return None


def _worksheet(sheet, fills, lot):
    check_label(lot, sheet["name"])
    rows = defaultdict(dict)
    for address, cell in sheet["cells"].items():
        col, line = re.fullmatch(r"([A-Z]+)([0-9]+)", address).groups()
        rows[int(line)][col] = cell
    headers = []
    for n, row in sorted(rows.items()):
        labels = {col: _text(cell) for col, cell in row.items()}
        roles = _header(labels)
        if roles:
            headers.append((n, roles))
        else:
            # Include cover rows, preambles and side sheets. A lot label
            # may be printed in one cell with its code in the next.
            check_label(lot, " ".join(str(cell["value"]) for cell in row.values()
                                     if cell["value"] is not None))
    if not headers:
        return None
    require(len(headers) == 1 and not sheet["merges"] and sheet["state"] == "visible"
            and not any(r["hidden"] for r in sheet["rows"])
            and not any(c["hidden"] for c in sheet["columns"]), "Unsupported worksheet layout")
    start, roles = headers[0]
    header = {role: dict(text=_text(rows[start][col]), locator=rows[start][col]["evidence"])
              for col, role in roles.items()}
    data = []
    for n, row in sorted(rows.items()):
        if n <= start or all(c["blank"] for c in row.values()):
            continue
        require(all(col in roles or c["blank"] for col, c in row.items()), "Unmapped cell")
        values, cells, issues = {}, {}, []
        for col, role in roles.items():
            c = row.get(col)
            if not c:
                values[role] = None
                continue
            text = _text(c)
            if text is None and not c["blank"]:
                issues.append("unverified_"+role)
                text = None
            cells[role] = dict(locator=c["evidence"], raw=c["raw"], type=c["type"], value=c["value"],
                               formula=c["formula"], cache=c["cache"], blank=c["blank"],
                               number_format=c["number_format"], style=c["style"],
                               solid_argb=fills.get(c["style"]))
            values[role] = text
        require(all(v is None or len(v) <= 4096 for v in values.values()), "Oversized BOQ cell")
        data.append(dict(line=n, values=values, cells=cells, issues=issues))
    require(0 < len(data) <= 2048, "Empty or oversized table")
    require(all(c["blank"] or col in roles for col, c in rows[start].items()), "Unmapped heading")
    preamble = [c["evidence"] for n, row in rows.items() if n < start
                for c in row.values() if not c["blank"]]
    return dict(sheet=sheet["name"], header=header, rows=data, preamble=preamble)


def _workbook(panel, digest):
    fields(panel, "file manifest")
    book = workbook.inspect_sheets(panel)
    require(book["status"] == "inspected" and book["sha256"] == digest, "Workbook unavailable")
    fills = _fills(panel["file"], digest)
    selected, covers, other = [], [], []
    for sheet in book["sheets"]:
        info = _worksheet(sheet, fills, book["source"]["scope"]["lot"])
        if info is None:
            other.append(sheet["name"])
        elif "cover" in info["header"]:
            covers.append(info)
        else:
            selected.append(info)
    require(len(selected) == 1 and len(covers) <= 1, "Expected a single BOQ table")
    report = selected[0]
    if report["preamble"] or any(c["preamble"] for c in covers):
        book["warnings"].append("unparsed_preamble")
    report.update(cover_table=covers[0] if covers else None, other_sheets=other,
                  warnings=book["warnings"], source=book["source"])
    return report, book["source"]["scope"], panel


def _pdf(panel, digest):
    result = tables.build_table(panel)
    require(result["hash"] == digest and result["schema"] == "V2" and not result["audit"]
            and not result["unresolved"] and len(result["headers"]) == 1, "Unsupported PDF table")
    check_pdf(panel, result)
    header = result["headers"][0]
    columns = header["columns"]
    roles = _header({i: col["label"] for i, col in enumerate(columns)})
    require(roles and "cover" not in roles and all(c["parent"] is None for c in columns),
            "Ambiguous PDF header")
    rows = []
    for r in result["rows"]:
        cells = [result["cells"][i-1] for i in r["cells"]]
        require(not r["qualified"] and set(r["issues"]) <= {"duplicate_serial", "missing_serial"},
                "Qualified or unresolved PDF row")
        values = {role: r["values"][i] for i, role in roles.items()}
        require(all(v is None or len(v) <= 4096 for v in values.values()), "Oversized BOQ cell")
        evidence = {role: dict(locator=cells[i]["locator"], raw=cells[i]["text"],
                               blank=cells[i]["value"] is None) for i, role in roles.items()}
        rows.append(dict(page=r["page"], line=r["line"], values=values, cells=evidence, issues=[],
                         fragments=[[result["cells"][i-1]["locator"] for i in fragment["cells"]]
                                    for fragment in r["fragments"]]))
    require(rows, "Empty selection")
    headings = {role: dict(text=columns[i]["label"], locators=[
        result["cells"][o["leaves"][i]-1]["locator"] for o in header["occurrences"]])
        for i, role in roles.items()}
    report = dict(sheet=None, header=headings, rows=rows, cover_table=None,
                  selection=result["selection"], source=result["scope"], warnings=result["warnings"],
                  counts=result["counts"], titles=result["titles"])
    return report, result["scope"]["route"], panel["source"]


def read_source(file):
    fields(file, "sha256", "workbook pdf")
    require(("workbook" in file) != ("pdf" in file), "Expected one reviewed reader request")
    digest = file["sha256"]
    kind = "pdf" if "pdf" in file else "workbook"
    table, route, panel = (_pdf if kind == "pdf" else _workbook)(file[kind], digest)
    require(route["role"] == "boq" and route["access"] == "reviewed_copy", "Not a reviewed BOQ")
    check_attachment(panel, route)
    tree = lots.inspect(panel["manifest"]["checklist"]["invitation"], select=route["lot"])
    lot, = tree["lots"]
    scope = tree["parent"]["scope"]
    require(lot["status"] == "active" and lot["lot_id"] == route["lot_id"]
            and all(scope[k] == route[k] for k in ("source_key", "tender_id")), "Wrong lot")
    history = lots.history(tree, lot["id"])
    tenant = (table["source"]["identity"] if kind == "pdf" else table["source"])["tenant"]
    table.update(kind=kind, sha256=digest, scope=dict(scope, tenant=tenant), lot=lot["id"],
                 lot_id=lot["lot_id"], lot_label=lot["label"], lot_revision=history[-1]["revision_id"],
                 document_id=route["document_id"], document_revision=route["revision_id"])
    return table
