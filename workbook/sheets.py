"""Sparse worksheet walk over a verified member. Release each row on its end tag."""
from io import StringIO
import re
from xml.etree import ElementTree as ET

from ingestion.packages import OFFICE
from inspection.workbook import _MAIN as M
from policy.model import require
from .cells import RID, address, bounds, cell, flag, integer

BATCH = 200


class Limits:
    """Whole snapshot limits, including repeated references to a single long string."""

    def __init__(self):
        self.nodes = 120_000
        self.rows = 20_000
        self.cells = 20_000
        self.text = 4 * 1024 * 1024

    def charge_text(self, text):
        if isinstance(text, str):
            self.text -= len(text.encode())
            require(self.text >= 0, "Expanded text limit")


def _events(data, limits):
    # The metadata parser has a smaller document cap. For worksheet XML use
    # the same passive UTF-8 restriction and limit structural expansion here.
    xml = data.decode("utf-8-sig")
    declaration = re.match(r"^<\?xml\s+([^?]*)\?>", xml)
    if declaration and "encoding" in declaration[1]:
        require(re.search(r"""encoding\s*=\s*["']utf-?8["']""", declaration[1], re.I),
                "Unsupported worksheet encoding")
    require("<!" not in xml and "\0" not in xml
            and "<?" not in xml[declaration.end() if declaration else 0:]
            and xml.count("<") <= 240_000 and xml.count("=") <= 240_000,
            "Unsupported worksheet markup")
    for segment in re.finditer("[^<]+", xml):
        require(segment.end() - segment.start() <= 1024, "Oversized XML segment")
    stack = []
    try:
        for event, node in ET.iterparse(StringIO(xml), events=("start", "end")):
            if event == "start":
                limits.nodes -= 1
                require(limits.nodes >= 0 and len(stack) < 32 and len(node.attrib) <= 64,
                        "Worksheet structure limit")
                if not stack:
                    require(node.tag == M + "worksheet", "Invalid worksheet")
                else:
                    require(node.tag != M + "worksheet", "Nested worksheet")
                stack.append(node)
            else:
                stack.pop()
                parent = stack[-1] if stack else None
                yield node, parent
                # Children of rows, filters and rich text stay until the parent is read.
                if parent is not None and (node.tag == M + "row" or len(stack) == 1):
                    parent.remove(node)
                    node.clear()
    except ET.ParseError:
        raise ValueError("Invalid worksheet XML") from None


def _link(item, relations, limits):
    ref = item.get("ref")
    bounds(ref)
    link = item.get(RID)
    location = item.get("location")
    result = dict(ref=ref, location=location, relationship=link, retrieved=False)
    if link is not None:
        relation = relations.get(link)
        require(relation is not None and relation.get("Type") == OFFICE + "/hyperlink",
                "Broken hyperlink")
        target = relation.get("Target")
        limits.charge_text(target)
        result.update(target=target, external=relation.get("TargetMode") == "External")
    else:
        require(location, "Missing hyperlink location")
    return result


def worksheet(data, relations, info, formats, strings, epoch, limits, warnings):
    cells, rows, pending, checkpoints = {}, [], [], []
    columns, merges, hyperlinks = [], [], []
    previous, active, filter_ref = 0, False, None
    dimension, protected = None, False
    seen = set()

    def commit():
        for row, values in pending:
            rows.append(row)
            cells.update(values)
        if len(pending) == BATCH:
            checkpoints.append(dict(rows=len(rows), cells=len(cells), last_row=rows[-1]["row"]))
        pending.clear()

    for item, parent in _events(data, limits):
        tag = item.tag
        if parent is None:
            continue
        if parent.tag == M + "sheetData":
            require(tag == M + "row", "Unsupported sheet data")
        if tag == M + "c":
            require(parent.tag == M + "row", "Orphaned cell")
        if tag == M + "row":
            require(parent.tag == M + "sheetData", "Orphaned row")
            limits.rows -= 1
            require(limits.rows >= 0, "Row limit")
            index = integer(item.get("r"), 1048576, previous + 1)
            previous = index
            values, last = {}, 0
            for node in item:
                require(node.tag == M + "c", "Unsupported row data")
                limits.cells -= 1
                require(limits.cells >= 0, "Cell limit")
                ref = node.get("r")
                col, y = address(ref)
                require(y == index and col > last, "Ambiguous cell coordinate")
                last = col
                value = cell(node, formats, strings, epoch, warnings)
                for key in ("value", "number_format", "formula", "escaped_text"):
                    limits.charge_text(value.get(key))
                value.update(evidence=dict(sha256=info["sha256"], sheet=info["name"],
                                           part=info["part"], cell=ref))
                values[ref] = value
            pending.append((dict(row=index, hidden=flag(item, "hidden")), values))
            if len(pending) == BATCH:
                commit()
            continue
        if parent.tag != M + "worksheet":
            require(tag != M + "sheetData", "Nested worksheet data")
            continue
        if tag in {M + t for t in ("sheetData", "sheetPr", "dimension", "sheetProtection",
                                   "autoFilter", "mergeCells", "hyperlinks")}:
            require(tag not in seen, "Duplicate worksheet section")
            seen.add(tag)
        if tag == M + "dimension":
            dimension = item.get("ref")
            bounds(dimension)
        elif tag == M + "sheetProtection":
            protected = flag(item, "sheet")
        elif tag == M + "sheetPr":
            active = flag(item, "filterMode")
        elif tag == M + "autoFilter":
            filter_ref = item.get("ref")
            bounds(filter_ref)
            active |= bool(item.findall(M + "filterColumn"))
        elif tag == M + "cols":
            for col in item:
                require(col.tag == M + "col", "Invalid column metadata")
                start = integer(col.get("min"), 16384, 1)
                end = integer(col.get("max"), 16384, start)
                columns.append(dict(min=start, max=end, hidden=flag(col, "hidden")))
        elif tag == M + "mergeCells":
            for merge in item:
                ref = merge.get("ref")
                require(merge.tag == M + "mergeCell", "Invalid merge")
                bounds(ref)
                merges.append(ref)
        elif tag == M + "hyperlinks":
            for link in item:
                require(link.tag == M + "hyperlink", "Invalid hyperlink")
                hyperlinks.append(_link(link, relations, limits))
    require(M + "sheetData" in seen, "Missing sheet data")
    commit()
    first, last = (bounds(filter_ref)[1::2] if filter_ref else (0, 0))
    for row in rows:
        row["hidden_in_active_filter"] = active and row["hidden"] and first < row["row"] <= last
    return dict(**info, dimension=dimension, columns=columns, merges=merges,
                hyperlinks=hyperlinks, protected=protected, filter_active=active,
                filter_range=filter_ref, rows=rows, cells=cells,
                stream=dict(mode="sparse", rows=len(rows), cells=len(cells), batch_size=BATCH,
                            checkpoints=checkpoints, tail_rows=len(rows) % BATCH, complete=True))
