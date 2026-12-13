"""Draw fictional bid sheets, PDF tables and matching offline review evidence."""
from base64 import b64decode, b64encode
from decimal import Decimal
from hashlib import sha256
from io import BytesIO
from xml.sax.saxutils import escape
from zipfile import ZipFile

from identity.fixtures import delivery
from ingestion import replay
from ingestion.fixtures import example, joint
from ingestion.packages import SPREADSHEET
from inspection.fixtures import archive
from lots import scope
from manifest import discover
from manifest.fixtures import REF, review
from pdftext.fixtures import pdf
from tables.fixtures import grid
from transfers import binding
from workbook.fixtures import package, row, sheet


HEAD = ["Serial", "Code", "Description", "Unit", "Qty", "Bidder rate", "Amount"]
WIDE = "Provide and fit rebated hardwood doors including all brass fittings, hinges, stops and seals"


def _source(body, name, lot, reference, readers):
    saved, = joint([("BOQ", "boq", body, name, None)])
    transfer = saved["transfer"]
    locator = transfer["locator"]
    manifest = locator["manifest"]
    parent = manifest["invitation"]
    parent["delivery"] = delivery(title="Harbour lights", reference=reference)
    event, = parent["events"]
    event.update(scope=scope(parent["delivery"]), expected=["A", "B"],
                 add=[dict(label="Lot "+c, citation="Register entry "+c) for c in "AB"])
    event["evidence"]["sha256"] = sha256(b"Lot A\nLot B\n").hexdigest()
    for detail in (manifest["details"][0], locator["history"][0]["detail"]):
        detail["request"]["official_id"] = reference
        capture = detail["capture"]
        data = b64decode(capture["body_b64"]).decode()
        data = data.replace(REF, escape(reference)).replace("Group 1", "Lot "+lot)
        data = data.replace('lot="1"', f'lot="{lot}"').encode()
        capture["body_b64"] = b64encode(data).decode()
        if "sha256" in capture:
            capture["sha256"] = sha256(data).hexdigest()
    del manifest["reviews"]
    doc, = discover(manifest, select=lot)["documents"]
    manifest["reviews"] = [review(doc)]
    locator.update(lot=lot, document_id=doc["document_id"], revision_id=doc["revision_id"])
    transfer["grant"]["binding"] = transfer["steps"][0]["binding"] = binding(locator, 1)
    if "workbook" in readers:
        saved["declared_mime"] = SPREADSHEET + "sheet"
    panel = example(saved, readers=readers)
    if "pdf" in readers:
        panel["manifest"]["terminal"] = [
            dict(job_id=job["job_id"], outcome="done", at="2026-04-07T12:30:00Z",
                 citation="Synthetic table inspection clearance")
            for job in replay(panel)["jobs"] if job["reader"] == "review"]
    return panel


def _xml(values, n, yellow):
    def cell(col, value):
        attrs = f'r="{col}{n}"' + (' s="3"' if col == "F" and n == yellow else "")
        if value is None:
            return f"<c {attrs}/>"
        if isinstance(value, Decimal):
            return f'<c {attrs} s="4"><v>{value}</v></c>'
        if isinstance(value, int):
            return f"<c {attrs}><v>{value}</v></c>"
        return f'<c {attrs} t="inlineStr"><is><t>{escape(value)}</t></is></c>'
    return row(n, "".join(cell(chr(65+i), v) for i, v in enumerate(values)))


def book(lines, *, lot="A", reference=REF, cover=None, header=HEAD, start=1, name="BOQ",
         yellow=None, tail="", suffix="", preamble=(), filename="BOQ.xlsx"):
    """Construct an original worksheet, with an optional separate summary page."""
    sheets = []
    if cover is not None:
        summary = [["Package cover", "Qty", "Unit", "Amount", "Package"][:len(cover)], cover]
        sheets.append(("Sheet1", "visible", sheet("".join(_xml(r, n, None)
                                                          for n, r in enumerate(summary, 1)))))
    body = "".join(_xml(r, n, None) for n, r in enumerate(preamble, 1))
    body += "".join(_xml(r, n, yellow) for n, r in enumerate([header, *lines], start))
    sheets.append((name, "visible", sheet(body+tail, suffix=suffix)))
    blob = package(sheets)
    if yellow is not None or ' s="4"' in body:
        with ZipFile(BytesIO(blob)) as source:
            parts = [(s, source.read(s)) for s in source.namelist()]
        fills = (b'<fills count="2"><fill><patternFill patternType="none"/></fill>'
                 b'<fill><patternFill patternType="solid"><fgColor rgb="FFFFFF00"/>'
                 b'</patternFill></fill></fills><cellXfs')
        def styles(data):
            data = data.replace(b'<numFmts count="2">', b'<numFmts count="3">')
            data = data.replace(b'</numFmts>', b'<numFmt numFmtId="167" formatCode="0.000"/></numFmts>')
            data = data.replace(b'<cellXfs count="4"', b'<cellXfs count="5"')
            data = data.replace(b'</cellXfs>', b'<xf numFmtId="167"/></cellXfs>')
            return data.replace(b'<cellXfs', fills).replace(
                b'applyProtection="1"', b'applyProtection="1" fillId="1" applyFill="1"')
        blob = archive([(s, styles(data) if s == "xl/styles.xml" else data) for s, data in parts])
    return dict(sha256=sha256(blob).hexdigest(),
                workbook=_source(blob, filename, lot, reference, ["workbook"]))


def table(rows, *, lot="A", reference=REF, header=None, filename="BOQ.pdf", **options):
    head = header or ["Serial", "Description", "Unit", "Qty", "Rate", "Amount"]
    drawing = grid([head, *rows], **options)
    region = dict(page=1, box=drawing.pop("box"))
    blob = pdf([drawing])
    source = _source(blob, filename, lot, reference, ["pdf", "review"])
    digest = sha256(blob).hexdigest()
    return dict(sha256=digest, pdf=dict(source=source, hash=digest, regions=[region]))


def edition(*files, revision="A", complete=True):
    return dict(revision=revision, complete=complete, files=list(files),
                citation="Illustrative issue register, entry "+revision)


def schedule(*editions, effective=None):
    return dict(editions=list(editions), effective_revision=effective or editions[-1]["revision"])


def line(serial="1", code="T/3", desc="Stone facing", unit="m²", qty=2, rate=8, amount=None):
    return [serial, code, desc, unit, qty, rate, amount]


def fixture(n):
    def single(*rows, **options):
        return schedule(edition(book(rows, **options)))

    def pair(old, new):
        return schedule(edition(book(old)), edition(book(new), revision="B"))

    if n == 1:
        return single(line(), name="Schedule-B", cover=["Resurfacing", 1, "Job", 16])
    if n == 2:
        return single([None, None, "Section 3 Earthwork"], line("11"))
    if n == 3:
        return single(line("04(a)"))
    if n == 4:
        return single(line(code="SOR 2022 R/71"))
    if n == 5:
        return schedule(edition(table([["02", "Dress rubble\nto template", "m", "2", "9", "18"]])))
    if n == 6:
        return single(line(unit="cum", qty=15))
    if n == 7:
        return single(line(unit="sq.m"), line("2", code="T/4", unit="m²"))
    if n == 8:
        return single(line(qty=Decimal("1.25")))
    if n == 9:
        return single(line(qty=4, rate=31), yellow=12, start=11)
    if n == 10:
        return single(line(qty=7, rate=None))
    if n == 11:
        return single(["3", None, "Provisional sum", None, None, None, "₹5000"])
    if n == 12:
        return single(line()+["Note 7"], [None, None, "Note 7 GST excluded"], header=HEAD+["GST"])
    if n == 13:
        return schedule(edition(book([line("1")]), book([line("1", desc="Drainage")], lot="B")))
    if n == 14:
        return single(line("5A"), line("5B", "T/5", "Alternate stone")+["5A"],
                      header=HEAD+["Alternative to"])
    if n == 15:
        return single([None, None, "Section 5"], line("5.2"))
    if n == 16:
        return single(line(), [None, None, "Subtotal", None, None, None, 16])
    if n == 17:
        return single(line("07"), line("07", "G/2", "Floor grout"))
    if n == 18:
        return pair([line("5", qty=12)], [line("5", qty=14)])
    if n == 19:
        return pair([line("4")], [line("6")])
    if n == 20:
        keep = line("P18", "L/8", "Paint")
        return pair([keep], [line("P19", "L/9", "Deck"), keep])
    if n == 21:
        keep = line("P5", "B/8", "Kerbs")
        return pair([line("P4"), keep], [keep])
    if n == 22:
        return single(line(unit="cartload")+["tonnes"], header=HEAD+["Convert to"])
    if n == 23:
        return single(["R/8", 47, "Gravel", "cum", 3, "Q17", 141], start=8,
                      header=["Code", "Rate", "Description", "Unit", "Qty", "Serial", "Amount"])
    if n == 24:
        return single(line(qty=3, rate=None))
    if n == 25:
        return single(line(desc=WIDE, qty="21.750", unit="sq.m"))
    if n == 26:
        return schedule(edition(book([line(rate=11)])), edition(book([line(rate=15)]), revision="B"),
                        effective="A")
    raise ValueError("Invalid BOQ example")
