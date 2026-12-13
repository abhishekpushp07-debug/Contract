"""Generate complete passive PDF examples and fictional offline review evidence."""
from hashlib import sha256

from ingestion import replay as classify
from ingestion.fixtures import example
from inspection.fixtures import panel, _stream


def _assemble(objects):
    data = bytearray(b"%PDF-1.5\n%\xe2\xe3\xcf\xd3\n")
    index = [b"0000000000 65535 f \n"]
    for n, item in enumerate(objects, 1):
        index.append(b"%010d 00000 n \n" % len(data))
        data.extend(b"%d 0 obj\n" % n + item + b"\nendobj\n")
    xref = len(data)
    data.extend(b"xref\n0 %d\n" % len(index) + b"".join(index))
    data.extend(b"trailer\n<< /Root 1 0 R /Size %d >>\nstartxref\n%d\n%%%%EOF" % (len(index), xref))
    return bytes(data)


def _font(objects):
    """Embedded Type 3 digits and currency signs with a deliberately sparse CMap."""
    # Glyph 17 draws a 4, glyphs 18 and 19 both draw a rupee sign.
    four = b"80 20 m 20 20 l 62 75 l 62 0 l S"
    rupee = (b"20 75 m 75 75 l 20 60 m 75 60 l 20 75 m 70 75 70 37 20 37 c "
             b"59 0 l S")
    ge = b"20 75 m 75 46 l 20 17 l 20 6 m 75 6 l S"
    for path in (four, rupee, ge):
        objects.append(_stream(b"1 0 0 -1 1 1 d1 q .01 0 0 .01 0 0 cm 6 w " + path + b" Q"))
    objects.append(_stream(b"""/CIDInit /ProcSet findresource begin
12 dict begin
begincmap
/CIDSystemInfo << /Registry (Local) /Ordering (Example) /Supplement 0 >> def
/CMapName /Example def
/CMapType 2 def
1 begincodespacerange
<00> <FF>
endcodespacerange
3 beginbfchar
<11> <0034>
<13> <20B9>
<14> <2265>
endbfchar
endcmap
CMapName currentdict /CMap defineresource pop
end end"""))
    objects.append(b"""<< /Type /Font /Subtype /Type3 /FontBBox [0 -1 1 1]
/FontMatrix [1 0 0 1 0 0] /FirstChar 17 /LastChar 20 /Widths [1 1 1 1]
/Encoding << /Type /Encoding /Differences [17 /four /rupee /rupee /greaterequal] >>
/CharProcs << /four 4 0 R /rupee 5 0 R /greaterequal 6 0 R >>
/Resources << >> /ToUnicode 7 0 R >>""")


def _show(x, y, text, *, size=10, turn=0, font="F1", hidden=False):
    transform = {0: "1 0 0 1", 90: "0 1 -1 0", 180: "-1 0 0 -1", 270: "0 -1 1 0"}
    ops = [f"q BT {transform[turn % 360]} {x} {y} Tm"]
    if hidden:
        ops.append("3 Tr")
    if isinstance(text, bytes):
        pieces = [(font, text)]
    else:
        pieces = []
        for letter in text:
            special = {"₹": 19, "≥": 20}.get(letter)
            face = "Mark" if special else font
            if not pieces or pieces[-1][0] != face:
                pieces.append((face, bytearray()))
            pieces[-1][1].extend(bytes([special]) if special else letter.encode("cp1252"))
    for face, content in pieces:
        ops.append(f"/{face} {size} Tf <{content.hex()}> Tj")
    return " ".join([*ops, "ET Q"]).encode()


def pdf(pages):
    """Build an uncompressed two-level page tree, with optional scans and rules."""
    if not 1 <= len(pages) <= 256:
        raise ValueError("Use 1–256 physical leaves")
    objects = [None, None, b"<< /Type /Font /Subtype /Type1 /BaseFont /Courier /Encoding /WinAnsiEncoding >>"]
    _font(objects)
    # Split the tree into two branches and put inherited resources on the parent.
    split = (len(pages)+1)//2
    groups = [pages[:split], pages[split:]]
    roots, labels = [], []
    i = 0
    for group in filter(bool, groups):
        objects.append(None)
        branch = len(objects)
        roots.append(f"{branch} 0 R")
        kids = []
        for spec in group:
            props, commands = [], []
            if "label" in spec:
                label = spec["label"]
                labels.append(f"{i} << /P <{label.encode('ascii').hex()}> >>")
            elif i == 0:
                labels.append("0 << /S /D >>")
            elif "label" in pages[i-1]:
                labels.append(f"{i} << /S /D /St {i+1} >>")
            props.append("/Rotate " + str(spec.get("rotation", 0)))
            for name, field in (("MediaBox", "media"), ("CropBox", "crop")):
                if field in spec:
                    props.append(f"/{name} [" + " ".join(map(str, spec[field])) + "]")
            if "image" in spec:
                x, y, w, h, pw, ph, samples = spec["image"]
                image = (f"/Type /XObject /Subtype /Image /Width {pw} /Height {ph} "
                         "/ColorSpace /DeviceGray /BitsPerComponent 8")
                objects.append(_stream(samples, image.encode()))
                props.append(f"/Resources << /Font << /F1 3 0 R /Mark 8 0 R >> /XObject << /Scan {len(objects)} 0 R >> >>")
                commands.append(f"q {w} 0 0 {h} {x} {y} cm /Scan Do Q".encode())
            for x1, y1, x2, y2 in spec.get("lines", []):
                commands.append(f"{x1} {y1} m {x2} {y2} l S".encode())
            for run in spec.get("runs", []):
                commands.append(_show(**run) if isinstance(run, dict) else _show(*run))
            if "extra" in spec:
                commands.append(spec["extra"])
            if commands:
                objects.append(_stream(b"\n".join(commands)))
                props.append(f"/Contents {len(objects)} 0 R")
            objects.append((f"<< /Type /Page /Parent {branch} 0 R " + " ".join(props) + " >>").encode())
            kids.append(f"{len(objects)} 0 R")
            i += 1
        objects[branch-1] = (f"<< /Type /Pages /Parent 2 0 R /Count {len(group)} /Kids ["
                             + " ".join(kids) + "] >>").encode()
    label_tree = (" /PageLabels << /Nums [" + " ".join(labels) + "] >>"
                  if any("label" in item for item in pages) else "")
    objects[0] = ("<< /Type /Catalog /Pages 2 0 R" + label_tree + " >>").encode()
    objects[1] = (f"<< /Type /Pages /Count {len(pages)} /Kids [" + " ".join(roots)
                  + "] /MediaBox [0 0 612 792] /Resources << /Font << /F1 3 0 R /Mark 8 0 R >> >> >>").encode()
    return _assemble(objects)


def source(body, *, name="Terms.pdf", readers=("pdf", "review", "ocr"), page_budget=5):
    """Synthetic C051 input with a manual clearance receipt for each uncertain job."""
    saved = example(panel(body, name), readers=readers, page_budget=page_budget)
    jobs = classify(saved)["jobs"]
    saved["manifest"]["terminal"] = [
        dict(job_id=job["job_id"], outcome="done", at="2026-04-07T12:30:00Z",
             citation="Example manual check for bounded PDF reading")
        for job in jobs if job["reader"] == "review"]
    return saved


def request(pages, *, page_budget=5, **options):
    body = pdf(pages)
    return dict(source=source(body, page_budget=page_budget), hash=sha256(body).hexdigest(), **options)


def fixture(n):
    if type(n) is not int or not 1 <= n <= 26:
        raise ValueError("Unknown PDF example")

    def leaves(count):
        return [dict(runs=[(40+2*i, 620-5*i, f"Section {i}")]) for i in range(1, count+1)]

    def single(*runs, **opts):
        return request([dict(runs=runs, **opts)])

    if n == 1:
        pages = leaves(4)
        pages[1] = {}
        return request(pages)
    if n in (2, 3):
        pages = leaves(6)
        for i, label in enumerate(("i", "ii", "iii", "iv"), 2):
            pages[i]["label"] = label
            pages[i]["runs"].append((300, 25, label))
        page = 5 if n == 2 else 6
        return request(pages, quote=dict(page=page, text=f"Section {page}"))
    if n == 4:
        return request([dict(rotation=90, runs=[dict(x=80, y=96, text="Lease", turn=90)])],
                       quote=dict(page=1, text="Lease"))
    if n == 5:
        return single((74, 624, "Survey"), crop=[24, 24, 588, 768])
    if n == 6:
        return single(dict(x=72, y=650, text=b"\x11", font="Mark"))
    if n == 7:
        return single((40, 500, "Fee "), dict(x=64, y=500, font="Mark", text=b"\x12"), (74, 500, "500"))
    if n == 8:
        return single((40, 640, "Bid"), (348, 640, "Tender"), (40, 624, "deadline"), (348, 624, "value"))
    if n == 9:
        return single((40, 650, "3. Scope"), (40, 580, "4. Term"))
    if n == 10:
        return single((40, 500, "Eligibility"), dict(x=40, y=500, text="Eligibility", hidden=True))
    if n == 11:
        pages = leaves(7)
        for leaf in pages[1:]:
            leaf["runs"].append((45, 760, "Eligibility conditions"))
        return request(pages)
    if n == 12:
        pages = leaves(10)
        for i, leaf in enumerate(pages, 1):
            leaf["runs"] = [(400, 55, f"Rate {i}"), (454, 28, f"{i}/10")]
        return request(pages)
    if n == 13:
        return single((40, 590, "Paint and/or polish."))
    if n == 14:
        return single((40, 620, "con-"), (40, 605, "tractor"))
    if n == 15:
        return single((40, 620, "suplly"))
    if n == 16:
        return request([dict(runs=[(84, 450, "bid  security")])], quote=dict(page=1, text="bid security"))
    if n == 17:
        return request([dict(runs=[(40, 580, "30 Nov "), (82, 580, "2026")])],
                       quote=dict(page=1, text="30 Nov 2026"))
    if n == 18:
        pages = leaves(8)
        pages[6] = {}
        return request(pages)
    if n == 19:
        return single((540, 342, "Tenure"), crop=[40, 20, 565, 760])
    if n == 20:
        # A tiny raster schedule with borders, divisions and entries.
        grid = bytes(0 if x % 12 == 0 or y % 7 == 0 or (x % 12 in (4, 5) and 2 <= y % 7 <= 4)
                     else 255 for y in range(15) for x in range(37))
        return single((60, 650, "Schedule"), image=(60, 420, 370, 150, 37, 15, grid))
    if n in (21, 22):
        return request(leaves(23)) if n == 21 else request(leaves(7), interrupt_after=4)
    if n == 23:
        pages = leaves(6)
        pages[5] = dict(runs=[dict(x=100, y=600, font="Lost", text="Deposit")])
        return request(pages)
    if n == 24:
        return request([dict(runs=[(70, 510, "sub-"), (70, 494, "mission")])], compare=True)
    if n == 25:
        return request(leaves(10), sample=dict(seed=14, count=2))
    return request([leaves(1)[0], dict(extra=b"BT /F1 10 Tf (Unreadable) Tj")])
