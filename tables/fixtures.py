"""Draw synthetic schedules as actual PDF text and rule operations."""
from pdftext import Reader
from pdftext.fixtures import request as pdf_request


def _ranges(active):
    start = None
    for i, value in enumerate([*active, False]):
        if value and start is None:
            start = i
        if not value and start is not None:
            yield start, i
            start = None


def grid(matrix, *, merges=(), left=60, top=680, widths=None, height=32, ruled=True,
         above=(), below=(), offsets=None):
    """Return a page drawing and selection. Merge and offset indexes start at one."""
    n, m = len(matrix), len(matrix[0])
    widths = widths or [480//m]*m
    if len(widths) != m or any(len(row) != m for row in matrix):
        raise ValueError("Use a rectangular matrix")
    xs = [left]
    for step in widths:
        xs.append(xs[-1]+step)
    ys = [top-height*i for i in range(n+1)]
    vertical = [[True]*n for _ in xs]
    horizontal = [[True]*m for _ in ys]
    occupied = set()
    for row, col, h, w in merges:
        if not (row >= 1 and col >= 1 and h >= 1 and w >= 1 and row+h <= n+1 and col+w <= m+1):
            raise ValueError("Merge outside table")
        for i in range(row-1, row+h-1):
            for j in range(col-1, col+w-1):
                if (i, j) in occupied or ((i, j) != (row-1, col-1) and matrix[i][j] is not None):
                    raise ValueError("Covered cells must be blank and disjoint")
                occupied.add((i, j))
                if i >= row:
                    horizontal[i][j] = False
                if j >= col:
                    vertical[j][i] = False
    lines = []
    if ruled:
        for x, segments in zip(xs, vertical):
            lines.extend((x, ys[a], x, ys[b]) for a, b in _ranges(segments))
        for y, segments in zip(ys, horizontal):
            lines.extend((xs[a], y, xs[b], y) for a, b in _ranges(segments))
    runs = [(left+3, top+6+15*i, text) for i, text in enumerate(reversed(above))]
    for i, row in enumerate(matrix):
        for j, text in enumerate(row):
            if text is not None:
                parts = str(text).split("\n")
                x = xs[j]+3+(offsets or {}).get((i+1, j+1), 0)
                y = ys[i]-height//2-3+6*(len(parts)-1)
                runs.extend((x, y-12*k, line) for k, line in enumerate(parts))
    runs.extend((left+3, ys[-1]-12-15*i, text) for i, text in enumerate(below))
    box = [left-2, ys[-1]-2-15*len(below), xs[-1]+2, top+2+15*len(above)]
    return dict(runs=runs, lines=lines, box=box)


def request(pages, *, start=1, **options):
    """Create checked PDF fixture evidence, with optional preceding cover leaves."""
    covers = [dict(runs=[(70, 625, f"Cover {i}")]) for i in range(1, start)]
    regions = [dict(page=n, box=d["box"]) for n, d in enumerate(pages, start)]
    drawings = [{k: v for k, v in page.items() if k != "box"} for page in pages]
    return pdf_request(covers+drawings, regions=regions, **options)


def fixture(n):
    if type(n) is not int or not 1 <= n <= 26:
        raise ValueError("Unknown table example")

    def single(matrix, **options):
        return request([grid(matrix, **options)])

    merged = [(1, 1, 1, 2)]
    standard = [["Item", "Qty"], ["Tile", "5"]]
    if n == 1:
        return single([["Item", "Qty", "Unit"], ["Tiles", "21", "m²"]])
    if n == 2:
        return single([["Qty A", "Qty B", "Qty C"], ["4", "2", "8"], ["7", "3", "9"]], ruled=False)
    if n == 3:
        return single([["Package A", None], ["Quantity", "Rate"], ["7", "46.50"]], merges=merged)
    if n == 4:
        return single([["Item", "Rate"], ["Sand", "420"]], above=["Schedule II"])
    if n == 5:
        return single([["Rate", None], ["Supply", "Installation"], ["210", "65"]], merges=merged)
    if n == 6:
        return single([["Package", "Item"], ["Lot 7", "Saw"], [None, "Cable"], [None, "Switch"]],
                      merges=[(2, 1, 3, 1)])
    if n == 7:
        return single([["Code", "Sr.No"], ["4002", "09"]])
    if n in (8, 9):
        marker = ["continued from 2"] if n == 8 else []
        return request([grid(standard), grid([["Item", "Qty"], ["Pipe", "6"]], above=marker)],
                       start=2 if n == 8 else 1)
    if n == 10:
        return single([["Item", "Unit"], [None, "m²"]])
    if n == 11:
        return single([["Item", "Amount"], ["Cement", "80"], ["Sand", "45"], ["Subtotal", "125"]])
    if n == 12:
        return single([["Sr.No", "Description"], ["7", "Supply and..."], ["8", "Remove debris"]])
    if n == 13:
        return single([["Package", "Deposit"], ["X9", "₹5000*"]], below=["* Exempt for registered MSMEs"])
    if n == 14:
        return request([grid([["Sr.No", "Description"], ["6", "Excavate and..."]]),
                        grid([["Sr.No", "Description"], ["6 (cont.)", "backfill"]], above=["continued from 1"])])
    if n == 15:
        return single([["Qty", "Rate"], ["0", None]])
    if n == 16:
        return request([grid([["Lot", "Amount", "Adjacent lot"], ["West", "630", "East"]],
                             left=50, widths=[160, 40, 160])], start=2)
    if n == 17:
        first = grid([["Lot A-01", None], ["Item", "Qty"], ["Tap", "8"]], merges=merged)
        second = grid([["Item", "Qty"], ["Valve", "7"]], top=500)
        for key in ("lines", "runs"):
            first[key].extend(second[key])
        return request([first])
    if n == 18:
        return single([["Package A", None], ["Item", "EMD"], ["Pipe", "800"],
                       ["Package B", None], ["Item", "EMD"], ["Pipe", "900"]],
                      merges=merged+[(4, 1, 1, 2)])
    if n == 19:
        return single([["Item", "Description"], ["4", "Remove debris\nand dispose"]])
    if n == 20:
        data = single([["Bidder", "Package A", "Package B", None], [None, "EMD", "EMD", "Fee"],
                       ["F", "2400", None, "50"]], merges=[(1, 1, 2, 1), (1, 3, 1, 2)])
        page = Reader(data["source"]).extract_page(data["hash"], 1)
        run = next(s for s in page["spans"] if s["text"] == "2400")
        l, b, r, t = run["box"]
        data["ocr"] = [dict(page=1, scope_id=page["scope_id"], span=run["id"], text="2400",
                            box=[l+120, b, r+120, t])]
        return data
    if n == 21:
        return single([["Sr.No", "Rate"]]+[[str(i), str(i*4)] for i in range(1, 12)],
                      below=["Total rows: 12"])
    if n == 22:
        return single([["Lot", "Amount"], ["Z", "350"]], offsets={(2, 2): -12})
    if n == 23:
        return single([["Sr.No", "EMD"], ["1", "120"], ["2", "240"], ["3", "360"]])
    if n == 24:
        return request([grid(standard)], schema="V2", compare_v1=True)
    if n == 25:
        from .decoder import build_table
        data = single([["Item", "Rate"], ["Brass", "57"]])
        locator = build_table(data)["cells"][3]["locator"]
        data["edits"] = [dict(locator=locator, before="57", after="51", reviewer="reviewer-7",
                              reason="Checked priced schedule", at="2026-04-07T12:55:00Z")]
        return data
    return single([["Sr.No", "EMD"]]+[[str(i), str(100+i)] for i in range(1, 11)],
                  offsets={(4, 2): -12, (10, 2): -12})
