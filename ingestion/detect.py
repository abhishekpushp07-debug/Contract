"""Small signature and evidence readers layered over the C046 metadata report."""
from hashlib import sha256
import re
import struct
import zlib

from identity.model import key
from inspection.pdf import _index, Ref

PNG = b"\x89PNG\r\n\x1a\n"
COMPOUND = bytes.fromhex("d0cf11e0a1b11ae1")
CAD = re.compile(r"(?<![\w./\\-])([A-Za-z0-9][A-Za-z0-9_-]{0,63})\.dwg\b", re.I)
ANNEX = re.compile(r"\bAnnexure[ \t]+([A-Za-z0-9][A-Za-z0-9_-]{0,31})\b", re.I)


def _biff(data):
    # One FAT sector, one directory sector and a regular Workbook stream
    # starting with the BIFF8 workbook globals BOF. Never read a mini-stream.
    if not (1536 <= len(data) <= 129 * 512 and len(data) % 512 == 0
            and struct.unpack_from("<4H", data, 26) == (3, 65534, 9, 6)
            and struct.unpack_from("<I", data, 44)[0] == 1):
        return False
    sectors = len(data) // 512 - 1
    fat = struct.unpack_from("<I", data, 76)[0]
    directory = struct.unpack_from("<I", data, 48)[0]
    if max(fat, directory) >= sectors or fat == directory:
        return False
    links = struct.unpack_from("<128I", data, (fat + 1) * 512)
    root = (directory + 1) * 512
    child = struct.unpack_from("<I", data, root + 76)[0]
    if (links[fat] != 0xfffffffd or links[directory] != 0xfffffffe or
            data[root + 66] != 5 or child not in (1, 2, 3)):
        return False
    entry = root + 128 * child
    stream, length = struct.unpack_from("<IQ", data, entry + 116)
    marker = "Workbook\0".encode("utf-16le")
    if (data[entry:entry+len(marker)] != marker or data[entry+64:entry+67] != b"\x12\x00\x02"
            or not 4096 <= length <= sectors * 512):
        return False
    seen = {fat, directory}
    index = stream
    for _ in range((length + 511) // 512):
        if index >= sectors or index in seen:
            return False
        seen.add(index)
        index = links[index]
    return (index == 0xfffffffe and
            struct.unpack_from("<4H", data, (stream + 1) * 512) == (0x809, 16, 0x600, 5))


def _png_size(data, canvas):
    if len(data) < 33 or data[8:16] != b"\x00\x00\x00\rIHDR":
        return None
    w, h, bits, mode, compression, method, interlace, crc = struct.unpack_from(">IIBBBBBI", data, 16)
    allowed = {0: (1, 2, 4, 8, 16), 2: (8, 16), 3: (1, 2, 4, 8), 4: (8, 16), 6: (8, 16)}
    if (0 < w * h <= canvas and bits in allowed.get(mode, ()) and
            not (compression or method) and interlace <= 1 and zlib.crc32(data[12:29]) == crc):
        return [w, h]
    return None


def _raster(page, objects, canvas):
    # Only raw, single-channel scans with an exact sample count.
    info = objects[page["object_id"]][0]
    images = info[b"/Resources"][b"/XObject"]
    if len(images) != 1:
        return False
    ref, = images.values()
    if not isinstance(ref, Ref) or ref.object_id not in objects:
        return False
    image, samples = objects[ref.object_id]
    w, h = image.get(b"/Width"), image.get(b"/Height")
    return (image.get(b"/Subtype") == b"/Image" and b"/Filter" not in image
            and image.get(b"/ColorSpace") == b"/DeviceGray" and image.get(b"/BitsPerComponent") == 8
            and type(w) is int and type(h) is int and min(w, h) > 0
            and 0 < w*h <= canvas and len(samples or b"") == w*h)


def _pages(data, report, result):
    pages = report["file"]["pages"]
    result.update(page_count=len(pages), text_pages=[], ocr_pages=[], uncertain_pages=[])
    objects = None
    for page in pages:
        group = "uncertain_pages"
        if page["text_layer"] == "present":
            group = "text_pages"
        elif page["text_layer"] == "image_only":
            if objects is None:
                _, objects = _index(data)
            if _raster(page, objects, report["limits"]["canvas"]):
                group = "ocr_pages"
        result[group].append(page["page"])
    result.update(reader="pdf", reason="verified_page_tree", state="identified")
    if result["uncertain_pages"]:
        result.update(state="uncertain", reason="page_content_unknown")


def _note(data, parent, result, permitted):
    if len(data) > 65536:
        return False
    try:
        lines = data.decode("utf-8-sig").replace("\r\n", "\n").split("\n")
    except UnicodeError:
        return False
    if (len(lines) > 512 or any(len(line) > 1024 or not line.replace("\t", " ").isprintable()
                               for line in lines) or
            lines[0] not in ("Schedule", "SBD", "Notice", "सूचना")):
        return False
    if not permitted:
        result.update(kind="text", reader="text", reason="utf8_register", state="identified")
        return True
    hints, references = {}, []
    for number, line in enumerate(lines, 1):
        evidence = dict(sha256=result["sha256"], line=number,
                        line_sha256=sha256(line.encode()).hexdigest())
        for lang, pattern, reason in (("hi", "[अ-ह]", "devanagari"), ("en", "[A-Za-z]{2}", "latin")):
            if lang not in hints and re.search(pattern, line):
                hints[lang] = dict(language=lang, reason=reason, evidence=evidence)
        for pattern, role in ((CAD, "drawing"), (ANNEX, "annexure")):
            for match in pattern.finditer(line):
                if len(references) == 64:
                    result.update(state="held", reason="reference_limit")
                    return True
                references.append(dict(parent_document_id=parent, child_id=key("mention", parent, role, match[1]),
                                       role=role, identifier=match[1], label=match[0], state="reference_only",
                                       evidence=dict(evidence, column=match.start()+1)))
    result.update(kind="text", reader="text", reason="utf8_register", state="identified",
                  hints=list(hints.values()), references=references)
    return True


def _holds(node, path=()):
    for row in node.get("members", []):
        at = (*path, row["ordinal"])
        if "member_bytes_limit" in row["warnings"]:
            yield dict(ordinals=list(at), member=row["path"], declared_bytes=row["size"],
                       reason="member_cap", action="capped")
        elif "depth_limit" in row["warnings"]:
            yield dict(ordinals=list(at), member=row["path"], depth=row["depth"],
                       reason="depth_limit", action="deferred")
        yield from _holds(row, at)


def detect(data, report, version, allowed):
    node = report["file"]
    kind, state = node["kind"], node["state"]
    result = dict(sha256=node["sha256"], kind=kind, state=state, reader=None,
                  reason=next(iter(node["warnings"]), "no_reader"), holds=list(_holds(node)))
    if state == "encrypted" or any(x["category"] == "encrypted" for x in report["failures"]):
        result.update(state="encrypted", reason="protected_content")
    elif result["holds"]:
        result.update(state="held", reason=result["holds"][0]["reason"])
    elif kind == "pdf" and state == "inspected":
        _pages(data, report, result)
    elif kind in ("spreadsheet", "zip"):
        parts = {row["path"] for row in node.get("members", [])}
        if kind == "spreadsheet" and state == "inspected" and "word/document.xml" not in parts:
            result.update(reader="workbook", reason="ooxml_workbook", state="identified",
                          sheets=node["sheets"])
        elif (node.get("archive_opened") and
              (kind == "spreadsheet" or "[Content_Types].xml" in parts)):
            result.update(reader="review", reason="uncertain_container", state="uncertain")
        elif state == "inspected" and not node.get("collisions") and node.get("members"):
            result.update(reader="archive", reason="verified_member_inventory", state="identified")
    elif kind == "dwg" and state == "recognized":
        result.update(reader="cad_review", reason="native_drawing_no_preview", state="recognized")
    elif kind == "unknown" and version == "B":
        if data.startswith(PNG):
            size = _png_size(data, report["limits"]["canvas"])
            if size:
                result.update(kind="png", reader="image", reason="png_header", state="identified", pixels=size)
            else:
                result.update(state="held", reason="invalid_or_oversized_png_header")
        elif data.startswith(COMPOUND):
            if _biff(data):
                result.update(kind="ole_workbook", state="recognized", reader="legacy_workbook",
                              reason="biff8_workbook_signature")
            else:
                result.update(kind="compound", reason="unsupported_native_compound")
        elif not _note(data, report["route"]["scope"]["document_id"], result, "text" in allowed):
            result.update(reason="unsupported_native_format")
    return result
