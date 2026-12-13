"""Read ordered body lines from a checked PDF, retaining reversible page evidence."""
from collections import Counter, defaultdict
import re

from identity.model import key
from pdftext.layout import locate, search_index
from policy.model import require

from .wording import may_qualify

# Keep identifiers lexical. In particular, 4.10 and 4.1 are distinct.
NUMBER = r"[0-9]{1,5}(?:\.[0-9]{1,5}){0,8}(?:\([a-zA-Z0-9]{1,6}\)){0,8}"
_HEADING = re.compile(
    rf"\s*(?:(?:clause|section)\s+)?({NUMBER})(?:[.:)]|\s*[-–—])?(?:\s+|$)", re.I)
_LABEL = re.compile(
    r"\s*(schedule|annexure|section|part|chapter)\s+([a-z0-9]{1,12}(?:[-.][a-z0-9]{1,6})*)"
    r"(?:\s*[:.–—-]\s*|\s+(?=(?-i:[A-Z]))|$)", re.I)
_TAIL = re.compile(
    r"(?:\b(?:except|excluding|unless|provided(?:\s+that)?|conditional\s+on|or|and|"
    r"subject\s+to|only\s+if|other\s+than|continued)|[,/:–—-]|\.\.\.)\s*$", re.I)
_QUALIFIER = re.compile(
    r"\s*(?:except|excluding|unless|provided|conditional|subject to|only|other than|"
    r"or|and|but|however|if|save for|notwithstanding|including|where)\b", re.I)


def _heading(raw):
    match = _HEADING.match(raw)
    if match:
        # Bare quantities at a line wrap are poor evidence of new clauses.
        if re.fullmatch(r"[0-9]+(?:\.[0-9]+)?\s+", match[0].lstrip()) and re.match(
                r"(?:percent|years?|months?|days?|FYs?|cr|crores?|lakh)\b|%",
                raw[match.end():], re.I):
            return "unlabelled", None, 0
        return "clause", match[1], match.end()
    match = _LABEL.match(raw)
    if match:
        kind = "attachment" if match[1].casefold() in ("schedule", "annexure") else "division"
        return kind, match[1].title()+" "+match[2].upper(), match.end()
    return "unlabelled", None, 0


def _ancestry(number):
    levels = [number]
    while (parent := re.sub(r"(?:\.[0-9]+|\([a-zA-Z0-9]+\))$", "", levels[-1])) != levels[-1]:
        levels.append(parent)
    return levels[::-1]


def _lines(page):
    # Locate the first non-space source character, even for identical repeated lines.
    search, offsets = search_index(page)
    starts = {}
    for pos, source in enumerate(offsets):
        starts.setdefault(source, pos)
    for paragraph in page["paragraphs"]:
        groups = []
        for sid in paragraph:
            span = page["spans"][sid-1]
            if not groups or "\n" in span["separator"]:
                groups.append([])
            groups[-1].append(span)
        for i, group in enumerate(groups):
            raw = "".join(("" if j == 0 else span["separator"])+span["text"]
                          for j, span in enumerate(group))
            if not raw.strip():
                continue
            require(len(raw) <= 512 and raw.isprintable(), "Unquotable PDF line")
            first = next(span for span in group if span["text"].strip())
            origin = (first["id"], len(first["text"])-len(first["text"].lstrip()))
            query = " ".join(raw.casefold().split())
            start = starts[origin]
            occurrence = search.count(query, 0, start)+1
            locator = locate(page, raw.strip(), occurrence)
            require(locator["search_space"] == "page" and
                    locator["search_range"] == [start, start+len(query)], "Ambiguous quotation")
            yield raw, locator, i == 0


def margin_evidence(page, sid):
    """C052 excludes repeated margins from body quotations. Retain the checked run itself."""
    span = page["spans"][sid-1]
    require(span["id"] == sid and span["role"] in ("repeated_footer", "repeated_header"),
            "Wrong margin run")
    location = {k: page[k] for k in ("page", "object_id", "scope_id", "hash", "version", "crop", "rotation")}
    location.update({k: span[k] for k in ("role", "id", "stream", "offset", "text", "box", "upright")})
    return location


def _read(reader):
    summaries = []
    pieces, margins = [], []
    chars = count = 0
    segment = 1
    active = None
    for n in range(1, reader.page_count+1):
        page = reader.extract_page(reader.sha256, n)
        summary = {k: page[k] for k in ("page", "status", "label", "printed_label", "warnings")}
        summaries.append(summary)
        # A missing glyph, uncertain layout or image can conceal an exception.
        can_read = page["status"] == "complete" and not page["warnings"] and all(
            span["role"] != "sideways" for span in page["spans"])
        lines = list(_lines(page)) if can_read else []
        summary["indexed"] = bool(lines)
        for span in page["spans"] if can_read else ():
            if span["role"] not in ("repeated_footer", "repeated_header"):
                continue
            raw = span["text"]
            if not raw.strip() or re.fullmatch(r"\s*\d+(?:\s*/\s*\d+)?\s*", raw):
                continue
            count += 1
            chars += len(raw)
            require(len(raw) <= 512 and raw.isprintable(), "Oversized or unreadable margin")
            citation = dict(range=[0, len(raw)], margin=margin_evidence(page, span["id"]))
            margins.append(dict(kind="margin", number=None, segment=segment, body_start=0,
                                raw=raw, citations=[citation], warnings=["review_repeated_margin"]))
            require(len(margins) <= 512, "Too many repeated runs")
        if not lines:
            if active:
                active["warnings"].append("following_page_unavailable")
            active = None
            segment += 1
            continue
        for j, (raw, locator, paragraph) in enumerate(lines):
            count += 1
            chars += len(raw)
            require(count <= 1024 and chars <= 131072, "Index exceeds line or text limit")
            kind, number, start = _heading(raw)
            relative = re.match(r"\s*\([a-z0-9]{1,6}\)(?:\s+|$)", raw, re.I)
            continued = active and (_TAIL.search(active["raw"]) or _QUALIFIER.match(raw))
            if number or relative or not active or (paragraph and not continued):
                if active and active["kind"] == "clause" and not number:
                    active["warnings"].append("uncertain_continuation")
                active = dict(kind=kind, number=number, segment=segment, body_start=start,
                              raw="", citations=[], warnings=[])
                if not number:
                    active["warnings"].append("unresolved_heading")
                pieces.append(active)
                require(len(pieces) <= 512, "Too many sections")
            if active["citations"]:
                active["raw"] += "\n\n" if paragraph or not j else "\n"
            begin = len(active["raw"])
            active["raw"] += raw
            require(len(active["raw"]) <= 8192, "Oversized clause")
            active["citations"].append(dict(range=[begin, begin+len(raw)], locator=locator))
    require(count <= 1024 and chars <= 131072 and len(pieces)+len(margins) <= 512,
            "Oversized clause index")
    return summaries, pieces + margins


def _scope(sections, parser):
    """Give distinct schedules, annexures and explicit divisions separate number spaces."""
    segment = container = None
    for section in sections:
        if segment != section["segment"] or section["kind"] == "margin":
            segment, container = section["segment"], None
        sid = key("section", parser, section["citations"], section["raw"])
        if section["kind"] in ("attachment", "division") or (
                section["kind"] == "clause" and len(_ancestry(section["number"])) == 1
                and re.match(r"\s*section\s+\d+\b", section["raw"], re.I)):
            container = sid
        section.update(id=sid, parser=parser, container_id=container)


def _number_scope(section):
    # A named appendix can itself be referenced from outside that appendix.
    container = section["container_id"] if section["kind"] == "clause" else None
    return section["segment"], container, section["number"]


def _tree(section):
    # Include sibling branches even when the parent number is only implicit.
    return section["segment"], section["container_id"], section["ancestry"][0]


def _context(sections):
    descendants, margins, limitations = defaultdict(list), defaultdict(list), defaultdict(list)
    containers = {}
    for section in sections:
        if section["kind"] == "margin":
            margins[section["citations"][0]["margin"]["page"]].append(section)
        if may_qualify(section):
            if section["kind"] == "clause":
                limitations[_tree(section)].append(section)
            if section["id"] == section["container_id"]:
                containers[section["id"]] = section
        for ancestor in section["ancestry"][:-1]:
            descendants[section["segment"], section["container_id"], ancestor].append(section)
    links = 0
    for section in sections:
        # Store direct previews only. A qualification can refer back to a parent
        # which already links to it, so recursive expansion would be unsafe.
        linked = {section["id"]}
        context = []
        def add(other, warning):
            if other["id"] in linked:
                return
            linked.add(other["id"])
            if warning not in section["warnings"]:
                section["warnings"].append(warning)
            context.append(dict(section_id=other["id"], number=other["number"], kind=other["kind"],
                                excerpt=other["excerpt"], continuation=other["continuation"]))

        for child in descendants.get(_number_scope(section), []):
            add(child, "review_subclauses")
        if section["kind"] == "clause":
            container = containers.get(section["container_id"])
            if container:
                add(container, "review_qualifying_ancestor")
            for other in limitations.get(_tree(section), []):
                if other["number"] in section["ancestry"][:-1]:
                    add(other, "review_qualifying_ancestor")
                else:
                    add(other, "review_qualifying_sibling")
        pages = sorted({c["locator"]["page"] for c in section["citations"] if "locator" in c})
        for page in pages:
            for margin in margins.get(page, []):
                add(margin, "review_repeated_margin")
        links += len(context)
        require(links <= 4096, "Too many context links")
        section["context"] = context


def passages(reader, parser, limit):
    pages, sections = _read(reader)
    _scope(sections, parser)
    counts = Counter(_number_scope(s) for s in sections)
    path = {}
    scope = None
    for section in sections:
        current = (section["segment"], section["container_id"])
        if current != scope:
            path.clear()
            scope = current
        number, raw = section["number"], section["raw"]
        levels = _ancestry(number) if section["kind"] == "clause" else ([number] if number else [])
        parent = levels[-2] if len(levels) > 1 else None
        path = {k: path[k] for k in levels[:-1] if k in path}
        if parent and parent not in path:
            section["warnings"].append("parent_unresolved")
        if number and counts[_number_scope(section)] > 1:
            section["warnings"].append("duplicate_heading")
        elif number:
            path[number] = section["id"]
        section.update(ancestry=levels, parent=parent,
                       parent_id=path.get(parent), excerpt=raw[:limit], continuation=None)
        if len(raw) > limit:
            citation = next(i for i, c in enumerate(section["citations"]) if c["range"][1] > limit)
            section["continuation"] = dict(section_id=section["id"], offset=limit, citation=citation,
                                           label="Continue reading with qualifications")
        if _TAIL.search(raw) or (section["kind"] == "clause" and not raw[section["body_start"]:].strip()):
            section["warnings"].append("missing_continuation")
        section["incomplete"] = bool(set(section["warnings"]) & {
            "uncertain_continuation", "following_page_unavailable", "missing_continuation"})
    _context(sections)
    return pages, sections
