"""Small original captured terms for a fictional harbour board."""
from manifest.fixtures import detail
from pdftext.fixtures import request as pdf
from tables.fixtures import grid, request as schedule


def web(*rows, version="v1", locale="unknown", lot="1"):
    return dict(kind="listing", version=version, locale=locale, input=detail(("Lot", lot), *rows))


def document(*lines, page=1):
    pages = [dict(runs=[(64, 520, f"Section {n}")]) for n in range(1, page)]
    pages.append(dict(runs=[(64, 640-36*i, line) for i, line in enumerate(lines)]))
    return dict(kind="document", version="v1", locale="unknown", input=pdf(pages, page=page))


def table(emd, fee, **options):
    sheet = grid([["Lot", "EMD", "Fee"], ["1", emd, fee]], **options)
    return dict(kind="table", version="v1", locale="unknown", input=schedule([sheet]))


def fixture(n):
    if type(n) is not int or not 1 <= n <= 26:
        raise ValueError("Unknown example")
    if n == 23:
        return dict(sources=[document("Submission End: 16:00"), web(("Submission End", "15:00"))])
    if n == 24:
        return dict(sources=[table("₹3000", "₹800"), web(("EMD", "₹4200"), ("Fee", "₹800"))])
    if n == 25:
        return dict(sources=[document("Tender Fee: ₹700", "Signed", page=8)])
    if n == 26:
        before = web(("Fee", "₹850"))
        after = web(("Fee", "₹925"), version="v2")
        for name in ("observed_at", "fetched_at", "processed_at"):
            after["input"]["capture"][name] = "2026-04-06T10:00:00Z"
        return dict(sources=[before, after])
    rows = {
        1: [("Estimate", "₹1,25,000")],
        2: [("Estimate", "1.25 crore")],
        3: [("Estimate", "USD 4800")],
        4: [("Rate", "12.500")],
        5: [("Fee", "₹500"), ("EMD", "₹5000")],
        6: [("Estimated", "₹10 lakh"), ("Awarded", "₹8 lakh")],
        7: [("Security", "security 2% with no base")],
        8: [("EMD", "conditional MSME waiver")],
        9: [("Estimate", "₹20–25 lakh")],
        10: [("Rate", "rate excluding GST")],
        11: [("Purchase End", "१२ नवंबर २०२६")],
        12: [("Date Format", "DD/MM/YYYY"), ("Purchase End", "13/02/2026")],
        13: [("Submission End", "03/04/26")],
        14: [("Submission End", "15:00 IST")],
        15: [("Portal Time Zone", "IST"), ("Submission End", "15:00")],
        16: [("Submission End", "closes 30 November, time absent")],
        17: [("Submit", "15:00"), ("Open", "15:30")],
        18: [("Inspection", "inspection 9–11 May")],
        19: [("Delivery", "within 21 days from order")],
        20: [("Delivery", "within 21 days from order"), ("Order Date", "order date unavailable")],
        21: [("Submission End", "midnight at start of 1 May")],
        22: [("Submission End", "12:15 PM")],
    }
    return dict(sources=[web(*rows[n], locale={2: "en-IN", 11: "hi-IN"}.get(n, "unknown"))])
