"""Independent, synthetic public board examples. All dates and identifiers are invented."""
from base64 import b64encode
from hashlib import sha256

from .fixtures import page


BASE = "https://valley.example/north/"
CURRENT = BASE + "tenders/"
PAST = BASE + "archive/"
TITLE = "Tender notice for road repair"
HINDI = "दरभंगा अल्पकालीन निविदा."
VIEW = '<a href="/north/notice.pdf">View</a>'
CDN = "https://cdn.s3waas.gov.in/s30123456789abcdef0123456789abcdef/uploads/2026/04/notice.pdf"


def table(headers, *rows):
    def row(kind, values):
        return "<tr>" + "".join(f"<{kind}>{v}</{kind}>" for v in values) + "</tr>"
    return "<table>" + row("th", headers) + "".join(row("td", values) for values in rows) + "</table>"


def capture(html, *targets, url=CURRENT, route="current", municipal=False):
    return dict(page(url, html, *targets, municipal=municipal), route=route)


def _pdf():
    """Small invented two-page PDF with a raster second page reading NIT 04/26."""
    glyphs = {
        "N": "1000111001101011001110001", "I": "1111100100001000010011111",
        "T": "1111100100001000010000100", " ": "0"*25,
        "0": "0111010001100011000101110", "4": "1001010010111110001000010",
        "/": "0000100010001000100010000", "2": "0111010001000100010011111",
        "6": "0111010000111101000101110",
    }
    pixels = bytes(0 if glyphs[c][5*y+x] == "1" else 255
                   for y in range(5) for c in "NIT 04/26" for x in range(5))
    # Add a one-pixel gap between successive glyphs.
    raster = b"".join(pixels[i:i+5] + b"\xff" for i in range(0, len(pixels), 5))

    def stream(body, metadata=b""):
        return b"<< " + metadata + b" /Length %d >>\nstream\n" % len(body) + body + b"\nendstream"

    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Count 2 /Kids [3 0 R 4 0 R] /MediaBox [0 0 400 300] >>",
        b"<< /Type /Page /Parent 2 0 R /Resources << /Font << /F 5 0 R >> >> /Contents 6 0 R >>",
        b"<< /Type /Page /Parent 2 0 R /Resources << /XObject << /Scan 7 0 R >> >> /Contents 8 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        stream(b"BT /F 12 Tf 30 250 Td (District Social Security Cell) Tj ET"),
        stream(raster, b"/Type /XObject /Subtype /Image /Width 54 /Height 5 /ColorSpace /DeviceGray /BitsPerComponent 8"),
        stream(b"q 270 0 0 25 30 200 cm /Scan Do Q"),
    ]
    pdf, xref = b"%PDF-1.4\n", b"xref\n0 9\n0000000000 65535 f \n"
    for i, content in enumerate(objects, 1):
        xref += b"%010d 00000 n \n" % len(pdf)
        pdf += b"%d 0 obj\n" % i + content + b"\nendobj\n"
    return pdf + xref + b"trailer\n<< /Size 9 /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % len(pdf)


def document(index=1, *transcripts):
    body = _pdf()
    return dict(page=index, url=BASE + "notice.pdf", access="public", sha256=sha256(body).hexdigest(),
                body_b64=b64encode(body).decode(), transcripts=list(transcripts))


def table_fixture(n):
    board = dict(channel="district", pages=[])
    panel = dict(boards=[board])
    pages = board["pages"]
    if n == 4:
        pages.append(capture(table(["Title"], ["NIT 13/26 - footpaths"])))
        city = capture(table(["Title"], ["NIT 13/26 - drainage"]), municipal=True,
                       url="https://city.example/procurement/")
        panel["boards"].append(dict(channel="municipal", pages=[city]))
    elif n == 5:
        anchor = f'<a href="{CDN}">Download</a>'
        pages.append(capture(table(["Title", "File"], [TITLE, anchor]), CDN))
    elif n == 6:
        pages.append(capture(table(["Hindi Title"], [HINDI])))
    elif n == 7:
        pages.append(capture(table(["Hindi Title", "English Title"], [HINDI, "Darbhanga short-term tender"])))
    elif n in (8, 9, 10, 11, 12, 24):
        titles = {
            8: ["Sealed quotations invited on letterhead."],
            9: ["Auction of obsolete vehicle."],
            10: ["Interview shortlist recruitment notice."],
            11: ["Sealed quotations invited for paper", "Quotation result on award board."],
            12: ["अल्पकालीन निविदा आमंत्रण."],
            24: [TITLE],
        }
        pages.append(capture(table(["Title"], *[[title] for title in titles[n]])))
    elif n in (13, 15, 19, 20):
        files = VIEW
        if n == 15:
            files += '<a href="cost.pdf">Estimate</a><a href="plan.pdf">Drawing</a>'
        pages.append(capture(table(["Title", "File"], [TITLE, files])))
        if n == 19:
            board["documents"] = [document(1, dict(page=1, kind="cover", text="District Social Security Cell"))]
        if n == 20:
            board["documents"] = [document(1, dict(page=2, kind="scan", text="NIT 04/26"))]
    elif n in (14, 23):
        detail = BASE + "notice/46/"
        anchor = '<a href="/north/notice/46/">Details</a>'
        pages.append(capture(table(["Title", "Details"], [TITLE, anchor]), detail))
        if n == 23:
            content = table(["Document", "Annexure"], [VIEW, '<a href="annex.pdf">Schedule</a>'])
            pages.append(capture("<main><h2>Documents</h2>" + content + "</main>", url=detail, route="detail"))
    elif n in (16, 17, 18):
        headings = ["From", "To"] if n == 18 else ["Start Date", "End Date"]
        pages.append(capture(table(["Title", *headings], [TITLE, "03 November", "30 November"])))
    elif n in (21, 22):
        if n == 21:
            pages.append(capture(table(["Hindi Title", "File"], [HINDI, VIEW]),
                                 url=PAST + "hi/", route="archive"))
            other = capture(table(["English Title", "File"], ["Darbhanga short-term tender", VIEW]),
                            url=PAST + "en/", route="archive")
        else:
            html = table(["Title", "File"], [TITLE, VIEW])
            pages.append(capture(html))
            other = capture(html, url=PAST, route="archive")
            for key in ("observed_at", "fetched_at", "processed_at"):
                other["capture"][key] = other["capture"][key].replace("05-03", "05-07")
        pages.append(other)
        board["documents"] = [document(1), document(2)]
    elif n == 25:
        html = table(["Title", "Start Date", "End Date", "File"], [TITLE, "01/03/2026", "20/03/2026", VIEW])
        pages.append(capture(html, url=PAST, route="archive"))
        board["sample"] = [dict(id=key, route="archive", title_fragment=fragment,
                                start="01/03/2026", end="20/03/2026", links=1)
                           for key, fragment in [("audit-17", "road repair"), ("audit-18", "school painting")]]
    elif n == 26:
        titles = [f"Tender notice for ward {i}" for i in range(1, 9)]
        titles.extend(["Office communication", "Board memorandum"])
        pages.append(capture(table(["Title"], *[[title] for title in titles])))
    else:
        raise ValueError("Unknown example")
    return panel
