"""One private clause index per checked PDF, scope and parser."""
import json
import re

from budget.model import code, fields, number
from identity.model import MAX_INPUT, encode
from pdftext import Reader
from policy.model import require
from validators.metadata import utc

from .passages import margin_evidence, passages
from .wording import describe


def _text(value, limit):
    require(isinstance(value, str) and value.strip() and value.isprintable() and len(value) <= limit,
            "Expected bounded printable text")
    return value


def _fold(text, parser):
    # Each normalized character keeps its zero-based position in the raw clause.
    letters, offsets = [], []
    for i, char in enumerate(text):
        if parser == "V5" and char in "-‐‑" and i and text[i-1].isalpha() and (
                i+1 < len(text) and (text[i+1].isalpha() or text[i+1] == "\n")):
            char = " "
        if char.isspace():
            if not letters or letters[-1] == " ":
                continue
            char = " "
        for folded in char.casefold():
            letters.append(folded)
            offsets.append(i)
    value = "".join(letters).rstrip()
    return value, offsets[:len(value)]


def _search(sections, queries, parser):
    require(isinstance(queries, list) and len(queries) <= 16, "Too many queries")
    searches = []
    for query in queries:
        if isinstance(query, str):
            query = dict(text=query, mode="normalized")
        fields(query, "text mode")
        text = _text(query["text"], 128)
        mode = query["mode"]
        require(mode in ("raw", "normalized"), "Unknown search mode")
        searches.append(dict(text=text, mode=mode, hits=[]))
    total = links = 0
    for section in sections:
        raw = section["raw"]
        section["normalized"], offsets = _fold(raw, parser)
        for search in searches:
            normalized = search["mode"] == "normalized"
            text = section["normalized"] if normalized else raw
            query = _fold(search["text"], parser)[0] if normalized else search["text"]
            require(query, "Empty query")
            for match in re.finditer(re.escape(query), text):
                a, b = match.span()
                if normalized:
                    a, b = offsets[a], offsets[b-1]+1
                refs = [i for i, c in enumerate(section["citations"])
                        if c["range"][0] < b and c["range"][1] > a]
                require(refs, "Hit outside source")
                total += 1
                require(total <= 1024, "Too many hits")
                links += len(section["context"])
                require(links <= 4096, "Too many search context links")
                search["hits"].append(dict(section_id=section["id"], range=[a, b],
                                           raw=raw[a:b], citations=refs, warnings=section["warnings"],
                                           context_ids=[c["section_id"] for c in section["context"]]))
    return searches


def _reviews(sections, annotations, scope):
    # A reading selects wording for a reviewer. It cannot edit the source or any amount.
    require(isinstance(annotations, list) and len(annotations) <= 64, "Too many annotations")
    by_id = {s["id"]: s for s in sections}
    seen = set()
    for note in annotations:
        fields(note, "section_id reading corrections")
        sid = note["section_id"]
        require(sid in by_id and sid not in seen, "Unknown or repeated annotation")
        seen.add(sid)
        section = by_id[sid]
        reading = _text(note["reading"], 256)
        require(reading in section["raw"], "Reading not found")
        corrections = note["corrections"]
        require(isinstance(corrections, list) and len(corrections) <= 16, "Invalid correction history")
        prior = utc(scope["reader_grant"]["valid_from"])
        for change in corrections:
            fields(change, "previous corrected reviewer reason at")
            code(change["reviewer"])
            _text(change["reason"], 512)
            corrected = _text(change["corrected"], 256)
            at = utc(change["at"])
            require(prior < at <= utc(scope["observed"]) and change["previous"] == reading
                    and reading != corrected and corrected in section["raw"], "Invalid correction")
            reading = corrected
            prior = at
        section["review"] = dict(initial=note["reading"], reading=reading, history=corrections)


def _index(document):
    fields(document, "source hash", "parser previous excerpt_limit queries annotations estimates")
    parser = document.get("parser", "V5")
    require(parser in ("V4", "V5"), "Unknown parser")
    limit = number(document.get("excerpt_limit", 240), 512, minimum=16)
    reader = Reader(document["source"], "A")
    require(reader.sha256 == document["hash"], "Different source digest")
    pages, sections = passages(reader, parser, limit)
    warnings = []
    if any(not page["indexed"] for page in pages):
        warnings.append("unindexed_pages")
    if any(s["kind"] == "margin" for s in sections):
        warnings.append("review_repeated_margins")
    if not any(s["kind"] == "clause" for s in sections):
        warnings.append("no_numbered_clauses")
    if "estimates" in document:
        # Side information can explain a missing value but cannot supply one.
        fields(document["estimates"], "turnover")
        _text(document["estimates"]["turnover"], 128)
        warnings.append("unverified_turnover_estimate_excluded")
    conflicts = describe(sections)
    searches = _search(sections, document.get("queries", []), parser)
    _reviews(sections, document.get("annotations", []), reader.scope)
    result = dict(parser=parser, hash=reader.sha256, scope=reader.scope, pages=pages, sections=sections,
                  conflicts=conflicts, searches=searches, warnings=warnings, excerpt_limit=limit,
                  access="private", network_started=False, download_allowed=False, publication_allowed=False)
    if "previous" in document:
        prior = document["previous"]
        require(parser == "V5" and isinstance(prior, dict) and prior.get("parser") == "V4",
                "Unsupported reindex")
        # Reconstruct a bare old index under its original rules and compare every field.
        verified = _index(dict(source=document["source"], hash=reader.sha256, parser="V4",
                               excerpt_limit=prior.get("excerpt_limit")))
        require(encode(prior) == encode(verified), "Previous index differs from scoped source")
        result["previous"] = prior
    return result


def extract_sections(document):
    """Extract only from the caller's authorized source. Reject unsupported inputs."""
    try:
        encoded = encode(document).encode()
        require(len(encoded) <= MAX_INPUT, "Oversized input")
        return _index(json.loads(encoded))
    except (TypeError, KeyError, IndexError, AttributeError, RecursionError, OverflowError, UnicodeError):
        raise ValueError("Invalid clause evidence") from None


def open_section(document, section_id):
    """Resolve an opaque reference against a fresh index and recheck every page locator."""
    report = extract_sections(document)
    section = next((s for s in report["sections"] if s["id"] == section_id), None)
    require(section, "No such section in this document and parser")
    reader = Reader(document["source"], "A")
    for citation in section["citations"]:
        if "margin" in citation:
            saved = citation["margin"]
            page = reader.extract_page(saved["hash"], saved["page"])
            require(encode(margin_evidence(page, saved["id"])) == encode(saved), "Altered margin run")
        else:
            reader.reopen(citation["locator"])
    return section


def _check(actual, expected, path):
    require(type(actual) is type(expected), "Mismatch at "+path)
    if type(expected) is dict:
        require(actual.keys() == expected.keys(), "Mismatch at "+path)
        for name, value in expected.items():
            _check(actual[name], value, path+"."+name)
    elif type(expected) is list:
        require(len(actual) == len(expected), "Mismatch at "+path)
        for i, value in enumerate(expected):
            _check(actual[i], value, path+f".{i}")
    else:
        require(actual == expected, "Mismatch at "+path)


def validate(document, report):
    """Validate a saved decision against the independent source request."""
    _check(report, extract_sections(document), "report")
    return True
