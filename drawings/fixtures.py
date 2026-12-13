"""Fictional drawing sets and deterministic in-memory test archives."""
from base64 import b64decode, b64encode
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import stat
import struct
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZipInfo
import zlib

from inspection.fixtures import PROTECTED, archive, panel, pdf, workbook
from manifest import discover
from manifest.fixtures import review
from transfers.fixtures import add, block, panel as transfer_panel, response
from transfers.report import binding
from .formats import PNG
from .reader import save_checkpoint


def dxf(*labels):
    lines = ["0", "SECTION", "2", "ENTITIES", "0", "LINE", "8", "0",
             "10", "0", "20", "0", "11", "10", "21", "10"]
    for i, text in enumerate(labels):
        lines.extend(["0", "TEXT", "8", "0", "10", "0", "20", str(i), "40", "1", "1", text])
    return ("\n".join(lines) + "\n0\nENDSEC\n0\nEOF\n").encode("ascii")


def png(side):
    def chunk(kind, data):
        return (struct.pack(">I", len(data)) + kind + data +
                struct.pack(">I", zlib.crc32(kind + data)))

    if side not in (8, 12000):
        raise ValueError("Unsupported synthetic size")
    header = struct.pack(">2I5B", side, side, 1, 0, 0, 0, 0)
    compressor = zlib.compressobj()
    blank = bytes(1 + side // 8)
    payload = b"".join(compressor.compress(blank) for _ in range(side)) + compressor.flush()
    return PNG + chunk(b"IHDR", header) + chunk(b"IDAT", payload) + chunk(b"IEND", b"")


def _large():
    # One independently restartable raw DEFLATE block per 100 kB. Reuse
    # C044's chunk-repeat wire format, so the saved evidence stays small.
    prefix = bytes(range(256)) * 4
    segment = prefix + bytes(100000-len(prefix))
    codec = zlib.compressobj(wbits=-15)
    packed = (struct.pack("<BHH", 0, len(prefix), 65535-len(prefix)) + prefix +
              codec.compress(segment[len(prefix):]) + codec.flush(zlib.Z_FULL_FLUSH))
    crc = 0
    for _ in range(80):
        crc = zlib.crc32(segment, crc)
    last = b"\x01\x00\x00\xff\xff"
    stream, central = [], bytearray()
    position = 0
    for path in (b"one.bin", b"two.bin", b"three.bin"):
        meta = struct.pack("<5H3I2H", 20, 0, 8, 0, 33, crc, len(packed)*80+len(last),
                           len(segment)*80, len(path), 0)
        local = b"PK\x03\x04" + meta + path
        central.extend(b"PK\x01\x02\x14\x03" + meta + struct.pack("<3H2I", 0, 0, 0, 0, position) + path)
        stream.extend([(local, 1), (packed, 40), (packed, 40), (last, 1)])
        position += len(local) + len(packed)*80 + len(last)
    end = struct.pack("<4s4H2IH", b"PK\x05\x06", 0, 0, 3, 3, len(central), position, 0)
    stream.append((bytes(central)+end, 1))
    body = b"".join(data*copies for data, copies in stream)
    saved = panel(body, "three.zip", verify="all", limits=dict(expanded_bytes=20_000_000))
    saved["transfer"]["steps"][0]["response"]["chunks"] = [
        block(data, 10, copies) for data, copies in stream]
    return saved


def _annexure():
    # Rebuild both sides of the locator binding for a lettered lot.
    transfer = transfer_panel("zip")
    locator = transfer["locator"]
    manifest = locator["manifest"]
    event = manifest["invitation"]["events"][0]
    event["add"][0]["label"] = "Group A"
    event["expected"][0] = "A"
    event["evidence"]["sha256"] = sha256(b"Group A\nGroup 2\n").hexdigest()
    for page, before, after in [(manifest["details"][0], b"Group 1", b"Group A"),
                                (locator["history"][0]["detail"], b'lot="1"', b'lot="A"')]:
        capture = page["capture"]
        body = b64decode(capture["body_b64"]).replace(before, after)
        capture.update(body_b64=b64encode(body).decode(), sha256=sha256(body).hexdigest())
    del manifest["reviews"]
    doc = discover(manifest, select="A")["documents"][0]
    manifest["reviews"] = [review(doc)]
    locator.update(lot="A", document_id=doc["document_id"], revision_id=doc["revision_id"])
    transfer["grant"]["binding"] = binding(locator, 1)
    package = archive([("annexure/drawings.zip", archive([("plan.pdf", pdf())]))])
    add(transfer, response(package, mime="application/zip"))
    return dict(transfer=transfer, name="lot-A.zip", verify="all")


def synthetic_editions():
    """Two independent synthetic deliveries for an inventory reconciliation."""
    for edition, total, selected in (("initial", 30, 8), ("revision", 72, 5)):
        entries = [(f"boq/{i}.xlsx", workbook((f"{edition}-{i}",)))
                   for i in range(1, selected+1)]
        entries += [(f"wing-{i}/plan.pdf", pdf()) for i in range(selected+1, total+1)]
        yield panel(archive(entries), edition+".zip", verify=list(range(1, selected+1)))


def fixture(n):
    if type(n) is not int or n not in range(1, 27):
        raise ValueError("Unknown example")
    sample = pdf()

    def saved(entries, **options):
        return panel(archive(entries), "drawings.zip", verify="all", **options)

    if n == 1:
        return saved([("z.pdf", sample), ("a.pdf", pdf(2))])
    if n in (2, 3):
        return saved([("wingA/plan.pdf", sample), ("wingB/plan.pdf", pdf(2))][:n-1])
    if n == 4:
        return panel(archive([("padding.bin", bytes(4200))], compress=True),
                     "expansion.zip", limits=dict(ratio=100), verify="all")
    if n == 5:
        return _large()
    if n == 6:
        return saved([("../outside.pdf", sample)])
    if n == 7:
        stream = BytesIO()
        with ZipFile(stream, "w") as z:
            item = ZipInfo("drawing-link")
            item.create_system = 3
            item.external_attr = (stat.S_IFLNK | 0o777) << 16
            z.writestr(item, "plan.pdf")
        return panel(stream.getvalue(), "links.zip", verify="all")
    if n in (8, 17, 26):
        path = b"BOQ-1.xlsx" if n == 8 else b"hidden.pdf"
        stream = BytesIO(PROTECTED.replace(b"sample.txt", path))
        if n == 26:
            with ZipFile(stream, "a") as z:
                for i in range(4):
                    item = ZipInfo(f"file{i+1}.pdf")
                    item.create_system = 3
                    z.writestr(item, sample)
        return panel(stream.getvalue(), "locked.zip", verify="all")
    if n == 9:
        return panel(archive([("drawing.pdf", sample), ("rates.xlsx", workbook())]), "list.zip")
    if n == 10:
        return panel(b"Rar!\x1a\x07\x01\x00synthetic opaque body", "set.rar")
    if n == 11:
        data = archive([("drawing.pdf", sample)])
        for depth in range(4, 1, -1):
            data = archive([(f"level-{depth}.zip", data)])
        return panel(data, "level-1.zip", limits=dict(depth=2), verify="all")
    if n == 15:
        return saved([("schedule.idx", b"DRAWING INDEX\nBOQ ITEM 7 CITES D-12\n"),
                      ("D-21.dxf", dxf("DRAWING D-21")), ("north.dxf", dxf("DRAWING D-12"))])
    if n == 16:
        return saved([("index.idx", b"DRAWING INDEX\nEXTERNAL D3.dwg\n")])
    if n == 18:
        return saved([("plan.dxf", dxf("DRAWING D-6", "PREVIEW plan.png")), ("plan.png", png(8))])
    if n == 19:
        return saved([("preview.png", png(12000))], limits=dict(pixels=4_000_000))
    if n == 22:
        data = bytearray(archive([(f"file{i}.pdf", sample) for i in range(1, 4)]))
        data[data.rindex(sample)+1] ^= 1
        return panel(bytes(data), "corrupt.zip", verify="all")
    if n == 23:
        return saved([("plan.pdf", sample)])
    if n == 24:
        return _annexure()
    if n == 25:
        archive_input = saved([(f"sheet{i}.pdf", sample) for i in range(1, 6)])
        with TemporaryDirectory() as root:
            path = Path(root) / "prefix.json"
            save_checkpoint(archive_input, 2, path)
            archive_input["resume"] = json.loads(path.read_text(encoding="utf-8"))
        return archive_input
    labels = {
        12: ("DRAWING D-11",),
        13: ("DRAWING SK/01-A",),
        14: ("DRAWING D-1", "REVISION A", "REVISION B SUPERSEDES A"),
        20: ("DRAWING D-4", "SHEET S1", "SHEET S2"),
        21: ("DRAWING 5", "REVISION C", "REVISION D SUPERSEDES C"),
    }
    return saved([("D-11.DXF" if n == 12 else "plan.dxf", dxf(*labels[n]))])
