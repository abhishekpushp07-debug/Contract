"""An intentionally small, non-rendering interpreter for inspected PDF pages."""
from hashlib import sha256
import re

from inspection.pdf import Reader as Tokens, Ref, _index
from inspection.limits import Hold, check

IDENTITY = (1, 0, 0, 1, 0, 0)
TURN = {(1, 0, 0, 1): 0, (0, 1, -1, 0): 90, (-1, 0, 0, -1): 180, (0, -1, 1, 0): 270}


# Standard Helvetica advance widths in thousandths of an em, ASCII 32–126.
_HELVETICA = (
    278, 278, 355, 556, 556, 889, 667, 191, 333, 333, 389, 584, 278, 333, 278, 278,
    556, 556, 556, 556, 556, 556, 556, 556, 556, 556, 278, 278, 584, 584, 584, 556,
    1015, 667, 667, 722, 722, 667, 611, 778, 722, 278, 500, 667, 556, 833, 722, 778,
    667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611, 278, 278, 278, 469, 556,
    333, 556, 556, 500, 556, 556, 278, 556, 556, 222, 222, 500, 222, 833, 556, 556,
    556, 556, 333, 500, 278, 556, 500, 722, 500, 500, 500, 334, 260, 334, 584,
)


def _bytes(token):
    check(type(token) is bytes and 2 <= len(token) <= 1026, "string_limit")
    if token.startswith(b"("):
        check(not re.search(rb"[\r\n]", token), "literal_string")
        return token[1:-1]
    check(re.fullmatch(rb"<(?:[0-9a-fA-F]{2})*>", token), "hex_string")
    return bytes.fromhex(token[1:-1].decode())


def _roman(n):
    result = ""
    for count, glyph in ((1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"),
                         (90, "XC"), (50, "L"), (40, "XL"), (10, "X"), (9, "IX"),
                         (5, "V"), (4, "IV"), (1, "I")):
        result += glyph * (n//count)
        n %= count
    return result


def _labels(tree, count):
    if tree is None:
        return [None]*count
    check(type(tree) is dict and set(tree) == {b"/Nums"}, "label_tree")
    nums = tree[b"/Nums"]
    check(type(nums) is list and nums and len(nums) % 2 == 0 and nums[0] == 0, "label_ranges")
    result = []
    for i in range(0, len(nums), 2):
        start, rule = nums[i:i+2]
        end = nums[i+2] if i+2 < len(nums) else count
        check(type(start) is type(end) is int and start < end <= count and type(rule) is dict
              and rule.keys() <= {b"/Type", b"/S", b"/P", b"/St"}, "label_range")
        kind, first = rule.get(b"/S"), rule.get(b"/St", 1)
        prefix = _bytes(rule.get(b"/P", b"()")).decode("ascii")
        check(type(first) is int and 1 <= first <= 3000 and len(prefix) <= 32
              and prefix.isprintable() and kind in (None, b"/D", b"/r", b"/R"), "label_style")
        for n in range(first, first+end-start):
            suffix = {None: "", b"/D": str(n), b"/r": _roman(n).lower(), b"/R": _roman(n)}[kind]
            result.append(prefix + suffix)
    return result


def _point(matrix, x, y):
    a, b, c, d, e, f = matrix
    return [round(a*x + c*y + e, 4), round(b*x + d*y + f, 4)]


def _bounds(points):
    x, y = zip(*points)
    return [min(x), min(y), max(x), max(y)]


def _view(crop, rotation):
    l, b, r, t = crop
    return {0: (1, 0, 0, -1, -l, t), 90: (0, 1, 1, 0, -b, -l),
            180: (-1, 0, 0, 1, r, -b), 270: (0, -1, -1, 0, t, r)}[rotation]


def _geometry(page, box):
    l, b, r, t = page["crop"]
    x, y, x2, y2 = box
    view = _view(page["crop"], page["rotation"])
    upright = _bounds([_point(view, x, y), _point(view, x2, y2)])
    return dict(box=box, upright=upright, clipped=not (l <= x <= x2 <= r and b <= y <= y2 <= t))


def _cmap(data):
    """One-byte codes, one Unicode scalar per bfchar, no CMap execution."""
    check(data and len(data) <= 16384 and data.count(b"begincmap") == 1 and
          data.count(b"endcmap") == 1, "font_map")
    body = data.split(b"begincmap")[1].split(b"endcmap")[0]
    match = re.fullmatch(rb"\s*/CIDSystemInfo\s*<<[^<>]*>>\s*def\s+"
                         rb"/CMapName\s+/[\w.-]+\s+def\s+/CMapType\s+2\s+def\s+"
                         rb"1\s+begincodespacerange\s+<00>\s*<[fF]{2}>\s+endcodespacerange\s+"
                         rb"(\d{1,3})\s+beginbfchar\s+([^\x00]*)endbfchar\s*", body)
    check(match, "font_map")
    entries = match[2].split()
    check(len(entries) == 2*int(match[1]) <= 512, "font_map")
    result = {}
    for index in range(0, len(entries), 2):
        src, dst = entries[index:index+2]
        check(re.fullmatch(rb"<[0-9a-fA-F]{2}>", src)
              and re.fullmatch(rb"<[0-9a-fA-F]{4}>", dst), "font_map")
        glyph, value = int(src[1:-1], 16), chr(int(dst[1:-1], 16))
        check(glyph not in result and value.isprintable(), "font_map")
        result[glyph] = value
    return result


def _integer(token):
    check(re.fullmatch(rb"[+-]?\d{1,6}", token), "numeric_operand")
    return int(token)


class Document:
    def __init__(self, body, pages):
        root, self.objects = _index(body)
        catalog, _ = self.get(root)
        check(not catalog.keys() & {b"/OCProperties", b"/AcroForm"}, "unsupported_layers")
        labels = catalog.get(b"/PageLabels")
        if isinstance(labels, Ref):
            labels, _ = self.get(labels)
        self.labels = _labels(labels, len(pages))
        self.pages = pages
        self.maps = {}
        self.fonts = {}
        self.image_digests = {}

    def get(self, ref):
        check(isinstance(ref, Ref) and ref.object_id in self.objects, "bad_reference")
        return self.objects[ref.object_id]

    def font(self, ref):
        info, stream = self.get(ref)
        if ref in self.fonts:
            return self.fonts[ref]
        check(info.get(b"/Type") == b"/Font" and stream is None, "unreadable_font")
        mapping, map_id = None, None
        if b"/ToUnicode" in info:
            map_ref = info[b"/ToUnicode"]
            obj, payload = self.get(map_ref)
            check(set(obj) == {b"/Length"}, "font_filter")
            if map_ref not in self.maps:
                self.maps[map_ref] = _cmap(payload)
            mapping, map_id = self.maps[map_ref], map_ref.object_id
        if info.get(b"/Subtype") == b"/Type3":
            first, last = info.get(b"/FirstChar"), info.get(b"/LastChar")
            check(mapping is not None and info.get(b"/FontMatrix") == [1, 0, 0, 1, 0, 0] and
                  type(first) is type(last) is int and 0 <= first <= last <= 255
                  and info.get(b"/Widths") == [1]*(last-first+1), "unsupported_metrics")
            width = 1
        else:
            check(info.get(b"/Subtype") == b"/Type1" and info.get(b"/BaseFont") in (b"/Courier", b"/Helvetica")
                  and not info.keys() & {b"/Widths", b"/FontDescriptor"} and
                  info.get(b"/Encoding", b"/StandardEncoding") in (b"/StandardEncoding", b"/WinAnsiEncoding"),
                  "unsupported_font")
            width = 0.6 if info[b"/BaseFont"] == b"/Courier" else None
            if mapping is None:
                mapping = {i: chr(i) for i in range(32, 127) if i not in (39, 96)}
                if info.get(b"/Encoding") == b"/WinAnsiEncoding":
                    mapping = {i: chr(i) for i in range(32, 127)}
                    for i in range(128, 256):
                        value = bytes([i]).decode("cp1252", "replace")
                        if value.isprintable() and value != "�":
                            mapping[i] = value
        self.fonts[ref] = (width, mapping, map_id)
        return self.fonts[ref]

    def read(self, page):
        item = self.pages[page-1]
        record = dict(page=page, object_id=item["object_id"], label=self.labels[page-1],
                      status="failed", warnings=[], spans=[], images=[], lines=[])
        try:
            self._page(record)
        except Hold as error:
            record.update(spans=[], images=[], lines=[])
            record["warnings"].append(dict(page=page, reason=error.reason))
        return record

    def _page(self, record):
        info = self.objects[record["object_id"]][0]
        check(info.get(b"/UserUnit", 1) == 1 and not info.keys() & {b"/Annots", b"/Group"},
              "unsupported_page")
        # C046 validated the parent chain, inherited media bounds and all counts.
        attrs = {}
        current = info
        while True:
            for name in (b"/MediaBox", b"/CropBox", b"/Rotate", b"/Resources"):
                if name in current:
                    attrs.setdefault(name, current[name])
            if b"/Parent" not in current:
                break
            current, _ = self.get(current[b"/Parent"])
        media, turn = attrs[b"/MediaBox"], attrs.get(b"/Rotate", 0)
        crop = attrs.get(b"/CropBox", media)
        check(type(crop) is list and len(crop) == 4 and all(type(n) is int for n in crop)
              and media[0] <= crop[0] < crop[2] <= media[2] and media[1] <= crop[1] < crop[3] <= media[3],
              "unsupported_crop")
        check(type(turn) is int and turn % 90 == 0, "unsupported_rotation")
        w, h = crop[2]-crop[0], crop[3]-crop[1]
        record.update(media=media, crop=crop, rotation=turn % 360,
                      display_size=[h, w] if turn % 180 else [w, h])
        if b"/Contents" in info:
            content = info[b"/Contents"]
            obj, payload = self.get(content)
            check(set(obj) == {b"/Length"} and payload is not None and len(payload) <= 65536, "content_stream")
            resources = attrs.get(b"/Resources", {})
            if isinstance(resources, Ref):
                resources, _ = self.get(resources)
            check(type(resources) is dict, "resources")
            Stream(self, record, resources, content.object_id).interpret(payload)
        if record["warnings"]:
            status = "partial"
        elif record["images"]:
            status = "mixed" if record["spans"] else "image"
        elif record["spans"]:
            status = "complete"
        else:
            status = "graphics" if record["lines"] else "blank"
        record["status"] = status


class Stream:
    def __init__(self, doc, page, resources, stream):
        self.doc, self.page, self.resources, self.stream = doc, page, resources, stream
        self.font_name, self.size, self.mode = None, None, 0
        self.matrix = IDENTITY
        self.chars = 0

    def warn(self, reason, **refs):
        warnings = self.page["warnings"]
        check(len(warnings) < 64, "warning_limit")
        warnings.append(dict(reason=reason, page=self.page["page"], stream=self.stream, **refs))

    def _resource(self, category, name):
        group = self.resources.get(category)
        check(type(group) is dict and isinstance(group.get(name), Ref), "missing_resource")
        return group[name]

    def show(self, token, offset, tm):
        check(self.font_name and self.size and self.matrix == IDENTITY, "text_state")
        data = _bytes(token)
        self.chars += len(data)
        spans = self.page["spans"]
        check(data and self.chars <= 4096 and len(spans) < 128, "text_limit")
        font = self.font_name[1:].decode()
        try:
            ref = self._resource(b"/Font", self.font_name)
            width, mapping, cmap = self.doc.font(ref)
        except Hold as error:
            self.warn("unreadable_font", font=font, detail=error.reason, offset=offset)
            raise Hold("text_unavailable") from None
        text = ""
        step = 2 if token.startswith(b"<") else 1
        for index, glyph in enumerate(data):
            if glyph not in mapping:
                self.warn("unmapped_glyph", font=font, glyph=glyph, offset=offset+1+index*step)
            text += mapping.get(glyph, "�")
        advances = None
        if width is None:
            check(all(32 <= i <= 126 and i not in (39, 96) for i in data), "unsupported_metrics")
            advances = [self.size*_HELVETICA[i-32]/1000 for i in data]
            advance = round(sum(advances), 4)
        else:
            advance = round(width*self.size*len(text), 4)
        end = _point(tm, advance, 0)
        box = _bounds([_point(tm, 0, -self.size*0.2), _point(tm, advance, self.size*0.8)])
        region = _geometry(self.page, box)
        role = "body"
        if self.mode == 3:
            self.warn("invisible_text", offset=offset)
            role = "invisible"
        if region["clipped"]:
            self.warn("clipped_text", offset=offset)
            role = "clipped"
        orientation = (TURN[tm[:4]]-self.page["rotation"]) % 360
        if orientation:
            self.warn("sideways_text", offset=offset)
            if role == "body":
                role = "sideways"
        # Decoding uncertainty is independent of placement, visibility and margins.
        if "�" in text:
            region["unmapped"] = [i for i, ch in enumerate(text) if ch == "�"]
        spans.append(dict(id=len(spans)+1, text=text, role=role, size=self.size, font=font,
                          font_object=ref.object_id, cmap=cmap, stream=self.stream, advances=advances,
                          offset=offset, end=offset+len(token), glyphs=data.hex(),
                          orientation=orientation, render_mode=self.mode, **region))
        return (*tm[:4], *end)

    def image(self, name):
        ref = self._resource(b"/XObject", name)
        obj, data = self.doc.get(ref)
        w, h = obj.get(b"/Width"), obj.get(b"/Height")
        check(obj.get(b"/Subtype") == b"/Image" and obj.get(b"/ColorSpace") == b"/DeviceGray"
              and obj.get(b"/BitsPerComponent") == 8 and type(w) is type(h) is int and min(w, h) > 0
              and data and len(data) == w*h and len(self.page["images"]) < 8 and
              obj.keys() <= {b"/Type", b"/Subtype", b"/ColorSpace", b"/Width", b"/Height",
                             b"/Length", b"/BitsPerComponent"}, "unsupported_image")
        a, b, c, d, x, y = self.matrix
        check(not b and not c and min(a, d) > 0, "image_transform")
        region = _geometry(self.page, [x, y, x+a, y+d])
        if region["clipped"]:
            self.warn("clipped_image", object_id=ref.object_id)
        if ref not in self.doc.image_digests:
            self.doc.image_digests[ref] = sha256(data).hexdigest()
        self.page["images"].append(dict(object_id=ref.object_id, sha256=self.doc.image_digests[ref],
                                        pixels=[w, h], route="ocr_review", **region))

    def interpret(self, data):
        cursor, args, stack = Tokens(data), [], []
        text, tm, line, path = False, None, None, []
        while True:
            cursor.skip()
            if cursor.pos == len(data):
                break
            token = cursor.token()
            if token.startswith((b"/", b"(", b"<")) or re.fullmatch(rb"[+-]?\d+", token):
                check(len(token) <= 1026 and len(args) < 6, "operand_limit")
                args.append((token, cursor.pos-len(token)))
                continue
            values = [value for value, _ in args]
            if token == b"BT" and not args and not text and not path:
                text, tm, line = True, IDENTITY, IDENTITY
            elif token == b"ET" and not args and text:
                text = False
            elif text and token == b"Tf" and len(args) == 2:
                check(re.fullmatch(rb"/[\w.-]{1,48}", values[0]), "font_name")
                self.font_name, self.size = values[0], _integer(values[1])
                check(1 <= self.size <= 256, "font_size")
            elif text and token == b"Tr" and len(args) == 1:
                self.mode = _integer(values[0])
                check(self.mode in (0, 3), "render_mode")
            elif text and token == b"Tm" and len(args) == 6:
                line = tm = tuple(map(_integer, values))
                check(tm[:4] in TURN, "text_matrix")
            elif text and token == b"Td" and len(args) == 2:
                line = tm = (*line[:4], *_point(line, *map(_integer, values)))
            elif text and token == b"Tj" and len(args) == 1:
                tm = self.show(*args[0], tm)
            elif not text and not path and token == b"q" and not args:
                check(len(stack) < 16, "graphics_depth")
                stack.append((self.matrix, self.mode, self.font_name, self.size))
            elif not text and not path and token == b"Q" and not args and stack:
                self.matrix, self.mode, self.font_name, self.size = stack.pop()
            elif not text and not path and token == b"cm" and len(args) == 6 and self.matrix == IDENTITY:
                self.matrix = tuple(map(_integer, values))
            elif not text and not path and token == b"Do" and len(args) == 1:
                self.image(values[0])
            elif not text and token in (b"m", b"l") and len(args) == 2 and self.matrix == IDENTITY:
                check(len(path) == int(token == b"l"), "unsupported_path")
                path.append(list(map(_integer, values)))
            elif not text and token == b"S" and not args and len(path) == 2:
                lines = self.page["lines"]
                check(len(lines) < 128, "line_limit")
                region = _geometry(self.page, _bounds(path))
                if region["clipped"]:
                    self.warn("clipped_rule", offset=cursor.pos-1)
                lines.append(dict(points=path, stream=self.stream, **region))
                path = []
            else:
                raise Hold("unsupported_operator")
            args = []
        check(not (text or args or stack or path), "unfinished_stream")
