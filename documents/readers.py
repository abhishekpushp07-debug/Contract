"""Read small, reviewed local copies. Unsupported layouts yield no partial evidence."""
from io import BytesIO
import re
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZipFile, ZIP_DEFLATED, ZIP_STORED
import zlib

from policy.model import require

NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG = "{http://schemas.openxmlformats.org/package/2006/relationships}"


def _pdf(body):
    # Narrow flat page tree with one unfiltered literal text stream per page.
    # Never search for headings in metadata, unused objects or compressed data.
    require(body.rstrip().endswith(b"%%EOF") and b"/Encrypt" not in body
            and body.count(b"startxref") == 1, "Unsupported PDF")
    require(re.match(rb"%PDF-1\.[0-7]\n", body), "Unexpected version")
    objects, offsets = {}, {}
    for match in re.finditer(rb"(?m)^([1-9][0-9]{0,4}) 0 obj\n", body):
        number = match[1]
        end = body.find(b"\nendobj\n", match.end())
        require(end >= 0 and number not in objects and len(objects) < 300
                and body.find(b" 0 obj\n", match.end(), end) < 0, "Invalid PDF object")
        objects[number] = body[match.end():end]
        offsets[number] = match.start()
    require(len(objects) == body.count(b"endobj"), "Unexpected PDF object")
    xref = body.rfind(b"\nxref\n") + 1
    trailer = re.fullmatch(
        rb"xref\n0 (\d+)\n0000000000 65535 f \n((?:\d{10} 00000 n \n)+)"
        rb"trailer\n<< /Size (\d+) /Root (\d+) 0 R >>\nstartxref\n(\d+)\n%%EOF\s*", body[xref:])
    require(trailer and int(trailer[1]) == int(trailer[3]) == len(objects) + 1
            and int(trailer[5]) == xref, "Invalid PDF index")
    active = trailer[2].splitlines()
    require(len(active) == len(objects)
            and all(offsets[str(i).encode()] == int(row[:10]) for i, row in enumerate(active, 1)),
            "Invalid PDF offset")
    catalog = re.fullmatch(rb"<< /Type /Catalog /Pages (\d+) 0 R >>", objects[trailer[4]])
    require(catalog, "Unsupported catalog")
    pages = re.fullmatch(rb"<< /Type /Pages /Count (\d{1,3}) /Kids \[([\d R]{1,1280})\] >>",
                         objects[catalog[1]])
    require(pages, "Unsupported page tree")
    ids = re.findall(rb"(\d{1,5}) 0 R", pages[2])
    require(0 < len(ids) == len(set(ids)) == int(pages[1]) <= 128
            and b" ".join(i + b" 0 R" for i in ids) == pages[2], "Invalid page count")
    result, used = [], set()
    for i in ids:
        page = re.fullmatch(
            rb"<< /Type /Page /Parent (\d+) 0 R /MediaBox \[0 0 \d+ \d+\] "
            rb"/Resources << /Font << /F1 (\d+) 0 R >> >> /Contents (\d+) 0 R >>", objects[i])
        require(page and page[1] == catalog[1]
                and re.fullmatch(rb"<< /Type /Font /Subtype /Type1 /BaseFont /(?:Helvetica|Courier|Times-Roman) >>",
                                 objects[page[2]]), "Unsupported PDF page")
        require(page[3] not in used, "Repeated content stream")
        used.add(page[3])
        stream = re.fullmatch(rb"<< /Length (\d+) >>\nstream\n(.*\n)endstream", objects[page[3]], re.S)
        require(stream and len(stream[2]) == int(stream[1]), "Invalid PDF stream")
        require(stream[2].count(b"\n") <= 4098, "Too many lines")
        lines = stream[2].split(b"\n")
        require(re.fullmatch(rb"BT /F1 [1-9]\d? Tf \d+ \d+ Td [1-9]\d? TL", lines[0])
                and lines[-2:] == [b"ET", b""], "Unsupported text layout")
        text = []
        for line in lines[1:-2]:
            shown = re.fullmatch(rb"\(([^()\\]*)\) Tj T\*", line)
            require(shown, "Unsupported text operation")
            text.append(shown[1].decode("ascii"))
        result.append(text)
    return result


def _xml(book, member):
    data = book.read(member)
    # Only UTF-8 documents without DTDs or custom entities.
    require(b"\0" not in data and b"<!" not in data, "Unsupported XML")
    return ET.fromstring(data.decode("utf-8"))


def _worksheet(root):
    require(root.tag == NS + "worksheet" and len(root) == 1 and root[0].tag == NS + "sheetData"
            and len(root[0]) <= 1024, "Expected a simple visible table")
    rows = []
    for i, row in enumerate(root[0], 1):
        require(row.tag == NS + "row" and row.attrib == {"r": str(i)}
                and 0 < len(row) <= 26, "Expected contiguous rows")
        values = []
        for j, cell in enumerate(row):
            require(cell.tag == NS + "c" and cell.get("r") == f"{chr(65+j)}{i}" and len(cell) == 1,
                    "Expected contiguous cells")
            if cell.get("t") == "inlineStr":
                require(cell[0].tag == NS+"is" and len(cell[0]) == 1
                        and cell[0][0].tag == NS+"t" and not len(cell[0][0]), "Expected literal")
                value = cell[0][0].text or ""
            else:
                require(cell.get("t", "n") == "n" and cell[0].tag == NS+"v"
                        and not len(cell[0]) and re.fullmatch(r"-?[0-9]+(?:\.[0-9]+)?", cell[0].text or ""),
                        "Expected numeric cell")
                value = cell[0].text
            require(value.isprintable() and len(value) <= 512, "Invalid cell")
            values.append(value)
        rows.append(values)
    return rows


def _workbook(body):
    # Read only named parts in memory. No disk extraction or relationship traversal.
    with ZipFile(BytesIO(body)) as book:
        members = book.infolist()
        names = {m.filename for m in members}
        require(len(names) == len(members) <= 20 and sum(m.file_size for m in members) <= 1048576
                and all(m.compress_type in (ZIP_STORED, ZIP_DEFLATED) and not m.flag_bits & 1
                        and m.orig_filename == m.filename and m.file_size <= 524288 for m in members),
                "Unsupported archive")
        root = _xml(book, "xl/workbook.xml")
        rels = _xml(book, "xl/_rels/workbook.xml.rels")
        require(root.tag == NS+"workbook" and len(root) == 1 and root[0].tag == NS+"sheets"
                and rels.tag == PKG+"Relationships" and 0 < len(root[0]) == len(rels) <= 16,
                "Unsupported workbook")
        paths = {}
        for rel in rels:
            part = rel.attrib["Target"]
            rid = rel.attrib["Id"]
            require(rel.tag == PKG+"Relationship" and rel.get("Type") == REL+"/worksheet"
                    and rel.get("TargetMode", "Internal") == "Internal" and rid not in paths
                    and re.fullmatch(r"worksheets/sheet[1-9][0-9]*\.xml", part)
                    and part not in paths.values(), "Unsupported relationship")
            paths[rid] = part
        expected = {"[Content_Types].xml", "_rels/.rels", "xl/workbook.xml",
                    "xl/_rels/workbook.xml.rels"} | {"xl/" + p for p in paths.values()}
        require(names == expected, "Unexpected workbook members")
        types = _xml(book, "[Content_Types].xml")
        ctype = "{http://schemas.openxmlformats.org/package/2006/content-types}"
        mime = "application/vnd.openxmlformats-officedocument.spreadsheetml."
        overrides = types.findall(ctype+"Override")
        required = {"/xl/workbook.xml": mime+"sheet.main+xml"}
        required.update({"/xl/"+p: mime+"worksheet+xml" for p in paths.values()})
        require(types.tag == ctype+"Types" and len(overrides) == len(required)
                and {e.get("PartName"): e.get("ContentType") for e in overrides} == required,
                "Unexpected workbook type")
        targets = _xml(book, "_rels/.rels")
        require(targets.tag == PKG+"Relationships" and len(targets) == 1
                and targets[0].tag == PKG+"Relationship" and targets[0].get("Type") == REL+"/officeDocument"
                and targets[0].get("Target") == "xl/workbook.xml"
                and targets[0].get("TargetMode", "Internal") == "Internal", "Invalid workbook target")
        sheets = {}
        ids = set()
        for sheet in root[0]:
            name = sheet.attrib["name"]
            sid = sheet.attrib["sheetId"]
            require(sheet.tag == NS+"sheet" and sheet.get("state", "visible") == "visible"
                    and name.strip() and name.isprintable() and len(name) <= 31
                    and name.casefold() not in {n.casefold() for n in sheets}
                    and sid not in ids and re.fullmatch("[1-9][0-9]*", sid), "Ambiguous sheet")
            ids.add(sid)
            path = "xl/" + paths.pop(sheet.attrib["{"+REL+"}id"])
            sheets[name] = _worksheet(_xml(book, path))
        return sheets


def read(body):
    """Return a format and ordered pages or sheets. Fail closed across the whole file."""
    try:
        if body.startswith(b"PK\x03\x04"):
            return "xlsx", _workbook(body)
        if body.startswith(b"%PDF-"):
            kind, pages = "pdf", _pdf(body)
        else:
            kind = "text"
            require(body.count(b"\f") < 128 and body.count(b"\n") < 4096, "Too many lines")
            pages = [page.split("\n") for page in body.decode("utf-8-sig").replace("\r\n", "\n").split("\f")]
        require(0 < len(pages) <= 128 and sum(map(len, pages)) <= 4096
                and all(len(line) <= 1024 and line.isprintable() for p in pages for line in p),
                "Unsupported text")
        return kind, pages
    except (ValueError, KeyError, BadZipFile, ET.ParseError, EOFError, NotImplementedError,
            zlib.error, OSError, OverflowError):
        return "unreadable", None
