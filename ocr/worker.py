"""Process bounded, private scan selections with replayable word-level evidence."""
import json

from budget.model import fields, number
from identity.model import MAX_INPUT, encode, key
from pdftext import Reader
from policy.model import require

from . import match
from .fields import DIGITS, character_errors, correction, region_result, supplied
from .glyphs import HEIGHT, WIDTH
from .raster import Transform, encompass, intersects, read_page, rectangle

MAX_PIXELS = 1_000_000


def _items(items, limit, minimum=1):
    require(type(items) is list and minimum <= len(items) <= limit, "Unexpected list size")
    return items


def _layouts(spec, raster, external):
    boxes = []
    for region in _items(spec["regions"], 32):
        fields(region, "kind words", "reference label")
        require(("reference" in region) == ("label" in region), "Need a labelled reference")
        require(region["kind"] in ("paragraph", "heading", "table", "amount", "deadline"), "Unknown field")
        for word in _items(region["words"], 32):
            fields(word, "box readings" if external else "box", "correction")
            box = rectangle(word["box"], raster.width, raster.height)
            if not external:
                require(box[3]-box[1] == HEIGHT and (box[2]-box[0]) % WIDTH == 0, "Wrong grid")
            require(len(boxes) < 128 and not any(intersects(x, box) for x in boxes), "Overlapping words")
            boxes.append(box)
    if not external:
        require(sum(b[2]-b[0] for b in boxes) <= WIDTH*512, "Too many glyphs")
    return boxes


def _marks(spec, raster):
    result = []
    for mark in _items(spec.get("marks", []), 16, 0):
        fields(mark, "kind box")
        require(mark["kind"] in ("stamp", "handwriting"), "Unknown annotation")
        box = rectangle(mark["box"], raster.width, raster.height)
        require(min(raster.crop(box)) < 231, "No visible ink")
        result.append(dict(kind=mark["kind"], locator=raster.locate(box)))
    return result


def _word(spec, locator, samples, scripts, revisions, marks):
    issues = []
    if samples is None:
        readings = [supplied(item, locator) for item in _items(spec["readings"], 2)]
        require(len({(r["model"], r["revision"]) for r in readings}) == len(readings),
                "Duplicate OCR observation")
        issues.append("caller_reading")
        raw = readings[0]["raw"]
    else:
        readings = [match.transcribe(samples, scripts, v) for v in revisions]
        raw = "".join(g["raw"] if g["certain"] else "�" for g in readings[0]["glyphs"])
        if "�" in raw:
            issues.append("uncertain_glyph")
    if len({r["raw"] for r in readings}) > 1:
        issues.append("disagreement")
        if samples is None:
            raw = "�"
        else:
            # A cell may encode a multi-codepoint Hindi syllable.
            raw = "".join(a["raw"] if a["certain"] and b["certain"] and a["raw"] == b["raw"] else "�"
                          for a, b in zip(readings[0]["glyphs"], readings[1]["glyphs"], strict=True))
    if any(not r["raw"] or not r["raw"].replace("�", "") for r in readings):
        issues.append("empty_output")
    for mark in marks:
        if intersects(mark["locator"]["box"], locator["box"]):
            issues.append(mark["kind"]+"_overlap")
    item = dict(raw=raw, normalized=raw.translate(DIGITS), box=spec["box"], locator=locator,
                readings=readings, warnings=issues)
    if "correction" in spec:
        item["correction"] = correction(spec["correction"], locator, readings)
        issues.append("reviewer_correction")
    return item


def _region(region, raster, transform, view, locale, revisions, marks):
    source_boxes = [transform.box(w["box"]) for w in region["words"]]
    locators = [raster.locate(box) for box in source_boxes]
    if view is None:
        samples = [None]*len(locators)
        scripts, model = [], "caller"
    else:
        samples = [list(match.cells(view, transform, w["box"])) for w in region["words"]]
        probe = "".join(match.probe(cell) for word in samples for cell in word)
        scripts, model = match.select_model(probe, locale)
    words = [_word(w, loc, s, scripts, revisions, marks)
             for w, loc, s in zip(region["words"], locators, samples, strict=True)]
    if view is not None:
        for word, cells in zip(words, samples, strict=True):
            # The lowest remaining dark row estimates the baseline on this test grid.
            bottom = max((i//WIDTH for cell in cells for i, v in enumerate(cell) if v < 112), default=None)
            if bottom is not None:
                x, y, right, _ = word["box"]
                y += bottom
                word["baseline"] = [x, y, right-1, y]
                word["source_baseline"] = transform.point(x, y)+transform.point(right-1, y)
    if view is None:
        scripts, _ = match.select_model("".join(r["raw"] for w in words for r in w["readings"]), locale)
    issues = sorted(set(reason for w in words for reason in w["warnings"]))
    return region_result(region, words, raster.locate(encompass(source_boxes)), scripts, model, issues)


def _page(spec, raster, locale, revisions):
    external = revisions is None
    boxes = _layouts(spec, raster, external)
    marks = _marks(spec, raster)
    interior = raster.interior()
    active = raster.crop(interior)
    contrast = max(active)-min(active)
    issues = []
    if contrast < 64:
        issues.append("low_contrast")
    if external:
        transform, view = Transform(0, 0, raster.width, raster.height), None
    else:
        transform, view, tied = match.align(raster, interior, boxes)
        if tied:
            issues.append("uncertain_alignment")
    regions = [_region(r, raster, transform, view, locale, revisions, marks) for r in spec["regions"]]
    uncovered = bytearray(raster.samples)
    l, t, right, bottom = interior
    for region in regions:
        issues.extend(region["warnings"])
        if region["kind"] == "deadline":
            issues.append("deadline_review")
        for word in region["words"]:
            x, y, r, b = word["locator"]["box"]
            if not (l <= x < r <= right and t <= y < b <= bottom):
                issues.append("border_overlap")
            for row in range(y, b):
                start = row*raster.width+x
                uncovered[start:start+r-x] = b"\xff"*(r-x)
    if any(min(uncovered[y*raster.width+l:y*raster.width+right]) < 231 for y in range(t, bottom)):
        issues.append("unmapped_ink")
    raw = "\n".join(region["raw"] for region in regions)
    if "truth" in spec:
        metrics = character_errors(spec["truth"], raw)
        if metrics["errors"]:
            issues.append("character_mismatch")
    else:
        metrics = None
    x0, y0, x1, y1 = raster.placement
    failure = "empty_output" in issues
    warnings = sorted(set(issues))
    return dict(**raster.anchor, pixels=[raster.width, raster.height], decoded=True,
                ppi=[round(raster.width*72/(x1-x0), 4), round(raster.height*72/(y1-y0), 4)],
                text_area=interior, contrast=contrast, ink_present=min(active) < 231,
                orientation=None if external else transform.orientation,
                skew=None if external else transform.skew, inverse=transform.inverse(),
                regions=regions, marks=marks, raw=raw, character_errors=metrics,
                status="failed" if failure else "review" if warnings else "transcribed", warnings=warnings)


def _binding(image):
    fields(image, "source hash pages", "revisions")
    reader = Reader(image["source"])
    require(reader.sha256 == image["hash"], "Different PDF")
    return reader


def _run(image, locale):
    require(locale in ("hi", "en", "hi-IN", "en-IN"), "Unknown locale")
    reader = _binding(image)
    revisions = image.get("revisions", ["V1"])
    require(revisions in (["V1"], ["V2"], ["V1", "V2"], ["caller"]), "Unknown models")
    pages, jobs, comparisons = [], [], []
    remaining = MAX_PIXELS
    for spec in _items(image["pages"], 16):
        fields(spec, "page regions", "marks truth")
        n = number(spec["page"], reader.page_count)
        require(not pages or n > pages[-1]["page"], "Select distinct pages in order")
        raster = read_page(reader, n, remaining)
        if isinstance(raster, dict):
            pages.append(raster)
            continue
        remaining -= raster.width*raster.height
        page = _page(spec, raster, locale, None if revisions == ["caller"] else revisions)
        pages.append(page)
        comparisons.extend(r["comparison"] for r in page["regions"] if "comparison" in r)
        if "low_contrast" in page["warnings"] or "empty_output" in page["warnings"]:
            reason = "contrast_review" if "low_contrast" in page["warnings"] else "retry_empty"
            retry = key("retry", page["scope_id"], page["job_id"], n, page["image_sha256"], reason, revisions)
            jobs.append(dict(page=n, reason=reason, job_id=page["job_id"], retry_id=retry,
                             image_sha256=page["image_sha256"], state="proposed"))
    errors = sum(not c["match"] for c in comparisons)
    rates = dict(errors=errors, fields=len(comparisons), rate=errors/len(comparisons)) if comparisons else None
    review = any(p["warnings"] for p in pages)
    return dict(original_sha256=reader.sha256, scope=reader.scope, page_count=reader.page_count,
                locale=locale, revisions=revisions, pages=pages, field_error=rates,
                review_required=review, retry_jobs=jobs, alerts=[], access="private",
                publication_allowed=False, download_allowed=False, network_started=False)


def _copy(value):
    payload = encode(value).encode()
    require(len(payload) <= MAX_INPUT, "Input too large")
    return json.loads(payload)


def recognise(page_image, locale):
    """Transcribe a bounded, ordered selection of scanned pages in one checked PDF."""
    try:
        return _run(_copy(page_image), locale)
    except (TypeError, AttributeError, KeyError, IndexError, OverflowError, RecursionError, UnicodeError):
        raise ValueError("Invalid scan evidence") from None


def replay(data):
    saved = _copy(data)
    fields(saved, "page_image locale")
    return recognise(**saved)


def locate(page_image, page, box):
    """Prepare a source locator before attaching caller readings or a review."""
    image = _copy(page_image)
    reader = _binding(image)
    selected = _items(image["pages"], 16)
    require(page in [number(s["page"], reader.page_count) for s in selected], "Unselected page")
    raster = read_page(reader, page, MAX_PIXELS)
    require(not isinstance(raster, dict), "Oversized scan")
    return raster.locate(box)


def reopen(data, locator):
    """Return original row-major samples only for a replayed word or region."""
    result = replay(data)
    for page in result["pages"]:
        for region in page["regions"]:
            for record in [region, *region["words"]]:
                if encode(record["locator"]) == encode(locator):
                    raster = read_page(_binding(_copy(data["page_image"])), page["page"], MAX_PIXELS)
                    return raster.crop(locator["box"])
    raise ValueError("Unknown crop")


def validate(data, result):
    """Rebuild the trace and reject changes down to the JSON scalar type."""
    def check(expected, actual, path):
        require(type(expected) is type(actual), "Wrong "+path)
        if isinstance(expected, dict):
            require(expected.keys() == actual.keys(), "Wrong "+path)
            for key in sorted(expected):
                check(expected[key], actual[key], path+"."+key)
        elif isinstance(expected, list):
            require(len(expected) == len(actual), "Wrong "+path)
            for i, item in enumerate(expected):
                check(item, actual[i], f"{path}.{i}")
        else:
            require(actual == expected, "Wrong "+path)
    check(replay(data), result, "report")
    return True
