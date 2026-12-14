"""R33 Synthetic scans, PDFs, workbooks and schedules; every value here is invented for offline tests."""
from math import cos, radians, sin

from ocr.fixtures import scan
from ocr.glyphs import ALPHABET
from pdftext import bind, extract_page
from pdftext.fixtures import request as pdf_request
from v3.r33.core import sha

SYNTHETIC = True
NOTICE = "SYN-R33/2026/0001"   # synthetic replica reference, not an observed notice
FILE_ID = "syn-r33-packet"

# ---------------------------------------------------------------- group 1: OCR routing

CLAUSES = ["CLAUSE 4.2 BID SECURITY ₹25,000", "CLAUSE 4.3 VALIDITY 90 DAYS", "CLAUSE 4.4 FORFEIT ON WITHDRAWAL"]
RATES = ["1 EARTHWORK 120 ₹450.00", "2 STEEL 800 ₹62.50", "3 CONCRETE 45 ₹5,200.00"]
LOGO = bytes([0]) * (40 * 40)   # solid block: an image without text-like lines


def scanned(lines, width=480):
    """R33 Paint lines with the bundled OCR test alphabet; returns (pixel width, height, samples)."""
    page, _ = scan(lines, width=width)
    _, _, _, _, pw, ph, samples = page["image"]
    return pw, ph, samples


def scan_page(lines, *, left=50, top=700, runs=()):
    pw, ph, samples = scanned(lines)
    return dict(image=(left, top-ph, pw, ph, pw, ph, samples), runs=list(runs)), samples


def text_page(lines, *, top=740, logo=False):
    spec = dict(runs=[(60, top-18*i, line) for i, line in enumerate(lines)])
    if logo:
        spec["image"] = (500, 720, 40, 40, 40, 40, LOGO)
    return spec, (LOGO if logo else None)


def read_packet(specs):
    """R33 Build one real PDF and read every page with the existing PDF reader."""
    pages, samples = zip(*specs)
    saved = pdf_request(list(pages), page_budget=len(pages)+1)
    with bind(saved["source"]):
        read = [extract_page(saved["hash"], n) for n in range(1, len(pages)+1)]
    return saved["hash"], read, {sha(s): s for s in samples if s is not None}


def notice_page():
    return text_page([f"Notice Inviting Tender {NOTICE} (synthetic)", "Bid security EMD 25,000"], logo=True)


def conditions_page(heading=None):
    """R33.01 The conditions page is a scan; the change adds a searchable heading above it."""
    runs = [(60, 750, heading)] if heading else []
    return scan_page(CLAUSES, runs=runs)


def pricing_page(scan_it=False):
    """R33.02 The pricing schedule is searchable text unless the change swaps in a scan."""
    if scan_it:
        return scan_page(["SCHEDULE OF RATES", *RATES], top=640)
    return text_page(["Schedule of rates", *[r.replace("₹", "Rs ") for r in RATES]], top=620)


def annex_page():
    return text_page(["Annex A Site particulars (synthetic)", "Access road from the east gate"])


PRICING_FIELD = {"name": "rate_table", "page": 3, "box": [40, 450, 560, 640]}
EMD_FIELD = {"name": "emd", "page": 1, "box": [40, 700, 400, 730]}


def packet(scan_pricing=False, searchable_conditions=True):
    second = text_page(["Conditions of Contract", "4.2 Bid security as stated in the notice"]) \
        if searchable_conditions else conditions_page()
    return read_packet([notice_page(), second, pricing_page(scan_pricing), annex_page()])


ROT_CENTRE = (300.0, 200.0)
ROT_LAYOUT = [
    (60, ["1", "EARTHWORK", "IN", "FOUNDATION", "TRENCHES", "CUM", "₹450.00"]),
    (90, ["2", "REINFORCEMENT", "STEEL", "BARS", "FIXED", "KG", "₹62.50"]),
    (120, ["3", "PLAIN", "CEMENT", "CONCRETE", "1:4:8", "CUM", "₹5,200.00"]),
]


def rotated_words(angle, layout=ROT_LAYOUT, centre=ROT_CENTRE):
    """R33.03 Word baselines of an upright table turned by `angle` degrees about the page centre."""
    a = radians(angle)

    def turn(x, y):
        dx, dy = x-centre[0], y-centre[1]
        return [round(dx*cos(a) - dy*sin(a) + centre[0], 9), round(dx*sin(a) + dy*cos(a) + centre[1], 9)]

    words = []
    for y, row in layout:
        x = 20
        for text in row:
            width = 9*len(text)
            words.append({"text": text, "start": turn(x, y), "end": turn(x+width, y)})
            x += width + 14
    return sorted(words, key=lambda w: (round(w["start"][0], 3), round(w["start"][1], 3)))


def upright_lines(layout=ROT_LAYOUT):
    return [" ".join(row) for _, row in layout]


def _pieces(word):
    while word:
        piece = next(word[:k] for k in (3, 2, 1) if word[:k] in ALPHABET)
        yield piece
        word = word[len(piece):]


def glyphs(text):
    """R33.04 One line as words of glyph samples drawn from the bundled test alphabet."""
    return [[ALPHABET[p] for p in _pieces(word)] for word in text.split()]


HINDI_CONDITION = "अंतिम दिनांक राशि जमा"
HINDI_WITH_TERM = "अंतिम दिनांक RCC राशि जमा"
SIBLING_CLAUSE = "समय अंतिम"
PAGE_COSTS = {1: 120, 2: 80, 3: 100, 4: 150}   # CPU milliseconds per page (synthetic)

# ---------------------------------------------------------------- group 2: character reliability

BLUR_ZERO = (0, 1, 5, "O", 128)   # line 0, word 1, cell 5: the second zero of ₹25,000 half-painted as O


def amount_scan(line="EMD ₹25,000", blend=None):
    from ocr.fixtures import request as ocr_request
    options = {"blend": blend} if blend else {}
    return ocr_request([scan([line, "अंतिम दिनांक ३०/११/२०२६"], kinds=["amount", "deadline"], **options)])


def recognise(saved):
    from ocr import recognise as run
    return run(saved["page_image"], saved["locale"])


CLOSING = NOTICE + "#clause-4.2"
OPENING = NOTICE + "#clause-4.5"


def image_dates():
    """R33.09 Read both printed dates from a synthetic scan with the bundled OCR reader."""
    from ocr.fixtures import request as ocr_request
    saved = ocr_request([scan(["अंतिम दिनांक ३०/११/२०२६", "दिनांक ०२/१२/२०२६"], kinds=["deadline", "deadline"])])
    regions = recognise(saved)["pages"][0]["regions"]
    closing, opening = regions[0]["words"][2], regions[1]["words"][1]
    return ({"clause": CLOSING, "raw": closing["raw"], "locator": closing["locator"]},
            {"clause": OPENING, "raw": opening["raw"], "locator": opening["locator"]})


def text_dates(closing="30/11/2026", opening="02/12/2026"):
    """R33.09 Read the hidden text layer of a synthetic searchable copy with the PDF reader."""
    spec = dict(runs=[(60, 700, "Clause 4.2 Bid closing date"), dict(x=60, y=680, text=closing, hidden=True),
                      (60, 640, "Clause 4.5 Technical opening"), dict(x=60, y=620, text=opening, hidden=True)])
    saved = pdf_request([spec])
    with bind(saved["source"]):
        page = extract_page(saved["hash"], 1)
    hidden = [s for s in page["spans"] if s["render_mode"] == 3]
    return tuple({"clause": clause, "raw": s["text"], "locator": {"hash": saved["hash"], "page": 1, "box": s["box"]}}
                 for clause, s in zip((CLOSING, OPENING), hidden))


EXCERPT = "Bid security of Rs 25,000 shall be furnished as a bank guarantee valid for ninety days from closing."
HINDI_EXCERPT = "अंतिम दिनांक ३०/११/२०२६ तक राशि जमा करें"

# ---------------------------------------------------------------- group 3: table recovery

BOQ_HEAD = ["Item", "Description", "Qty", "Unit", "Rate"]
SPLIT_PAGE_1 = [["1", "Earthwork in excavation", "120", "m3", "450.00"],
                ["2", "Reinforcement steel", "800", "kg", "62.50"],
                ["3", "Excavation in hard rock", None, None, None]]
SPLIT_PAGE_2 = [["3", "including disposal", "40", "m3", "350.00"],
                ["4", "Plain cement concrete", "45", "m3", "5200.00"]]
WIDTHS = [40, 160, 60, 40, 80]


def read_grids(grids):
    """R33 Draw each grid on its own page of one PDF and read the pages back with the PDF reader."""
    from tables.fixtures import grid
    drawn = [grid(matrix, **options) for matrix, options in grids]
    saved = pdf_request([{k: v for k, v in d.items() if k != "box"} for d in drawn], page_budget=len(drawn)+1)
    with bind(saved["source"]):
        pages = [extract_page(saved["hash"], n) for n in range(1, len(drawn)+1)]
    return saved["hash"], pages, [d["box"] for d in drawn]


def narrow_table(qty_width=80):
    """R33.11 Unit, quantity and rate side by side; the change narrows the quantity column."""
    matrix = [["Item", "Description", "Unit", "Qty", "Rate"],
              ["1", "Excavation", "m3", "1,250.000", "450.00"],
              ["2", "Steel", "kg", "8,000.000", "62.50"],
              ["3", "Concrete", "m3", "450.000", "5,200.00"]]
    return read_grids([(matrix, dict(ruled=False, widths=[30, 110, 40, qty_width, 70]))])


def tax_table(tax_span=3):
    """R33.12 A merged Tax heading over CGST, SGST and Cess; the change shortens it by one column."""
    top = ["Item", "Qty", "Tax", None, None, "Total"]
    merges = [(1, 1, 2, 1), (1, 2, 2, 1), (1, 3, 1, tax_span), (1, 6, 2, 1)]
    matrix = [top, [None, None, "CGST", "SGST", "Cess", None], ["1", "5", "9.00", "9.00", "1.00", "119.00"]]
    return read_grids([(matrix, dict(merges=merges, widths=[60, 60, 70, 70, 70, 80]))])


def split_table(continuation_item="3", repeat_mid=False):
    """R33.13 A row split across two pages under a repeated heading; the change renumbers the continuation."""
    second = [[continuation_item, *SPLIT_PAGE_2[0][1:]], SPLIT_PAGE_2[1]]
    first = [SPLIT_PAGE_1[0], BOQ_HEAD, *SPLIT_PAGE_1[1:]] if repeat_mid else SPLIT_PAGE_1
    return read_grids([([BOQ_HEAD, *first], dict(ruled=False, widths=WIDTHS)),
                       ([BOQ_HEAD, *second], dict(ruled=False, widths=WIDTHS))])


def unit_tables(backfill_unit="m3"):
    """R33.14 A unit column table plus a table whose unit sits in the quantity heading."""
    rows = [["1", "Earthwork", "120", "m3", "450.00"], ["2", "Backfill", "60", backfill_unit, "180.00"],
            ["3", "Binding wire", "15", "kg", "95.00"]]
    headed = [["Item", "Description", "Qty (cum)", "Rate"], ["5", "Sand filling", "30", "210.00"]]
    return read_grids([([BOQ_HEAD, *rows], dict(ruled=False, widths=WIDTHS)),
                       (headed, dict(ruled=False, widths=[40, 160, 70, 80]))])

# ---------------------------------------------------------------- group 4: spreadsheet reading

def _xml_text(text):
    from xml.sax.saxutils import escape
    return escape(text)


def text_cell(ref, text):
    return f'<c r="{ref}" t="inlineStr"><is><t>{_xml_text(text)}</t></is></c>'


def formula_cell(ref, formula, cache=None):
    return f'<c r="{ref}"><f>{formula}</f>' + (f"<v>{cache}</v>" if cache is not None else "") + "</c>"


def _cells(row_number, values, start="A"):
    from workbook.fixtures import num
    out = ""
    for i, value in enumerate(values):
        ref = f"{chr(ord(start)+i)}{row_number}"
        if value is None:
            continue
        out += num(ref, value) if isinstance(value, (int, float)) or (
            isinstance(value, str) and value.replace(".", "", 1).isdigit()) else text_cell(ref, value)
    return out


def xlsx(sheets):
    """R33 Deterministic OOXML from (name, rows, options) with rows as (number, values, attributes)."""
    from workbook.fixtures import package, row, sheet
    parts = []
    for name, rows, options in sheets:
        xml = "".join(row(n, _cells(n, values, options.get("start", "A")) + options.get("extra", {}).get(n, ""), attrs)
                      for n, values, attrs in rows)
        parts.append((name, options.get("state", "visible"), sheet(xml, options.get("prefix", ""))))
    return package(parts)


SCHEDULE_HEAD = ["Item", "Description", "Qty", "Rate", "Amount"]


def two_schedules(moved=False):
    """R33.16 Two schedules on two sheets; the change moves the second one to H20 with a stale dimension."""
    first = [(1, SCHEDULE_HEAD, ""), (2, ["1", "Earthwork", "120", "450.00", "54000.00"], ""),
             (3, ["2", "Backfill", "60", "180.00", "10800.00"], "")]
    second_rows = [(1, SCHEDULE_HEAD, ""), (2, ["1", "Kerb", "12", "450.00", "5400.00"], "")]
    options = {}
    if moved:
        second_rows = [(n+19, values, a) for n, values, a in second_rows]
        options = {"start": "H", "prefix": '<dimension ref="A1:E3"/>'}
    return xlsx([("Schedule A", first, {}), ("Schedule B", second_rows, options)])


def subtotal_sheet(hide=False):
    """R33.17 Two work items around a subtotal row; the change hides the subtotal."""
    rows = [(1, SCHEDULE_HEAD, ""), (2, ["1", "Earthwork", "120", "450.00", "54000.00"], ""),
            (3, [None, "Subtotal", None, None, "54000.00"], ' hidden="1"' if hide else ""),
            (4, ["2", "Backfill", "60", "180.00", "10800.00"], ""),
            (5, [None, "Total", None, None, "64800.00"], "")]
    return xlsx([("BOQ", rows, {})])


def formula_sheet(cache_b4=True):
    """R33.18 Two formulas with cached results; the change deletes one cache."""
    extra = {4: formula_cell("B4", "B2+B3", "12" if cache_b4 else None), 5: formula_cell("B5", "B2*2", "10")}
    rows = [(1, ["Name", "Value"], ""), (2, ["Base", "5"], ""), (3, ["Extra", "7"], ""),
            (4, ["Sum"], ""), (5, ["Double"], "")]
    return xlsx([("Calc", rows, {"extra": extra})])


def verification(sha, cell, formula, cached, sheet="Calc"):
    """R33.18 A synthetic manual check that a cached result was confirmed for these exact bytes."""
    return {"sha256": sha, "sheet": sheet, "cell": cell, "formula": formula, "cached": cached,
            "checked_by": "synthetic-reviewer"}


def scaled_sheet(civil="₹1.20 lakh"):
    """R33.19 Estimates printed with a lakh scale; the change drops the label from one cell."""
    rows = [(1, ["Component", "Estimate"], ""), (2, ["Civil", civil], ""), (3, ["Electrical", "₹3.45 lakh"], "")]
    return xlsx([("Estimate", rows, {})])


def twin_d8(summary="43.75"):
    """R33.20 Cell D8 on two worksheets; the change gives the second sheet a different value."""
    return xlsx([("Rates", [(8, [None, None, None, "43.75"], "")], {}),
                 ("Summary", [(8, [None, None, None, summary], "")], {})])

# ---------------------------------------------------------------- group 5: BOQ interpretation

def lot_schedule(restart=False):
    """R33.21 Two lots in one schedule; the change restarts item numbering at 1 under lot 2."""
    second = ("1", "2") if restart else ("3", "4")
    rows = [(1, ["Lot 1 Approach road"], ""), (2, ["Item", "Description", "Qty", "Unit", "Rate"], ""),
            (3, ["1", "Earthwork", "120", "m3", "450.00"], ""), (4, ["2", "Backfill", "60", "m3", "180.00"], ""),
            (5, ["Lot 2 Culvert"], ""), (6, [second[0], "Excavation", "40", "m3", "350.00"], ""),
            (7, [second[1], "Plain cement concrete", "45", "m3", "5200.00"], "")]
    return xlsx([("BOQ", rows, {})])


def kerb_schedule(swap=False):
    """R33.22 Quantity and rate columns; the change swaps the two headed columns."""
    head = ["Item", "Description", "Qty", "Unit", "Rate"]
    rows = [["1", "Kerb", "12", "m", "450.00"], ["2", "Drain", "30", "m", "800.00"]]
    if swap:
        head = ["Item", "Description", "Rate", "Unit", "Qty"]
        rows = [[r[0], r[1], r[4], r[3], r[2]] for r in rows]
    return xlsx([("BOQ", [(1, head, ""), *[(n, r, "") for n, r in enumerate(rows, 2)]], {})])


def rate_schedule(clear=False):
    """R33.23 A fixed zero rate beside a quoted bidder rate; the change clears the bidder rate."""
    rows = [(1, ["Item", "Description", "Qty", "Unit", "Rate", "Rate type"], ""),
            (2, ["1", "Mobilisation", "1", "job", "0", "Fixed"], ""),
            (3, ["2", "Earthwork", "120", "m3", None if clear else "125.00", "Quoted"], ""),
            (4, ["3", "Backfill", "60", "m3", "180.00", "Quoted"], "")]
    return xlsx([("BOQ", rows, {})])


ROUNDING = {"stage": "line", "places": 2, "tolerance": "0.05",
            "citation": "BOQ note 3 (synthetic): line amounts rounded to paise; subtotals within 0.05"}


def rounding_schedule(supplied="150.07"):
    """R33.24 Line-rounded items under a supplied subtotal; the change raises it a paise past tolerance."""
    head = ["Item", "Description", "Qty", "Unit", "Rate", "Amount"]
    rows = [(1, ["Lot 1 Works"], ""), (2, head, ""), (3, ["1", "Item A", "3", "no", "33.335", "100.01"], ""),
            (4, ["2", "Item B", "1", "no", "50.005", "50.01"], ""), (5, [None, "Subtotal", None, None, None, supplied], ""),
            (6, ["Lot 2 Works"], ""), (7, head, ""), (8, ["1", "Item C", "2", "no", "10.00", "20.00"], ""),
            (9, [None, "Subtotal", None, None, None, "20.00"], "")]
    return xlsx([("BOQ", rows, {})])


def notice_page_estimates():
    """R33.25 A searchable notice page printing both lot estimates (synthetic)."""
    spec = dict(runs=[(60, 720, f"Notice {NOTICE} (synthetic)"),
                      (60, 700, "Lot 1 estimated cost ₹12,50,000 excluding GST"),
                      (60, 680, "Lot 2 estimated cost ₹8,40,000 excluding GST")])
    saved = pdf_request([spec])
    with bind(saved["source"]):
        return saved["hash"], extract_page(saved["hash"], 1)


def estimate_summary(lot1="1250000.00"):
    """R33.25 BOQ summary with an estimate column per lot; the change raises lot 1 only."""
    rows = [(1, ["Lot", "Description", "Estimated amount (₹)", "Tax basis"], ""),
            (2, ["1", "Approach road", lot1, "excluding GST"], ""),
            (3, ["2", "Culvert", "840000.00", "excluding GST"], "")]
    return xlsx([("Summary", rows, {})])


def bidder_schedule():
    """R33-5 A schedule whose only price column is the bidder's, left blank as issued."""
    rows = [(1, ["Lot 1 Approach road"], ""), (2, ["Item", "Description", "Qty", "Unit", "Rate (to be quoted)", "Amount"], ""),
            (3, ["1", "Earthwork", "120", "m3", None, None], ""), (4, ["2", "Backfill", "60", "m3", None, None], ""),
            (5, [None, "Subtotal", None, None, None, None], "")]
    return xlsx([("BOQ", rows, {})])
