"""Read classic, single-revision PDF page metadata without rendering."""
from dataclasses import dataclass
import re

from .limits import Hold, check

_SPACE = re.compile(rb"(?:[\0\t\r\n\f ]+|%[^\r\n]*)")
_TOKEN = re.compile(rb"<<|>>|\[|\]|/[a-zA-Z0-9_.-]+|<([0-9a-fA-F\s]*)>|"
                    rb"\([^()\\]*\)|[^\x00\s()<>\[\]{}/%]+")
_INT = re.compile(rb"[+-]?\d{1,10}")
_REF = re.compile(rb"\s+0\s+R(?=\s|[]<>/])")
_XREF = re.compile(rb"startxref\s+(\d{1,10})\s+%%EOF\s*\Z")


@dataclass(frozen=True)
class Ref:
    object_id: int


class Reader:
    def __init__(self, data):
        self.data = data
        self.pos = self.count = 0

    def skip(self):
        while m := _SPACE.match(self.data, self.pos):
            self.pos = m.end()

    def token(self):
        self.skip()
        self.count += 1
        m = _TOKEN.match(self.data, self.pos)
        check(m and self.count <= 8192 and m.end() - self.pos <= 65536, "pdf_token")
        self.pos = m.end()
        return m[0]

    def value(self, depth=0):
        check(depth < 16, "pdf_depth")
        token = self.token()
        if token == b"<<":
            result = {}
            while (key := self.token()) != b">>":
                check(key.startswith(b"/") and key not in result, "pdf_dictionary")
                result[key] = self.value(depth+1)
            return result
        if token == b"[":
            array = []
            self.skip()
            while not self.data.startswith(b"]", self.pos):
                array.append(self.value(depth+1))
                self.skip()
            self.pos += 1
            return array
        if _INT.fullmatch(token):
            ref = _REF.match(self.data, self.pos)
            if ref:
                self.pos = ref.end()
                return Ref(int(token))
            return int(token)
        check(token.startswith((b"/", b"(", b"<")) or token in (b"true", b"false", b"null"),
              "pdf_value", "unsupported")
        return token


def _index(data):
    check(re.match(rb"%PDF-(?:1\.[0-7]|2\.0)[\r\n]", data), "pdf_version")
    end = _XREF.search(data, max(0, len(data)-256))
    check(end, "pdf_xref")
    start = int(end[1])
    check(0 < start < end.start() and data.startswith(b"xref", start), "pdf_xref")
    reader = Reader(data[start:end.start()])
    check(reader.token() == b"xref" and reader.token() == b"0", "pdf_xref")
    total = reader.token()
    check(re.fullmatch(rb"[0-9]{1,5}", total) and 2 <= int(total) <= 2048, "pdf_object_count")
    index = {}
    for i in range(int(total)):
        offset, generation, flag = reader.token(), reader.token(), reader.token()
        check(re.fullmatch(rb"[0-9]{10}", offset) and
              (generation, flag) == ((b"00000", b"n") if i else (b"65535", b"f")), "pdf_xref")
        if i:
            check(0 < int(offset) < start and int(offset) not in index, "pdf_offset")
            index[int(offset)] = i
    check(reader.token() == b"trailer", "pdf_xref")
    trailer = reader.value()
    reader.skip()
    check(isinstance(trailer, dict) and reader.pos == len(reader.data) and
          trailer.get(b"/Size") == int(total), "pdf_trailer")
    check(b"/Encrypt" not in trailer, "encrypted_pdf", "encrypted")
    check(not trailer.keys() & {b"/Prev", b"/XRefStm"}, "pdf_revision", "unsupported")
    offsets = sorted(index) + [start]
    objects = {}
    for a, b in zip(offsets, offsets[1:]):
        r = Reader(data[a:b])
        check(r.token() == str(index[a]).encode() and r.token() == b"0" and r.token() == b"obj",
              "pdf_offset")
        d = r.value()
        check(isinstance(d, dict), "pdf_object", "unsupported")
        marker = r.token()
        payload = None
        if marker == b"stream":
            m = re.compile(rb"\r?\n").match(r.data, r.pos)
            length = d.get(b"/Length")
            check(m and type(length) is int and 0 <= length <= len(r.data) - m.end(), "pdf_length")
            r.pos = m.end() + length
            payload = r.data[m.end():r.pos]
            check(r.token() == b"endstream", "pdf_length")
            marker = r.token()
        r.skip()
        check(marker == b"endobj" and r.pos == len(r.data), "pdf_object")
        objects[index[a]] = (d, payload)
    return trailer.get(b"/Root"), objects


def _text(stream, resources, get):
    info, payload = get(stream)
    check(payload is not None, "pdf_content")
    if b"/Filter" in info or len(payload) > 65536:
        return "unknown"
    parser = Reader(payload)
    active = shown = image = False
    previous = None
    try:
        parser.skip()
        while parser.pos < len(payload):
            token = parser.token()
            if token == b"BT":
                check(not active, "pdf_text")
                active = True
            elif token == b"ET":
                check(active, "pdf_text")
                active = False
            elif active and token == b"Tj" and previous and previous.startswith((b"(", b"<")):
                shown |= bool(previous[1:-1].strip())
            elif token == b"Do" and isinstance(resources, dict):
                images = resources.get(b"/XObject")
                if not isinstance(images, dict) or previous not in images:
                    return "unknown"
                obj, block = get(images[previous])
                if obj.get(b"/Subtype") != b"/Image" or not block:
                    return "unknown"
                image = True
            elif not (_INT.fullmatch(token) or token.startswith((b"/", b"(", b"<"))
                      or token in (b"q", b"Q", b"cm", b"Td", b"Tf", b"Tm")):
                return "unknown"
            previous = token
            parser.skip()
        if not active:
            return "present" if shown else "image_only" if image else "unknown"
    except Hold:
        pass
    return "unknown"


def read_pdf(data, report, budget):
    root, objects = _index(data)

    def get(ref):
        check(isinstance(ref, Ref) and ref.object_id in objects, "pdf_reference")
        return objects[ref.object_id]

    catalog, _ = get(root)
    check(catalog.get(b"/Type") == b"/Catalog", "pdf_catalog")
    seen, pages = set(), []
    oversized = False
    # Distinct page objects may share the same stream. Bound repeat scanning.
    scanned = 0

    def walk(ref, parent=None, box=None, depth=0):
        nonlocal oversized, scanned
        obj, _ = get(ref)
        check(depth < 16 and ref not in seen and obj.get(b"/Parent") == parent, "pdf_tree")
        seen.add(ref)
        box = obj.get(b"/MediaBox", box)
        if obj.get(b"/Type") == b"/Pages":
            start = len(pages)
            kids = obj.get(b"/Kids")
            check(isinstance(kids, list) and kids, "pdf_tree")
            for child in kids:
                walk(child, ref, box, depth+1)
            check(obj.get(b"/Count") == len(pages)-start, "pdf_page_count")
            return
        check(parent and obj.get(b"/Type") == b"/Page", "pdf_page")
        budget.charge("pages", 1)
        unit = obj.get(b"/UserUnit", 1)
        check(isinstance(box, list) and len(box) == 4 and all(type(n) is int for n in box)
              and type(unit) is int and unit > 0, "pdf_canvas")
        width, height = (box[2]-box[0])*unit, (box[3]-box[1])*unit
        check(min(width, height) > 0, "pdf_canvas")
        oversized |= max(width, height, width*height) > budget.limits["canvas"]
        text = "unknown"
        content = obj.get(b"/Contents")
        if isinstance(content, Ref) and not oversized and scanned < 1024*1024:
            text = _text(content, obj.get(b"/Resources"), get)
            scanned += min(65536, len(get(content)[1] or b""))
        pages.append(dict(page=len(pages)+1, object_id=ref.object_id,
                          width=width, height=height, text_layer=text))

    walk(catalog.get(b"/Pages"))
    report.update(page_count=len(pages), pages=pages)
    check(not oversized, "canvas_limit", "oversized")
    if any(p["text_layer"] == "unknown" for p in pages):
        report["warnings"].append("text_layer_unknown")
