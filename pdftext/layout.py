"""Derive searchable paragraphs and reversible source ranges from measured runs."""
import re

from budget.model import number
from policy.model import require
from .syntax import _geometry


def _margin(page, span):
    # Assess the margins in the writing direction, including sideways folios.
    x, y, right, top = span["box"]
    l, bottom, r, t = page["crop"]
    turn = (span["orientation"] + page["rotation"]) % 360
    above, below, extent = {0: (t-y, top-bottom, t-bottom), 90: (right-l, r-x, r-l),
                            180: (top-bottom, t-y, t-bottom), 270: (r-x, right-l, r-l)}[turn]
    if above <= extent*0.07:
        return "header"
    if below <= extent*0.07:
        return "footer"


def margin_keys(page):
    if page["status"] == "failed":
        return
    for span in page["spans"]:
        if span["role"] not in ("body", "sideways"):
            continue
        band = _margin(page, span)
        if band:
            text = span["text"].strip()
            value = re.sub(r"^\d+\s*/\s*(\d+)$", r"#/\1", text)
            yield span, (band, value)


def _columns(runs, width):
    # A full-height gap separates columns only if both sides contain multiple lines.
    by_x = sorted(runs, key=lambda s: s["upright"][0])
    right, gap, split = 0, width*0.12, 0
    for i, span in enumerate(by_x):
        left, _, edge, _ = span["upright"]
        if i >= 2 and i <= len(runs)-2 and left-right > gap:
            gap, split = left-right, i
        right = max(right, edge)
    if split and all(len({s["upright"][1] for s in column}) >= 2
                     for column in (by_x[:split], by_x[split:])):
        return by_x[:split], by_x[split:]
    return [runs]


def arrange(page, version, margin_count):
    page.update(version=version, paragraphs=[], verbatim="", search="", printed_label=None)
    for span, (band, text) in margin_keys(page):
        if span["text"] == page["label"]:
            span["role"] = "page_label"
            page["printed_label"] = span["text"]
        elif text and margin_count[(band, text)] > 1:
            span["role"] = "repeated_" + band
    body = [s for s in page["spans"] if s["role"] == "body"]
    for span in body:
        if span.get("unmapped"):
            span["role"] = "unmapped"
    if body:
        ordered = []
        for column, runs in enumerate(_columns(body, page["display_size"][0]), 1):
            last = None
            for span in sorted(runs, key=lambda s: (s["upright"][1], s["upright"][0])):
                left, top = span["upright"][:2]
                if last is None or top-last["upright"][1] > 2*max(span["size"], last["size"]):
                    page["paragraphs"].append([])
                    separator = "\n\n" if ordered else ""
                elif top != last["upright"][1]:
                    separator = "\n"
                elif left-last["upright"][2] > 0.2*span["size"]:
                    separator = " "
                else:
                    separator = ""
                page["paragraphs"][-1].append(span["id"])
                span.update(column=column, separator=separator, paragraph=len(page["paragraphs"]))
                ordered.append(span)
                last = span
        page["verbatim"] = "".join(s["separator"]+s["text"] for s in ordered)
        page["search"], offsets = search_index(page)
        for span in ordered:
            span["search"] = ""
        for char, (sid, _) in zip(page["search"], offsets):
            if sid:
                page["spans"][sid-1]["search"] += char
    return page


def search_index(page):
    """Keep one (run, verbatim character) offset per normalized code point."""
    chars, offsets = [], []
    previous = None
    for paragraph in page["paragraphs"]:
        for sid in paragraph:
            span = page["spans"][sid-1]
            sep = span["separator"]
            join = (page["version"] == "B" and sep == "\n" and previous
                    and not previous.get("unmapped") and not span.get("unmapped") and
                    re.search(r"[^\W\d_]-$", previous["text"]) and span["text"][0].islower())
            if join:
                chars.pop()
                offsets.pop()
            elif sep == "\n\n":
                chars.extend("\n\n")
                offsets.extend([(None, None)]*2)
            elif sep and chars and chars[-1] != " ":
                chars.append(" ")
                offsets.append((None, None))
            # Keep the decoded original in verbatim. A single barrier prevents
            # matching fragments of an uncertain run or joining across it.
            indexed = "�" if span.get("unmapped") else span["text"]
            for idx, letter in enumerate(indexed):
                if letter.isspace():
                    if not chars or chars[-1].isspace():
                        continue
                    letter = " "
                for folded in letter.casefold():
                    chars.append(folded)
                    offsets.append((sid, idx))
            previous = span
    text = "".join(chars).rstrip()
    return text, offsets[:len(text)]


def _matches(page, query):
    search, index = search_index(page)
    start = 0
    while (start := search.find(query, start)) >= 0:
        stop = start+len(query)
        yield "page", start, stop, index[start:stop]
        start = stop
    # Raw page rotation can leave a run sideways on screen. Keep it outside
    # paragraph search and never infer adjacency with any other run.
    for span in page["spans"]:
        if span["role"] != "sideways" or span.get("unmapped"):
            continue
        letters, index = [], []
        for i, letter in enumerate(span["text"]):
            if letter.isspace() and letters and letters[-1].isspace():
                continue
            for folded in letter.casefold():
                letters.append(folded)
                index.append((span["id"], i))
        search = "".join(letters)
        start = 0
        while (start := search.find(query, start)) >= 0:
            stop = start+len(query)
            yield "sideways_run", start, stop, index[start:stop]
            start = stop


def _rectangle(page, span, first, end):
    l, b, r, t = span["box"]
    turn = (span["orientation"] + page["rotation"]) % 360
    step = (t-b if turn % 180 else r-l)/len(span["text"])
    if span["advances"]:
        a, z = sum(span["advances"][:first]), sum(span["advances"][:end])
    else:
        a, z = step*first, step*end
    box = {0: [l+a, b, l+z, t], 90: [l, b+a, r, b+z],
           180: [r-z, b, r-a, t], 270: [l, t-z, r, t-a]}[turn]
    region = _geometry(page, [round(v, 4) for v in box])
    return dict(span=span["id"], stream=span["stream"], token_offset=span["offset"],
                range=[first, end], text=span["text"][first:end],
                box=region["box"], upright=region["upright"])


def locate(page, text, occurrence=1):
    require(isinstance(text, str) and 0 < len(text) <= 512 and text.isprintable(), "Invalid quotation")
    number(occurrence, 4096)
    query = " ".join(text.casefold().split())
    require(query and "�" not in query, "Empty or uncertain query")
    found = _matches(page, query)
    for _ in range(occurrence):
        match = next(found, None)
        require(match is not None, "Quotation unavailable")
    space, start, stop, index = match
    runs = {}
    for sid, offset in index:
        if sid:
            runs.setdefault(sid, []).append(offset)
    boxes = []
    for sid, positions in runs.items():
        span = page["spans"][sid-1]
        first, end = positions[0], positions[-1]+1
        if (page["version"] == "B" and span["text"][end:] == "-" and sid != list(runs)[-1]
                and not span["search"].endswith("-")):
            end += 1
        boxes.append(_rectangle(page, span, first, end))
    return dict(hash=page["hash"], scope_id=page["scope_id"], page=page["page"],
                object_id=page["object_id"], version=page["version"], rotation=page["rotation"],
                crop=page["crop"], label=page["label"], printed_label=page["printed_label"],
                text=text, occurrence=occurrence, search_space=space, search_range=[start, stop],
                rectangles=boxes)
