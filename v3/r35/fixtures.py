"""R35 Synthetic fixtures: hand-built PDF, XLSX and ZIP bytes, structured fields, editions and audit samples."""
from io import BytesIO
from zipfile import ZIP_STORED, ZipFile, ZipInfo

from pdftext.fixtures import pdf as text_pdf  # stdlib-only writer of uncompressed PDF bytes
from workbook.fixtures import num, package, row, sheet

SYNTHETIC = True
NOTICE = "SYN-R35/2026/0001"  # synthetic identifier, not an observed notice
TENDER = "2026_NHAI_295749_1"  # synthetic replica of a public reference format, not an observation
GEM = "GEM/2026/B/7987573"  # synthetic replica, not an observation
BASE = "https://portal.invalid/synthetic/"
CLAUSE_41 = "4.1 Bid security shall be furnished as a bank guarantee."
CLAUSE_42 = "4.2 Performance security shall be five percent of contract value."
NOTICE_PAGES = [
    ["Notice inviting tender SYN-R35/2026/0001", "Synthetic replica - not an official copy"],
    ["Estimated cost: INR 4,52,30,000", "EMD: INR 1,25,000.50"],
    ["Closing date: 30/11/2026 15:00 IST", "Bid opening: 01/12/2026 11:00 IST"],
    [CLAUSE_41, CLAUSE_42],
    ["Annex A: synthetic site plan reference only"],
]


def scan_page(seed=0):
    """R35 One image-only page (a 4x2 grey raster) standing in for a scanned sheet."""
    return dict(image=(0, 0, 600, 780, 4, 2, bytes((seed + i) % 256 for i in range(8))))


def text_page(lines):
    return dict(runs=[(60, 700 - 16 * i, line) for i, line in enumerate(lines)])


def notice_pdf(scan_at=None, pages=None):
    """R35 English searchable notice; `scan_at` inserts one scanned page before that physical index."""
    specs = [text_page(lines) for lines in (pages or NOTICE_PAGES)]
    if scan_at is not None:
        specs.insert(scan_at - 1, scan_page())
    return text_pdf(specs)


def garbled_pdf():
    """R35 A page whose text layer decodes to replacement characters, with a scan image behind it."""
    return text_pdf([dict(runs=[(60, 700, "Schedule of rates continues"),
                                dict(x=60, y=686, text=bytes(range(5, 15)), font="Mark")],
                          image=(0, 0, 100, 100, 2, 2, bytes(4)))])


def hindi_scan_pdf(pages=1):
    """R35 Image-only pages standing in for a scanned Hindi notice (no text layer at all)."""
    return text_pdf([scan_page(seed=n) for n in range(pages)])


def boq_xlsx(rate="1250.50"):
    """R35 One-sheet BOQ workbook with a quantity and a rate."""
    return package([("BOQ", "visible", sheet(row(1, num("A1", "3")) + row(2, num("B2", rate))))])


def bundle_zip(members):
    """R35 Stored ZIP with fixed timestamps so its bytes are reproducible."""
    out = BytesIO()
    with ZipFile(out, "w", ZIP_STORED) as archive:
        for name, body in members:
            info = ZipInfo(name, date_time=(2026, 11, 1, 0, 0, 0))
            archive.writestr(info, body)
    return out.getvalue()


def structured(closing_verified=True):
    """R35 Portal structured fields for the synthetic notice; only verified values may skip parsing."""
    return {
        "closing_date": dict(value="30/11/2026 15:00 IST", verified=closing_verified,
                             evidence="portal.invalid structured row 7"),
        "emd": dict(value="INR 1,25,000.50", verified=True, evidence="portal.invalid structured row 9"),
        "bid_amount": dict(value=None, verified=False, evidence=None),
    }


def edition(notice="N1", source="S1", observed_at="2026-11-30T05:00:00Z", parser_build="p1",
            location=BASE + "n1.html", poll_time=None, attachments=(), **changes):
    """R35 One observed notice edition; only `fields` are business facts."""
    fields = dict(title="Synthetic road works " + notice, closing="30/11/2026 15:00 IST",
                  bid_amount="INR 4,52,30,000", status="published")
    fields.update(changes)
    return dict(source=source, notice=notice, observed_at=observed_at, parser_build=parser_build,
                location=location, poll_time=poll_time or observed_at, fields=fields,
                attachments=[dict(name=name, sha256=digest_hex) for name, digest_hex in attachments])


def attachment(n):
    return ("annex-%d.pdf" % n, ("%064x" % (n * 7919)))


def grant(sample, *, purposes=("processing",), start="2026-10-01T00:00:00Z", until="2027-03-31T00:00:00Z"):
    return dict(sample=sample, record="GRANT-" + sample, purposes=list(purposes), start=start, until=until)


def reference(sample, field, value, checker="checker-b"):
    return dict(sample=sample, field=field, value=value, checker=checker)
