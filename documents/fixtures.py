"""Synthetic, deterministic copies for a fictional harbour invitation."""
from io import BytesIO
from xml.sax.saxutils import escape, quoteattr
from zipfile import ZipFile, ZipInfo

from manifest import discover
from manifest.fixtures import BASE, detail, invitation, review


def pdf(*pages):
    """Simple one-font PDF. Give one list of short ASCII lines per page."""
    kids = " ".join(f"{i*2+4} 0 R" for i in range(len(pages)))
    objects = ["<< /Type /Catalog /Pages 2 0 R >>",
               f"<< /Type /Pages /Count {len(pages)} /Kids [{kids}] >>",
               "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    for page in pages:
        objects.append("<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
                       f"/Resources << /Font << /F1 3 0 R >> >> /Contents {len(objects)+2} 0 R >>")
        stream = "BT /F1 12 Tf 50 735 Td 18 TL\n" + "".join(f"({line}) Tj T*\n" for line in page) + "ET\n"
        objects.append(f"<< /Length {len(stream)} >>\nstream\n{stream}endstream")
    data = "%PDF-1.4\n"
    entries = ["0000000000 65535 f \n"]
    for i, item in enumerate(objects, 1):
        entries.append(f"{len(data):010} 00000 n \n")
        data += f"{i} 0 obj\n{item}\nendobj\n"
    offset = len(data)
    data += f"xref\n0 {len(entries)}\n" + "".join(entries)
    data += f"trailer\n<< /Size {len(entries)} /Root 1 0 R >>\nstartxref\n{offset}\n%%EOF\n"
    return data.encode("ascii")


def workbook(*sheets):
    """Minimal OOXML with inline strings. Keep ZIP clocks and member order fixed."""
    main = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    pkg = "http://schemas.openxmlformats.org/package/2006/relationships"
    mime = "application/vnd.openxmlformats-officedocument.spreadsheetml."
    types = ('<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
             '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
             '<Default Extension="xml" ContentType="application/xml"/>'
             f'<Override PartName="/xl/workbook.xml" ContentType="{mime}sheet.main+xml"/>')
    book = f'<workbook xmlns="{main}" xmlns:r="{rel}"><sheets>'
    links = f'<Relationships xmlns="{pkg}">'
    data = BytesIO()
    with ZipFile(data, "w") as archive:
        archive.writestr(ZipInfo("_rels/.rels"), links + f'<Relationship Id="rId1" Type="{rel}/officeDocument"'
                         ' Target="xl/workbook.xml"/></Relationships>')
        for i, (name, rows) in enumerate(sheets, 1):
            path = f"worksheets/sheet{i}.xml"
            types += f'<Override PartName="/xl/{path}" ContentType="{mime}worksheet+xml"/>'
            book += f'<sheet name={quoteattr(name)} sheetId="{i}" r:id="rId{i}"/>'
            links += f'<Relationship Id="rId{i}" Type="{rel}/worksheet" Target="{path}"/>'
            xml = f'<worksheet xmlns="{main}"><sheetData>'
            for j, row in enumerate(rows, 1):
                xml += f'<row r="{j}">'
                for k, value in enumerate(row):
                    address = f"{chr(65+k)}{j}"
                    if type(value) is int:
                        xml += f'<c r="{address}"><v>{value}</v></c>'
                    else:
                        xml += f'<c r="{address}" t="inlineStr"><is><t>{escape(value)}</t></is></c>'
                xml += "</row>"
            archive.writestr(ZipInfo("xl/" + path), xml + "</sheetData></worksheet>")
        archive.writestr(ZipInfo("xl/workbook.xml"), book + "</sheets></workbook>")
        archive.writestr(ZipInfo("xl/_rels/workbook.xml.rels"), links + "</Relationships>")
        archive.writestr(ZipInfo("[Content_Types].xml"), types + "</Types>")
    return data.getvalue()


def panel(*files):
    rows = [(label, f"Group 1 | file={name} | url={BASE}attachment-{i}.{name.rsplit('.', 1)[1]}")
            for i, (label, name, _) in enumerate(files, 1)]
    base = dict(invitation=invitation(), details=[detail(*rows)], select="1")
    docs = discover(base)["documents"]
    base["reviews"] = [review(doc, retrieved=True, contents=source)
                       for doc, (_, _, source) in zip(docs, files, strict=True)]
    return dict(manifest=base, processed_at="2026-04-07T14:00:00Z")


def fixture(n):
    titles = {
        1: ["Notice Inviting Tender"],
        2: ["Short Tender Advertisement", "See full NIT HAR-071 for instructions."],
        3: ["Detailed Notice Inviting Tender", "Bid instructions: enclose authority letter.",
            "Schedule: submissions close on 30 April 2026."],
        4: ["Standard Bidding Document"],
        5: ["Particular Conditions of Contract", "Clause 6 replaces the default retention period."],
        7: ["Financial Offer Declaration", "We offer the work for the stated lump sum."],
        8: ["Material and Testing Requirements", "Test copper cable insulation at 500 V."],
        9: ["Title block: Engineering Drawing", "Scale: 1:200"],
        10: ["Turnover Affidavit", "Eligibility requires audited turnover."],
        11: ["Pre-bid Meeting Minutes", "Meeting: 2026-04-02T08:30:00Z",
             "Buyer answer: use the revised wiring diagram."],
        12: ["Addendum", "Submission time changed from 12:00 to 15:00 on 30 April."],
        13: ["Letter of Acceptance", "Your bid has been accepted.", "Signed by the harbour board."],
        14: ["Standard Bidding Document"],
        15: ["Technical Specifications"],
        16: ["Table of Contents", "SBD", "Special Conditions"],
        18: ["Title block: Site Plan"],
        19: ["NIT"],
        23: ["Notice Inviting Tender"],
    }
    if n in titles:
        label = {14: "BOQ", 23: "Tender Paper"}.get(n, "Attachment")
        return panel((label, "001.pdf" if n == 19 else "paper.pdf", pdf(titles[n])))
    if n in (6, 17, 24):
        sheets = [("Quantities" if n == 17 else "Lantern rates",
                   [["Work item", "Quantity", "Unit rate"], ["Fit lamp", 8, 790]])]
        if n == 24:
            sheets.insert(0, ("Instructions", [["Complete the next tab"]]))
        return panel(("Attachment", "supply.xlsx", workbook(*sheets)))
    if n in (20, 22):
        return panel(("Attachment", "संक्षिप्त निविदा सूचना.pdf" if n == 20 else "forms.pdf", pdf([])))
    if n == 21:
        return panel(("Tender Paper", "combined.pdf",
                      pdf(["Notice Inviting Tender"], ["Special Conditions of Contract"])))
    if n == 25:
        sheet = ("Eligibility", [["Certificate"], ["Annual turnover"], ["Prior experience"]])
        return panel(("Annexure", "Eligibility.xlsx", workbook(sheet)))
    if n == 26:
        sample = [("Notice Inviting Tender", "nit"), ("Short Tender Notice", "short_notice"),
                  ("SBD", "sbd"), ("Specific Conditions", "specific_conditions"),
                  ("Commercial Bid Form", "commercial_bid_form"), ("Technical Specification", "specification"),
                  ("Title block: Site Plan", "drawing"), ("Turnover Affidavit", "eligibility_annexure"),
                  ("Corrigendum", "corrigendum"), ("Bid approval by the authority", "letter_of_award")]
        result = panel(*[(f"Attachment {i}", f"file{i}.pdf", pdf([heading]))
                         for i, (heading, _) in enumerate(sample, 1)])
        result["audit"] = [dict(document_id=doc["document_id"], revision_id=doc["revision_id"],
                                sha256=doc["attempts"][0]["sha256"], roles=[role],
                                citation=f"Independent desk review, record {i}")
                           for i, (doc, (_, role)) in enumerate(zip(result["manifest"]["reviews"], sample), 1)]
        return result
    raise ValueError("Unknown classification example")
