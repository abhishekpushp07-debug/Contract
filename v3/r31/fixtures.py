"""R31 Synthetic notices, listings, files and grants; every value here is invented for offline tests."""
from html import escape
from io import BytesIO
from zipfile import ZipFile, ZipInfo

from documents.fixtures import pdf, workbook  # reuse the minimal PDF and XLSX writers
from v3.r31 import grants as G

SYNTHETIC = True
NOTICE = "SYN-R31/2026/0001"
NOTICE2 = "SYN-R31/2026/0002"
PAGE_PATH = "/notices/syn-r31-0001"
DOCS = G.ORIGIN + "/docs/n1/"
RETRIEVED_AT = "2026-12-14T10:00:00Z"


def row(kind, ref, title, filename, rev, date, href):
    return {"kind": kind, "ref": ref, "title": title, "file": filename, "rev": rev, "date": date, "href": href}


def base_lots():
    """R31 Two lots, five listed files, all with links (synthetic)."""
    return [
        ("L1", [row("NIT", "NIT-1", "Notice Inviting Tender", "nit.pdf", "Rev 0", "02-12-2026", DOCS + "l1/nit.pdf"),
                row("BOQ", "BOQ-1", "Bill of Quantities", "boq.xlsx", "Rev 1", "05-12-2026", DOCS + "l1/boq.xlsx"),
                row("Drawing", "DRG-01", "Site plan", "site-plan.pdf", "Rev A", "02-12-2026",
                    DOCS + "l1/drg-01.pdf")]),
        ("L2", [row("Drawing", "DRG-21", "General arrangement", "layout.pdf", "Rev B", "03-12-2026",
                    DOCS + "l2/drg-21.pdf"),
                row("Drawing", "DRG-22", "Culvert section", "culvert.pdf", "Rev A", "03-12-2026",
                    DOCS + "l2/drg-22.pdf")]),
    ]


def edit(lots, ref, **changes):
    """R31 Copy the lots with one row (by ref) changed."""
    return [(lot, [dict(r, **changes) if r["ref"] == ref else dict(r) for r in rows]) for lot, rows in lots]


def detail_page(lots, notice=NOTICE):
    """R31 Render a synthetic detail page with one attachment table per lot section."""
    out = ["<html><body>", f'<h1 data-notice="{escape(notice)}">Synthetic notice (not an official record)</h1>']
    for lot, rows in lots:
        out.append(f'<section class="lot" data-lot="{escape(lot)}"><h2>Lot {escape(lot)}</h2>')
        out.append('<table class="attachments"><tr><th>Type</th><th>Ref</th><th>Title</th><th>File</th>'
                   '<th>Revision</th><th>Published</th><th>Link</th></tr>')
        for r in rows:
            link = f'<a href="{escape(r["href"])}">Download</a>' if r.get("href") else "Not available online"
            cells = [r["kind"], r["ref"], r["title"], r["file"], r["rev"], r["date"]]
            out.append("<tr>" + "".join(f"<td>{escape(c)}</td>" for c in cells) + f"<td>{link}</td></tr>")
        out.append("</table></section>")
    out.append("</body></html>")
    return "\n".join(out).encode("utf-8")


def page_decision(allow=True):
    """R31 Rights decision for reading the synthetic detail page."""
    rules = [G.rule("detail1", "detail", "/notices/")] if allow else []
    return G.decide(rules, [G.resource("page1", PAGE_PATH)], [("page1", "detail")])[("page1", "detail")]


# ---- R31.02 annexure references -------------------------------------------------------------
def notices():
    return {
        NOTICE: {"clauses": {NOTICE + "#clause-4.2": "Bid security declaration as per Annexure B.",
                             NOTICE + "#clause-6.1": "Site plan enclosed at Annexure C."},
                 "annexures": {"ANX-B": {"label": "Annexure B", "resource": "anxb1", "path": "/docs/n1/annex-b.pdf"},
                               "ANX-C": {"label": "Annexure C", "resource": "anxc1", "path": "/docs/n1/annex-c.pdf"}}},
        NOTICE2: {"clauses": {NOTICE2 + "#clause-7": "Bid security declaration as per Annexure B."},
                  "annexures": {"ANX-B": {"label": "Annexure B", "resource": "anxb2", "path": "/docs/n2/annex-b.pdf"}}},
    }


def annexure_decisions(linkable=("anxb1", "anxc1", "anxb2")):
    paths = {"anxb1": "/docs/n1/annex-b.pdf", "anxc1": "/docs/n1/annex-c.pdf", "anxb2": "/docs/n2/annex-b.pdf"}
    rules = [G.rule(f"link-{r}", "link", paths[r]) for r in linkable]
    return G.decide(rules, [G.resource(r, p) for r, p in paths.items()], [(r, "link") for r in paths])


# ---- group 2 files ---------------------------------------------------------------------------
def nit_combined():
    return pdf(["Notice Inviting Tender", "Name of work: synthetic road repair", "Bid due: 20-12-2026"],
               ["Section: Instructions to Bidders", "1. Bids are submitted online only"])


def itb_booklet():
    return pdf(["Instructions to Bidders", "1. Eligibility", "2. Submission of bids"],
               ["Section: Evaluation", "3. Lowest evaluated bid"])


def sbd(with_scc=False):
    second = ["Section: General Conditions of Contract", "GCC 1 Definitions", "GCC 2 Law"]
    if with_scc:
        second += ["Section: Special Conditions of Contract", "SCC 1 Defect liability is 12 months"]
    return pdf(["Standard Bidding Document", "Part 1 Bidding procedures"], second)


def scc():
    return pdf(["Special Conditions of Contract", "SCC 1 Defect liability is 12 months"])


def rate_schedule():
    return workbook(("Price Schedule", [["Item No.", "Description of Item", "Unit", "Quantity", "Rate"],
                                        ["1", "Earthwork in excavation", "cum", 120, 450],
                                        ["2", "PCC 1:4:8", "cum", 30, 5200]]))


def materials_list():
    return workbook(("Materials", [["Item", "Quantity"], ["Cement bags", 40]]))


def annexure_pages(with_drawing=False):
    pages = [["Form 1: Bid Security Declaration", "Signed by the bidder"],
             ["Form 2: Bidder Information", "Name and address of bidder"]]
    if with_drawing:
        pages.insert(1, ["Title block: Site Plan", "Scale 1 to 500"])
    return pdf(*pages)


BEFORE = {"turnover_min_inr": 5000000, "bid_due": "2026-12-20T15:00:00+05:30", "site_visit": "2026-12-10"}


# ---- group 3 grants --------------------------------------------------------------------------
FILES = {
    "D1": ("/docs/n1/l1/drg-01.pdf", "Site plan"),
    "D2": ("/docs/n1/l2/drg-21.pdf", "General arrangement"),
    "S1": ("/docs/n1/l1/scan-1.pdf", "Scanned bid form"),
    "S2": ("/docs/n1/l2/scan-2.pdf", "Scanned affidavit"),
    "B1": ("/docs/n1/l1/boq.xlsx", "Bill of Quantities"),
    "C1": ("/docs/n1/l1/conditions.pdf", "Conditions of contract"),
    "K1": ("/docs/n1/l1/annex-k.pdf", "Annexure K"),
}
FULL = ("metadata", "display_title", "link", "retrieve", "retain", "extract")
ASKS = FULL + ("quote", "mirror")


def full_rules(fid, actions=FULL):
    path = FILES[fid][0]
    return [G.rule(f"{fid}-{a}", a, path, **({"days": 30} if a == "retain" else {})) for a in actions]


def access_rules(**override):
    """R31 Baseline grants; `override` maps a file ID to its replacement rule list."""
    plan = {"D1": full_rules("D1"), "D2": full_rules("D2"), "S1": full_rules("S1"), "S2": full_rules("S2"),
            "B1": full_rules("B1"),
            "C1": full_rules("C1", ("metadata", "display_title", "link")) + [
                G.rule("C1-quote", "quote", FILES["C1"][0], max_chars=400)],
            "K1": full_rules("K1", ("link",))}
    plan.update(override)
    return [r for fid in sorted(plan) for r in plan[fid]]


def access_decisions(**override):
    resources = [G.resource(fid, path, title=title, captured_at=G.CAPTURED,
                            **({"text": CONDITIONS} if fid == "C1" else {}))
                 for fid, (path, title) in sorted(FILES.items())]
    return G.decide(access_rules(**override), resources, [(f, a) for f in sorted(FILES) for a in ASKS])


CONDITIONS = ("Clause 4.1 The employer is the synthetic works office.\n\n"
              "Clause 4.2 Bid security of INR 50000 is required.\n\n"
              "Clause 4.3 Bids remain valid for 90 days.\n")


def conditions_doc():
    start = CONDITIONS.index("Clause 4.2")
    end = CONDITIONS.index("\n\n", start)
    return {"file": "C1", "text": CONDITIONS, "authorised": {"clause": "4.2", "span": (start, end)}}


LOGIN_FORM = (b'<html><body><form action="/login" method="post"><h2>Sign in to continue</h2>'
              b'<input name="user"><input type="password" name="pass"></form></body></html>')


# ---- group 5 packets -------------------------------------------------------------------------
def packet_zip(members):
    """R31 Deterministic stored ZIP with fixed member clocks."""
    data = BytesIO()
    with ZipFile(data, "w") as archive:
        for name, body in members:
            archive.writestr(ZipInfo(name, date_time=(2026, 12, 1, 0, 0, 0)), body)
    return data.getvalue()


def drawing(label, size=600):
    """R31 A small one-page synthetic drawing PDF padded to roughly `size` bytes."""
    lines = [f"Title block: {label}"] + [f"Note {i} synthetic" for i in range(max(1, size // 40))]
    return pdf(lines)
