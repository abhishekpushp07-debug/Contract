"""Small deterministic document examples. No publisher data or executable content."""
from base64 import b64decode
from io import BytesIO
import struct
from xml.sax.saxutils import quoteattr
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile, ZipInfo

from transfers.fixtures import add, panel as saved_transfer, response


def panel(body, name, **options):
    suffix, mime = ("zip", "application/zip") if body.startswith(b"PK\x03\x04") else (
        ("pdf", "application/pdf") if body.startswith(b"%PDF-") and body.endswith(b"%%EOF")
        else ("bin", "application/octet-stream"))
    saved = saved_transfer(suffix)
    add(saved, response(body, mime=mime))
    return dict(transfer=saved, name=name, **options)


def archive(entries, *, compress=False):
    data = BytesIO()
    with ZipFile(data, "w") as output:
        for name, payload in entries:
            entry = ZipInfo(name, date_time=(2025, 4, 5, 10, 0, 0))
            entry.create_system = 3
            output.writestr(entry, payload, compress_type=ZIP_DEFLATED if compress else ZIP_STORED)
    return data.getvalue()


def _stream(data, properties=b""):
    return (b"<< " + properties + b" /Length %d >>\nstream\n" % len(data) + data
            + b"\nendstream")


def pdf(count=1, *, width=612, scan_first=False, encrypted=False):
    if not 1 <= count <= 256 or encrypted and count != 1:
        raise ValueError("Unsupported synthetic page count")
    pages = [3 + i*2 for i in range(count)]
    kids = b" ".join(b"%d 0 R" % n for n in pages)
    blocks = [b"<< /Type /Catalog /Pages 2 0 R >>",
              b"<< /Type /Pages /Count %d /Kids [" % count + kids + b"] >>"]
    for i, page in enumerate(pages):
        info = b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %d 792]" % width
        if encrypted:
            # One valid, blank protected page. No cleartext content stream.
            blocks.append(info + b" /Resources << >> >>")
            break
        if i == 0 and scan_first:
            resource = b"/XObject << /Scan %d 0 R >>" % (pages[-1]+3)
            data = b"q 600 0 0 780 0 0 cm /Scan Do Q"
        else:
            resource = b"/Font << /F1 %d 0 R >>" % (pages[-1]+2)
            data = b"BT /F1 10 Tf 10 700 Td (Schedule %d) Tj ET" % (i+1)
        blocks += [info + b" /Resources << " + resource + b" >> /Contents %d 0 R >>" % (page+1),
                   _stream(data)]
    extra = b""
    if encrypted:
        # Fixed Standard security dictionary and file ID for the synthetic blank page.
        blocks.append(b"<< /Filter /Standard /V 1 /R 2 /P -4 "
                      b"/O <eed0b9ddd02879a2afa5a6ee69366d9a058cf3264ae1c9bbcaac176132105a86> "
                      b"/U <fe9f4e73189cd2a0fdc9889ac7819debc4ee82ec82860eeeaf1a8a0c5f9a71d6> >>")
        identifier = b"<303e7241443b5dfd3e1c4118a7e4441a>"
        extra = b" /Encrypt 4 0 R /ID [" + identifier * 2 + b"]"
    else:
        blocks.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
        if scan_first:
            blocks.append(_stream(b"\x80", b"/Type /XObject /Subtype /Image /Width 1 /Height 1 "
                                  b"/ColorSpace /DeviceGray /BitsPerComponent 8"))
    output = bytearray(b"%PDF-1.4\n%\xe4\xf3\xef\xd2\n")
    table = bytearray(b"0000000000 65535 f \n")
    for number, block in enumerate(blocks, 1):
        table.extend(b"%010d 00000 n \n" % len(output))
        output.extend(b"%d 0 obj\n" % number + block + b"\nendobj\n")
    offset, size = len(output), len(blocks)+1
    output.extend(b"xref\n0 %d\n" % size + table)
    output.extend(b"trailer\n<< /Size %d /Root 1 0 R" % size + extra + b" >>\n")
    return bytes(output) + b"startxref\n%d\n%%%%EOF" % offset


def workbook(names=("Finance",), *, formula=False, external=False, macro=False):
    schemas = "http://schemas.openxmlformats.org/"
    rels = schemas + "officeDocument/2006/relationships"
    sheets = schemas + "spreadsheetml/2006/main"
    pack = schemas + "package/2006/"
    relationships = f'<Relationships xmlns="{pack}relationships">'
    types = (f'<Types xmlns="{pack}content-types">'
             '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
             '<Default Extension="xml" ContentType="application/xml"/>')
    standard = "application/vnd.openxmlformats-officedocument.spreadsheetml."
    book_type = "application/vnd.ms-excel.sheet.macroEnabled.main+xml" if macro else standard + "sheet.main+xml"
    types += f'<Override PartName="/xl/workbook.xml" ContentType="{book_type}"/>'
    root = relationships + (f'<Relationship Id="rId1" Type="{rels}/officeDocument" '
                            'Target="xl/workbook.xml"/></Relationships>')
    book = f'<workbook xmlns="{sheets}" xmlns:r="{rels}"><sheets>'
    entries = [("_rels/.rels", root.encode())]
    for n, name in enumerate(names, 1):
        book += f'<sheet name={quoteattr(name)} sheetId="{n}" r:id="rId{n}"/>'
        path = f"worksheets/sheet{n}.xml"
        types += f'<Override PartName="/xl/{path}" ContentType="{standard}worksheet+xml"/>'
        relationships += f'<Relationship Id="rId{n}" Type="{rels}/worksheet" Target="{path}"/>'
        content = '<c r="A1"><v>3</v></c>'
        if formula:
            content += '<c r="B1"><f>A1+1</f><v>4</v></c>'
        rows = f'<worksheet xmlns="{sheets}"><sheetData><row r="1">{content}</row></sheetData></worksheet>'
        entries.append(("xl/"+path, rows.encode()))
    if external:
        connection = (f'<connections xmlns="{sheets}"><connection id="1" name="Rates" type="4" '
                      'refreshedVersion="6" refreshOnLoad="1"><webPr url="https://rates.example/"/>'
                      '</connection></connections>')
        entries.append(("xl/connections.xml", connection.encode()))
        relationships += f'<Relationship Id="rate" Type="{rels}/connections" Target="connections.xml"/>'
        types += f'<Override PartName="/xl/connections.xml" ContentType="{standard}connections+xml"/>'
    if macro:
        entries.append(("xl/vbaProject.bin", b"Non-executable synthetic marker"))
        relationships += ('<Relationship Id="vba" Target="vbaProject.bin" '
                          'Type="http://schemas.microsoft.com/office/2006/relationships/vbaProject"/>')
        types += '<Override PartName="/xl/vbaProject.bin" ContentType="application/vnd.ms-office.vbaProject"/>'
    entries += [("xl/workbook.xml", (book + "</sheets></workbook>").encode()),
                ("xl/_rels/workbook.xml.rels", (relationships + "</Relationships>").encode()),
                ("[Content_Types].xml", (types + "</Types>").encode())]
    return archive(entries)


# A password-protected, seven-byte synthetic ZIP member, kept opaque.
PROTECTED = b64decode("UEsDBAoACQAAAMa0jF0y5h3YEwAAAAcAAAAKAAAAc2FtcGxlLnR4dPnfeCOonuXh6lToKpyg"
                      "sRQaPU5QSwcIMuYd2BMAAAAHAAAAUEsBAh4DCgAJAAAAxrSMXTLmHdgTAAAABwAAAAoAAAAA"
                      "AAAAAQAAAICBAAAAAHNhbXBsZS50eHRQSwUGAAAAAAEAAQA4AAAASwAAAAAA")


def fixture(n):
    if type(n) is not int or n not in range(1, 27):
        raise ValueError("Unknown inspection")
    sample = pdf()
    broken = sample[:sample.index(b"xref")+18]
    if n == 1:
        return panel(sample, "calculation.xls")
    if n == 2:
        return panel(archive([("proposal.pdf", b"<html><body>Notice</body></html>")]), "package.zip",
                     member_mimes={"1": "application/pdf"})
    if n == 3:
        return panel(pdf(5), "specification.pdf")
    if n == 4:
        return panel(pdf(2, scan_first=True), "schedules.pdf")
    if n == 5:
        return panel(pdf(encrypted=True), "sealed.pdf")
    if n == 6:
        return panel(archive([("broken.pdf", broken), ("good.pdf", sample)]), "forms.zip")
    if n == 7:
        return panel(pdf(width=150000), "wall.pdf", limits=dict(canvas=1_000_000))
    if 8 <= n <= 12:
        data = workbook(("Finance", "Annexure") if n == 9 else ("Finance",),
                        formula=n == 10, external=n == 11, macro=n == 12)
        return panel(data, "accounts.xlsm" if n == 12 else "accounts.xlsx",
                     declared_mime="application/vnd.ms-excel.sheet.macroEnabled.12" if n == 12
                     else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    if n == 13:
        return panel(archive([(f"form{i}.pdf", sample) for i in range(3)]), "forms.zip")
    if n == 14:
        return panel(archive([("../outside.pdf", sample)]), "unsafe.zip")
    if n == 15:
        return panel(archive([(f"{i}.txt", b"a") for i in range(101)]), "register.zip")
    if n == 16:
        return panel(archive([("estimate.txt", b"T"*2048)], compress=True),
                     "rates.zip", limits=dict(expanded_bytes=1024))
    if n == 17:
        data = archive([("second.zip", archive([("third.zip", archive([("plan.pdf", sample)]))]))])
        return panel(data, "first.zip")
    if n == 18:
        return panel(archive([("plan.pdf", sample), ("PLAN.pdf", pdf(2))]), "names.zip")
    if n == 19:
        data = bytearray(archive([("schedule.pdf", sample)]))
        struct.pack_into("<I", data, data.index(b"PK\x01\x02")+42, len(data)+8)
        return panel(bytes(data), "offset.zip")
    if n == 20:
        return panel(PROTECTED, "locked.zip")
    if n == 21:
        return panel(b"AC1032" + bytes(32), "bridge.dwg")
    if n == 22:
        return panel(sample, "sheet.pdf", limits=dict(preview_bytes=5))
    if n == 23:
        return panel(b"\x98\x11\x12\x00\x00", "design.xyz")
    if n == 24:
        return panel(sample, "drawing.pdf")
    if n == 25:
        nested = archive([("A.pdf", sample), ("B.pdf", pdf(2))], compress=True)
        return panel(archive([("appendices.zip", nested)]), "all.zip")
    return panel(archive([("sealed.pdf", pdf(encrypted=True)), ("bad.pdf", broken),
                          ("wide.pdf", pdf(width=200000))]), "audit.zip")
