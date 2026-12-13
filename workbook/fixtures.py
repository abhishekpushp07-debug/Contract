"""Small synthetic spreadsheets. All content is inert and all reviews are fictional."""
from struct import pack
from xml.sax.saxutils import quoteattr

from ingestion.fixtures import _compound, example, joint
from ingestion.packages import OFFICE, PACKAGE, SPREADSHEET, TYPES
from inspection.fixtures import archive
from inspection.workbook import _MAIN

NS = f'xmlns="{_MAIN[1:-1]}" xmlns:r="{OFFICE}"'
STYLES = (f'<styleSheet {NS}><numFmts count="2"><numFmt numFmtId="165" formatCode="0.0%"/>'
          '<numFmt numFmtId="166" formatCode="yyyy-mm-dd"/></numFmts><cellXfs count="4"><xf numFmtId="0"/><xf numFmtId="165"/>'
          '<xf numFmtId="166"/><xf numFmtId="0" applyProtection="1"><protection locked="0"/>'
          '</xf></cellXfs></styleSheet>')


def _legacy():
    # A regular CFB Workbook stream with BIFF8 globals and a Finance worksheet.
    data = bytearray(_compound(True))

    def record(tag, payload=b""):
        return pack("<HH", tag, len(payload)) + payload

    def bof(kind):
        return record(0x0809, pack("<HHHHII", 0x0600, kind, 3515, 1996, 0, 6))

    globals_ = bof(5) + record(0x0042, pack("<H", 1200))
    name = b"Finance"
    offset = len(globals_) + 12 + len(name) + 4
    globals_ += record(0x0085, pack("<IBBBB", offset, 0, 0, len(name), 0) + name) + record(10)
    stream = globals_ + bof(16) + record(0x0203, pack("<HHHd", 1, 1, 0, 42.5)) + record(10)
    data[1536:1536+len(stream)] = stream
    return bytes(data)


def sheet(rows, prefix="", suffix=""):
    return f'<worksheet {NS}>{prefix}<sheetData>{rows}</sheetData>{suffix}</worksheet>'


def row(index, content, attributes=""):
    return f'<row r="{index}"{attributes}>{content}</row>'


def num(ref, value, style=0):
    return f'<c r="{ref}" s="{style}"><v>{value}</v></c>'


def _relations(items):
    return f'<Relationships xmlns="{PACKAGE[1:-1]}">{items}</Relationships>'


def _link(rid, kind, target, mode="Internal"):
    return (f'<Relationship Id="{rid}" Type="{OFFICE}/{kind}" Target={quoteattr(target)} '
            f'TargetMode="{mode}"/>')


def package(sheets, *, epoch=False, names="", formula_mode="auto", strings="", macro=False,
            embedding=False, external=False, hyperlink=False, absolute=False):
    """Create deterministic OOXML bytes for the examples and parser tests."""
    parts = {"_rels/.rels": _relations(_link("rId1", "officeDocument", "xl/workbook.xml")),
             "xl/styles.xml": STYLES}
    types = {"xl/workbook.xml": ("application/vnd.ms-excel.sheet.macroEnabled.main+xml"
                                 if macro else SPREADSHEET + "sheet.main+xml"),
             "xl/styles.xml": SPREADSHEET + "styles+xml"}
    rels = _link("style", "styles", "styles.xml")
    book = f'<workbook {NS}><workbookPr date1904="{int(epoch)}"/><sheets>'
    for i, (name, state, contents) in enumerate(sheets, 1):
        path = f"worksheets/sheet{i}.xml"
        parts["xl/" + path] = contents
        types["xl/" + path] = SPREADSHEET + "worksheet+xml"
        rels += _link(f"s{i}", "worksheet", "/xl/" + path if absolute else path)
        book += f'<sheet name={quoteattr(name)} sheetId="{i}" state="{state}" r:id="s{i}"/>'
    book += "</sheets>"
    if external:
        book += '<externalReferences><externalReference r:id="ext"/></externalReferences>'
        rels += _link("ext", "externalLink", "externalLinks/externalLink1.xml")
        parts["xl/externalLinks/externalLink1.xml"] = (
            f'<externalLink {NS}><externalBook r:id="rates"/></externalLink>')
        types["xl/externalLinks/externalLink1.xml"] = SPREADSHEET + "externalLink+xml"
        parts["xl/externalLinks/_rels/externalLink1.xml.rels"] = _relations(
            _link("rates", "externalLinkPath", "https://foreign.example/Rates.xlsx", "External"))
    if names:
        book += f'<definedNames>{names}</definedNames>'
    parts["xl/workbook.xml"] = book + f'<calcPr calcId="1" calcMode="{formula_mode}"/></workbook>'
    if strings:
        rels += _link("strings", "sharedStrings", "sharedStrings.xml")
        types["xl/sharedStrings.xml"] = SPREADSHEET + "sharedStrings+xml"
        parts["xl/sharedStrings.xml"] = f'<sst {NS}>{strings}</sst>'
    if macro:
        rels += ('<Relationship Id="macro" Target="vbaProject.bin" '
                 'Type="http://schemas.microsoft.com/office/2006/relationships/vbaProject"/>')
        types["xl/vbaProject.bin"] = "application/vnd.ms-office.vbaProject"
        parts["xl/vbaProject.bin"] = b"Synthetic inert project marker"
    if embedding:
        types["xl/embeddings/sample.bin"] = "application/octet-stream"
        parts["xl/embeddings/sample.bin"] = b"Embedded price note"
    if hyperlink:
        parts["xl/worksheets/_rels/sheet1.xml.rels"] = _relations(
            _link("procure", "hyperlink", "https://procurement.example/notice", "External"))
    parts["xl/_rels/workbook.xml.rels"] = _relations(rels)
    overrides = "".join(f'<Override PartName="/{path}" ContentType="{mime}"/>'
                        for path, mime in sorted(types.items()))
    parts["[Content_Types].xml"] = (
        f'<Types xmlns="{TYPES[1:-1]}"><Default Extension="rels" '
        'ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        f'<Default Extension="xml" ContentType="application/xml"/>{overrides}</Types>')
    return archive([(path, item.encode() if isinstance(item, str) else item)
                    for path, item in sorted(parts.items())])


def reviewed(data, name="BOQ.xlsx", reader="workbook"):
    panel, = joint([("BOQ", "boq", data, name, None)])
    if reader == "workbook":
        panel["declared_mime"] = ("application/vnd.ms-excel.sheet.macroEnabled.12"
                                  if name.endswith(".xlsm") else SPREADSHEET + "sheet")
    return example(panel, readers=[reader])


def _one(rows, *, prefix="", suffix="", **kwargs):
    return reviewed(package([("BOQ", "visible", sheet(rows, prefix, suffix))], **kwargs),
                    "BOQ.xlsm" if kwargs.get("macro") else "BOQ.xlsx")


def fixture(n):
    if type(n) is not int or not 1 <= n <= 26:
        raise ValueError("Unknown workbook case")
    basic = row(1, num("A1", 6))
    if n in (1, 20):
        return reviewed(_legacy(), "Finance.xlsx" if n == 1 else "Finance.xls", "legacy_workbook")
    if n == 2:
        return reviewed(package([("Notice", "visible", sheet(basic)), ("BOQ", "visible", sheet("")),
                                 ("Costs", "hidden", sheet(basic))]))
    if n == 3:
        return reviewed(package([("Cover", "visible", sheet("")), ("BOQ", "veryHidden", sheet(basic))],
                                absolute=True))
    if n == 4:
        strings = "".join(f'<si><t>{v}</t></si>' for v in ("Unit", "Rate", "ID", "Item"))
        strings += '<si><r><t xml:space="preserve">Steel </t></r><r><t>&amp; bolts</t></r></si>'
        return _one(row(2, '<c r="C2" t="s"><v>4</v></c>') +
                    row(3, '<c r="C3" t="s"><v>4</v></c>'), strings=strings)
    if n == 5:
        return _one(row(3, num("E3", ".075", 1)))
    if n == 6:
        return _one("".join(row(i, num(f"A{i}", i)) for i in range(2, 5))
                    + row(5, '<c r="A5"><f>SUM(A2:A4)</f><v>9</v></c>'))
    if n in (7, 8, 21):
        cache = "" if n == 8 else "<v>15.50</v>"
        return _one(row(2, num("A2", 8) + f'<c r="B2"><f>A2*2</f>{cache}</c>'),
                    formula_mode="manual" if n == 21 else "auto")
    if n == 9:
        serial = row(1, num("A1", 1, 2))
        return dict(before=_one(serial), after=_one(serial, epoch=True))
    if n == 10:
        return _one(row(2, '<c r="B2" t="inlineStr"><is><t>Heading</t></is></c>'),
                    suffix='<mergeCells count="1"><mergeCell ref="B2:D2"/></mergeCells>')
    if n == 11:
        return _one("".join(row(i, num(f"D{i}", i)) for i in range(3, 8)),
                    names='<definedName name="TenderRates">BOQ!$D$3:$D$7</definedName>')
    if n == 12:
        return _one(row(4, '<c r="H4" t="inlineStr"><is><t>Tax basis</t></is></c>'),
                    prefix='<cols><col min="8" max="8" hidden="1"/></cols>')
    if n == 13:
        return _one(row(6, '<c r="A6" t="inlineStr"><is><t>Class</t></is></c>') +
                    row(7, num("A7", 3), ' hidden="1"') + row(8, num("A8", 2)),
                    prefix='<sheetPr filterMode="1"/>',
                    suffix='<autoFilter ref="A6:A8"><filterColumn colId="0"><filters>'
                           '<filter val="2"/></filters></filterColumn></autoFilter>')
    if n == 14:
        return _one(row(4, '<c r="G4"/>') + row(5, num("G5", 0)))
    if n == 15:
        return _one(row(2, num("A2", 25, 3) + '<c r="B2"><f>A2*2</f></c>'),
                    suffix='<sheetProtection sheet="1"/>')
    if n == 16:
        return _one(row(5, '<c r="A5"><f>[1]Prices!B2</f></c>'), external=True)
    if n == 17:
        return _one(basic, embedding=True)
    if n == 18:
        return _one(basic, macro=True)
    if n == 19:
        return _one(basic + row(100000, num("F100000", 11)))
    if n == 22:
        return _one(row(7, '<c r="C7" t="inlineStr"><is><t>Procurement</t></is></c>'),
                    suffix='<hyperlinks><hyperlink ref="C7" r:id="procure"/></hyperlinks>', hyperlink=True)
    if n == 23:
        return _one(basic, prefix='<dimension ref="A1:XFD1048576"/>')
    if n == 24:
        return _one("".join(row(i, num(f"A{i}", i)) for i in range(1, 418)))
    if n == 25:
        return dict(before=_one(basic + row(8, num("D8", "42.50"))),
                    after=_one(basic + row(8, num("D8", "44.00"))))
    return reviewed(package([("Summary", "visible", sheet(row(3, '<c r="A3"><f>Costs!G15</f></c>'))),
                             ("Costs", "visible", sheet(row(15, num("G15", "38.25"))))]))
