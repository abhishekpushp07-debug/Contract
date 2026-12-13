"""Open a single authorised PDF raster, transform its samples and locate crops."""
from dataclasses import dataclass
from hashlib import sha256
from math import radians, tan

from budget.model import number
from inspection.pdf import Ref
from policy.model import require

CAP = 40_000_000


def rectangle(box, width, height):
    require(type(box) is list and len(box) == 4 and all(type(n) is int for n in box)
            and 0 <= box[0] < box[2] <= width and 0 <= box[1] < box[3] <= height, "Invalid crop")
    return box


def intersects(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def encompass(boxes):
    x, y, r, b = zip(*boxes)
    return [min(x), min(y), max(r), max(b)]


@dataclass(frozen=True)
class Transform:
    """Rectified to source. Shear down by x*tan(skew), then optionally flip both axes."""
    orientation: int
    skew: int
    width: int
    height: int

    def shift(self, x):
        return round(x*tan(radians(self.skew)))

    def point(self, x, y):
        y += self.shift(x)
        return [self.width-1-x, self.height-1-y] if self.orientation else [x, y]

    def box(self, rect):
        l, t, r, b = rect
        offsets = self.shift(l), self.shift(r-1)
        t, b = t + min(offsets), b + max(offsets)
        if self.orientation:
            l, r = self.width-r, self.width-l
            t, b = self.height-b, self.height-t
        return [l, t, r, b]

    def inverse(self):
        # For integer sample centres, apply the rounded shear before reflecting.
        sign = -1 if self.orientation else 1
        return dict(x_sign=sign, y_sign=sign, slope=round(tan(radians(self.skew)), 14),
                    x_offset=self.width-1 if self.orientation else 0,
                    y_offset=self.height-1 if self.orientation else 0)


@dataclass
class Raster:
    anchor: dict
    width: int
    height: int
    samples: bytes
    placement: list

    def crop(self, box):
        left, top, right, bottom = rectangle(box, self.width, self.height)
        return b"".join(self.samples[i+left:i+right]
                        for i in range(top*self.width, bottom*self.width, self.width))

    def locate(self, box):
        l, t, r, b = box
        x0, y0, x1, y1 = self.placement
        dx, dy = (x1-x0)/self.width, (y1-y0)/self.height
        bounds = [x0+l*dx, y1-b*dy, x0+r*dx, y1-t*dy]
        return dict(**self.anchor, box=box, pdf_box=[round(v, 6) for v in bounds],
                    crop_sha256=sha256(self.crop(box)).hexdigest())

    def interior(self):
        """Trim contiguous near-solid edge bars, at most one quarter from each side."""
        def extent(size, lines):
            for i in range(size//4):
                row = lines(i)
                if sum(v <= 24 for v in row)*100 < 96*len(row):
                    return i
            return size//4
        w, h, data = self.width, self.height, self.samples
        left = extent(w, lambda i: data[i::w])
        right = extent(w, lambda i: data[w-1-i::w])
        top = extent(h, lambda i: data[w*i:w*(i+1)])
        bottom = extent(h, lambda i: data[w*(h-1-i):w*(h-i)])
        return [left, top, w-right, h-bottom]


def read_page(reader, page, remaining):
    """Only use samples after matching the authorised C052 image placement and digest."""
    number(page, reader.page_count)
    scope = reader.scope
    require("ocr" in scope["reader_grant"]["readers"], "OCR review missing")
    job, = [j for j in scope["jobs"] if page in j["pages"]]
    # C052's public page API releases image digests, not sample bytes. Use its
    # already indexed PDF object only for header preflight and the bound samples.
    doc = reader._doc
    leaf = doc.pages[page-1]["object_id"]
    props, _ = doc.get(Ref(leaf))
    require(props.get(b"/UserUnit", 1) == 1, "Unsupported PDF unit")
    refs = props[b"/Resources"][b"/XObject"]
    require(len(refs) == 1, "Expected one image")
    ref, = refs.values()
    obj, data = doc.get(ref)
    require(obj.get(b"/Subtype") == b"/Image", "Not an image")
    w, h = (number(obj[name], 9_999_999_999) for name in (b"/Width", b"/Height"))
    if w*h > CAP:
        # No pixel access or OCR on a rejected header, including a truncated stream.
        return dict(page=page, pixels=[w, h], image_id=ref.object_id, pixel_limit=CAP,
                    status="oversized", decoded=False, warnings=["oversized"], regions=[])
    require(max(w, h) <= 4096 and w*h <= remaining, "Pixel work limit")
    require(job["reader"] == "ocr" and job["state"] == "queued", "Missing page OCR job")
    checked = reader.extract_page(reader.sha256, page)
    require(checked["status"] == "image" and checked["rotation"] == 0 and
            len(checked["images"]) == 1 and not checked["warnings"] and not checked["lines"],
            "Unsupported PDF scan")
    image, = checked["images"]
    require(image["object_id"] == ref.object_id and image["pixels"] == [w, h] and
            not image["clipped"] and image["sha256"] == sha256(data).hexdigest(), "Wrong raster")
    anchor = dict(hash=reader.sha256, scope_id=checked["scope_id"], job_id=checked["job_id"],
                  page=page, page_object=leaf, image_id=ref.object_id, image_sha256=image["sha256"])
    return Raster(anchor, w, h, data, image["box"])
