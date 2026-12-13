"""Passive drawing labels and raster dimensions. No CAD or image execution."""
from math import isqrt
import re
import struct
import zlib

from inspection.limits import check

PNG = b"\x89PNG\r\n\x1a\n"
DXF = re.compile(rb"\s*0\s*\r?\nSECTION\r?\n")
_ID = r"[A-Za-z0-9][A-Za-z0-9._/-]{0,79}"


def _labels(data):
    # Small ASCII DXF subset. Only group 1 in a TEXT entity of ENTITIES
    # carries a label. Keep line numbers in the supplied byte stream.
    check(len(data) <= 256 * 1024 and data.count(b"\n") <= 8192, "dxf_size", "limited")
    check(data.isascii() and b"\x00" not in data, "invalid_dxf")
    lines = data.decode("ascii").splitlines()
    check(len(lines) % 2 == 0 and len(lines) <= 8192, "invalid_dxf")
    pairs = []
    for i in range(0, len(lines), 2):
        code, value = lines[i].strip(), lines[i+1]
        check(re.fullmatch(r"[0-9]{1,4}", code) and value.isprintable() and
              len(value) <= 256, "invalid_dxf")
        pairs.append((int(code), value))
    check(pairs[:2] == [(0, "SECTION"), (2, "ENTITIES")] and
          pairs[-2:] == [(0, "ENDSEC"), (0, "EOF")], "unsupported_dxf")
    entity = None
    for i, (code, value) in enumerate(pairs[2:-2], 2):
        if code == 0:
            check(value in ("LINE", "TEXT"), "unsupported_entity")
            entity = value
        elif code == 1:
            check(entity == "TEXT", "invalid_text")
            yield i * 2 + 2, value
            entity = None


def read_dxf(data, ref):
    result = dict(number=None, revisions=[], sheets=[], preview_path=None)
    for line, label in _labels(data):
        if match := re.fullmatch(r"DRAWING (" + _ID + ")", label):
            check(result["number"] is None, "ambiguous_drawing")
            result.update(number=match[1], title_line=line)
        elif match := re.fullmatch(r"REVISION (" + _ID + r")(?: SUPERSEDES (" + _ID + r"))?", label):
            history = result["revisions"]
            check(match[1] not in {r["code"] for r in history} and
                  match[2] == (history[-1]["code"] if history else None), "ambiguous_revision")
            if history:
                history[-1]["status"] = "superseded"
            history.append(dict(code=match[1], supersedes=match[2], status="current", line=line))
        elif match := re.fullmatch(r"SHEET (" + _ID + ")", label):
            sheets = result["sheets"]
            check(match[1] not in {s["code"] for s in sheets}, "ambiguous_sheet")
            sheets.append(dict(code=match[1], line=line, member=ref))
        elif match := re.fullmatch(r"PREVIEW (" + _ID + r"\.png)", label):
            check(result["preview_path"] is None, "ambiguous_preview")
            result["preview_path"] = match[1]
        else:
            check(label.partition(" ")[0] not in ("DRAWING", "REVISION", "SHEET", "PREVIEW"),
                  "invalid_label")
        check(len(result["sheets"]) <= 64 and len(result["revisions"]) <= 64,
              "too_many_labels", "limited")
    return result


def read_index(data):
    check(len(data) <= 16384 and data.isascii(), "invalid_index")
    lines = data.decode("ascii").splitlines()
    check(lines[0] == "DRAWING INDEX" and 2 <= len(lines) <= 65, "invalid_index")
    edges = []
    for line, text in enumerate(lines[1:], 2):
        if match := re.fullmatch(r"BOQ ITEM ([0-9]{1,8}) CITES (" + _ID + ")", text):
            edges.append(dict(line=line, item=match[1], drawing=match[2]))
        elif match := re.fullmatch(r"EXTERNAL (" + _ID + r"\.dwg)", text):
            edges.append(dict(line=line, path=match[1], downloaded=False))
        else:
            check(False, "invalid_index")
    return edges


def _link(matches, missing):
    if len(matches) == 1:
        return dict(target=matches[0]["reference"], status="listed")
    return dict(target=None, status="ambiguous" if matches else missing)


def link(rows):
    """Resolve only explicit, exact edges among siblings. Leave ambiguity visible."""
    for row in rows:
        for edge in row.get("citations", []):
            if "drawing" in edge:
                matches = [r for r in rows if r.get("drawing", {}).get("number") == edge["drawing"]]
                edge.update(_link(matches, "unresolved"))
            else:
                matches = [r for r in rows if r["path"] == edge["path"]]
                edge.update(_link(matches, "expected_external"))
        path = row.get("drawing", {}).get("preview_path")
        if path:
            matches = [r for r in rows if r["path"] == path]
            edge = _link(matches, "unresolved")
            if len(matches) == 1 and "raster" in matches[0]:
                edge.update(status="header_checked", sha256=matches[0]["sha256"])
            row["preview"] = edge


def raster(data, pixels):
    # Inspect IHDR only. Never allocate an image, even for a valid header.
    check(len(data) >= 33 and data[8:16] == b"\x00\x00\x00\rIHDR" and
          zlib.crc32(data[12:29]) == int.from_bytes(data[29:33], "big"), "invalid_png_header")
    width, height = struct.unpack_from(">II", data, 16)
    check(0 < width < 2**31 and 0 < height < 2**31, "invalid_dimensions")
    side = isqrt(pixels)
    scale = max(width, height, side)
    return dict(width=width, height=height, target_width=max(1, width * side // scale),
                target_height=max(1, height * side // scale), rendered=False, scope="IHDR")
