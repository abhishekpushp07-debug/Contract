"""Make passive test PDFs. The generated layouts have geometry, no target text."""
from math import radians, tan

from pdftext.fixtures import request as pdf_request
from .glyphs import ALPHABET, HEIGHT, WIDTH
from .worker import locate


def _letters(word):
    while word:
        piece = next((word[:k] for k in (3, 2, 1) if word[:k] in ALPHABET), None)
        if not piece:
            raise ValueError("Unknown test glyph")
        yield piece
        word = word[len(piece):]


def scan(lines, *, kinds=None, width=360, x=16, y=16, points=None, upside_down=False,
         skew=0, obscure=None, blend=None, border=0, ink=0, overlay=None):
    """Paint text in fixed cells. Damage addresses use zero-based line, word and cell."""
    height = y+32*len(lines)+16
    if not (0 < len(lines) <= 32 and 0 <= skew <= 2 and 4 <= width <= 2000
            and 0 <= y < height <= 2000 and 0 <= x < width and width*height <= 1_000_000):
        raise ValueError("Invalid test canvas")
    pixels = bytearray(b"\xff"*(width*height))
    regions, marks = [], []
    for i, line in enumerate(lines):
        left, top = x, y+32*i
        words = []
        for j, word in enumerate(line.split()):
            start = left
            for k, c in enumerate(_letters(word)):
                if left+WIDTH > width:
                    raise ValueError("Line exceeds canvas")
                glyph = ALPHABET[c]
                for pos, value in enumerate(glyph):
                    xx = left+pos%WIDTH
                    yy = top+pos//WIDTH+round(tan(radians(skew))*xx)
                    if (i, j, k) == obscure:
                        value = 0  # opaque ink covering the complete glyph
                    elif blend and (i, j, k) == blend[:3] and ALPHABET[blend[3]][pos] != value:
                        value = blend[4]
                    pixels[yy*width+xx] = ink if value == 0 else value
                left += WIDTH
            words.append(dict(box=[start, top, left, top+HEIGHT]))
            left += WIDTH
        regions.append(dict(kind=kinds[i] if kinds else "paragraph", words=words))
    if overlay:
        left, top = regions[0]["words"][-1]["box"][:2]
        left += WIDTH
        if overlay == "stamp":
            # A grey, framed OK stamp straddles the first two numerals.
            for xx in range(WIDTH*2):
                for yy in range(HEIGHT+4):
                    frame = xx in (0, WIDTH*2-1) or yy in (0, HEIGHT+3)
                    if frame or (2 <= yy < HEIGHT+2 and
                                 ALPHABET["OK"[xx//WIDTH]][(yy-2)*WIDTH+xx%WIDTH] == 0):
                        pixels[(top-7+yy)*width+left+xx] = 139
            box = [left, top-7, left+2*WIDTH, top+HEIGHT-3]
        elif overlay == "handwriting":
            # Two hand-drawn loops over a printed digit.
            for row, pair in enumerate([(6,8),(4,9),(3,10),(3,10),(4,9),(5,8),(6,7),
                                        (5,8),(4,9),(3,10),(2,10),(2,9),(3,9),(4,8),(5,7),(6,6)]):
                for offset in pair:
                    start = (top+row)*width+left+offset
                    pixels[start:start+2] = bytes([76, 76])
            box = [left+2, top, left+12, top+16]
        else:
            raise ValueError("Unknown mark")
        marks.append(dict(kind=overlay, box=box))
    if border:
        for row in range(height):
            for column in range(width):
                if min(row, height-row-1, column, width-column-1) < border:
                    pixels[row*width+column] = 0
    if upside_down:
        pixels.reverse()
    span = points or width
    media = [0, 0, max(612, span), max(792, height)]
    return (dict(media=media, image=(0, 0, span, height, width, height, bytes(pixels))),
            dict(regions=regions, marks=marks))


def request(scans, *, locale="hi-IN", revisions=None, select=None):
    """Build a synthetic input for recognise(**request(...)) and the local CLI."""
    pages, layouts = zip(*scans)
    image = pdf_request(list(pages))
    image["pages"] = [dict(layout, page=i) for i, layout in enumerate(layouts, 1)
                      if select is None or i in select]
    if revisions:
        image["revisions"] = revisions
    return dict(page_image=image, locale=locale)


def fixture(n):
    if type(n) is not int or not 1 <= n <= 26:
        raise ValueError("Unknown OCR example")

    def single(line, kind="paragraph", **options):
        return request([scan([line], kinds=[kind], **options)])

    if n == 1:
        return single("BIDS", width=1200, points=720)
    if n == 2:
        return single("BID SUBMISSION DATE", skew=2)
    if n == 3:
        return single("NOTICE", "heading", upside_down=True)
    if n == 4:
        return single("CLOSE 30/11/2026", "deadline", overlay="stamp")
    if n == 5:
        return request([scan(["निविदा जमा समय", "SCHEDULE  A1  B2"], kinds=["paragraph", "table"])])
    if n == 6:
        return single("निविदा जमा समय अंतिम दिनांक")
    if n == 7:
        return single("PART A19 B24 X7", "table")
    if n == 8:
        return single("३०")
    if n == 9:
        return single("५", blend=(0, 0, 0, "६", 128))
    if n == 10:
        return request([scan(["15:00"], kinds=["deadline"], blend=(0, 0, 1, "8", 124))],
                       revisions=["V1", "V2"])
    if n == 11:
        data = single("ABCDXFGHIJ")
        data["page_image"]["pages"][0]["truth"] = "ABCDEFGHIJ"
        return data
    if n == 12:
        data = request([scan(["₹100", "₹200", "₹350", "₹400", "₹500"], kinds=["amount"]*5)])
        regions = data["page_image"]["pages"][0]["regions"]
        for i, label in enumerate(("fee", "security", "EMD", "tax", "estimate"), 1):
            regions[i-1].update(label=label, reference=f"₹{i*100}")
        return data
    if n == 13:
        return single("BID 12", border=4)
    if n == 14:
        return single("SUBMIT 15:00", "deadline", overlay="handwriting")
    if n == 15:
        # A hostile PDF declares a huge scan and supplies a truncated sample stream.
        return request([(dict(image=(0, 0, 100, 100, 8001, 5000, b"x")), dict(regions=[]))])
    if n == 16:
        return request([scan(["NOTICE २"])], revisions=["V1", "V2"])
    if n == 17:
        return single("राशि", x=40, y=60)
    if n == 18:
        return single("30 Nov 05:00", "deadline", blend=(0, 2, 1, "8", 128))
    if n == 19:
        return single("₹100,000", "amount")
    if n == 20:
        return single("धरोहर राशि EMD")
    if n == 21:
        return single("TENDER", ink=217)
    if n == 22:
        data = request([scan(["NOTICE"])], revisions=["caller"])
        image = data["page_image"]
        word = image["pages"][0]["regions"][0]["words"][0]
        word["readings"] = [dict(model="offline", revision="V3", citation="Synthetic empty response",
                                 locator=locate(image, 1, word["box"]), raw="", score_bp=0)]
        return data
    if n == 23:
        return request([scan([f"PAGE {i}"], ink=216 if i == 4 else 0) for i in range(1, 13)])
    if n in (24, 25):
        data = single("08" if n == 24 else "08:00", "deadline", blend=(0, 0, 1, "5", 124))
        image = data["page_image"]
        word = image["pages"][0]["regions"][0]["words"][0]
        word["correction"] = dict(reviewer="reader-2", prior="05" if n == 24 else "05:00",
                                  corrected="08" if n == 24 else "08:00", revision="V1",
                                  citation="Synthetic check of faint strokes", locator=locate(image, 1, word["box"]))
        return data
    pages = [scan(["NOTICE"]) for _ in range(3)] + [scan(["FIRST", "SECOND"]), scan(["THIRD"])]
    return request(pages, select=[4, 5])
