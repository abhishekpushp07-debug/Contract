"""Rank one eligible lot at a time. No source or query-specific result pins."""
from datetime import timedelta
import re
from unicodedata import normalize

from indexing.model import string, tokens
from policy.model import require
from validators.metadata import utc

ALIASES = {
    "नाली": "drainage", "सुरक्षा": "security", "नालंदा": "nalanda", "नालन्दा": "nalanda",
    "गया": "gaya", "पटना": "patna", "दरभंगा": "darbhanga", "सहरसा": "saharsa",
    "निर्माण": "construction", "सड़क": "road", "सड़क": "road", "भवन": "building",
    "bhawan": "bhavan", "seventh": "7th", "dept": "department",
}
DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
NIT = re.compile(r"(?<!\w)n\s*\.\s*i\s*\.\s*t\.?(?![a-z])")
SERIAL = re.compile(r"(?:e?nit|niq|nib|rfp|rfq|eoi|ifb|itb)\s*[0-9]+(?: [0-9]+)*")


def _fold(value):
    value = normalize("NFKC", value).casefold().translate(DIGITS)
    return NIT.sub("nit", value)


def _reference(value):
    # Keep numeric boundaries, including those between serial and fiscal year.
    parts = " ".join(tokens(_fold(value)))
    return re.sub(r"^(e?nit|niq|nib|rfp|rfq|eoi|ifb|itb)(?=[0-9])", r"\1 ", parts)


def _printed(raw):
    return " ".join(_fold(raw).split())


def _words(raw):
    return [ALIASES.get(word, word) for word in tokens(_fold(raw))]


def _one_digit(left, right):
    if len(left) != len(right):
        return False
    changes = [(a, b) for a, b in zip(left, right) if a != b]
    return len(changes) == 1 and all(c.isdecimal() for c in changes[0])


def compile_terms(q, documents):
    if not q:
        return None, []
    raw = q.translate(str.maketrans({"“": '"', "”": '"', "‘": '"', "’": '"'}))
    chunks = raw.split('"')
    require(len(chunks) % 2 == 1, "Unclosed phrase")
    groups = []
    for i, chunk in enumerate(chunks):
        words = _words(chunk)
        if i % 2:
            require(words, "Empty phrase")
            groups.append(words)
        else:
            groups.extend([w] for w in words)
    require(0 < sum(map(len, groups)) <= 24, "Expected 1 to 24 query words")
    requested = _reference(q)
    if len(chunks) == 1 and any(c.isdecimal() for c in requested):
        candidates = {_printed(d["reference"]) for d in documents
                      if d["reference"] and _reference(d["reference"]) == requested}
        if SERIAL.fullmatch(requested) or candidates:
            # If punctuation folding creates a collision, preserve printed
            # separators. Never let a facet hide a competing reference.
            return (requested, _printed(q) if len(candidates) > 1 else None), []
    return None, groups


def _segments(doc, eligible_files):
    """Every candidate retains its own evidence. A phrase cannot cross a boundary."""
    for place in doc["sites"]:
        for name in dict.fromkeys((place["name"], place.get("state_label"))):
            if name:
                yield 12, dict(field=place["role"], text=name, citation=place["citation"])
    yield 7, dict(field="title", text=doc["title"], citation=doc["citation"])
    if doc.get("notice"):
        yield 6, dict(field="notice", text=doc["notice"], citation=doc["citation"])
    for c in doc["categories"]:
        yield 5, dict(field="category", text=c["category"], citation=c["citation"])
    allowed = {f["document"] for f in eligible_files if f["access"] == "index_text"}
    for page in doc["passages"]:
        if page["document"] in allowed:
            yield 4, dict(field="passage", document=page["document"], page=page["page"],
                          text=page["text"], citation=doc["citation"])
    for label in doc["aliases"]:
        yield 3, dict(field="alias", text=label, citation=doc["citation"])
    for key in ("reference", "subject", "issuer"):
        if doc.get(key):
            yield 2, dict(field=key, text=doc[key], citation=doc["citation"])
    for office in doc["offices"]:
        yield 1, dict(field="issuer", text=office["name"], citation=office["citation"])


def _in(words, group):
    return any(words[i:i+len(group)] == group for i in range(len(words)-len(group)+1))


def _match(doc, terms, approximate, files):
    serial, groups = terms
    if serial:
        requested, printed = serial
        ref = _reference(doc["reference"] or "")
        exact = requested == ref and (not printed or printed == _printed(doc["reference"]))
        if not exact and not (approximate and SERIAL.fullmatch(requested)
                              and SERIAL.fullmatch(ref) and _one_digit(requested, ref)):
            return None
        proof = dict(field="reference", text=doc["reference"], citation=doc["citation"])
        return (1000 if exact else 1), ("exact" if exact else "approximate"), [proof]
    if not groups:
        return 0, "browse", []
    # Highest-scoring evidence first, once per distinct group.
    remaining = list(dict.fromkeys(tuple(group) for group in groups))
    score, evidence = 0, []
    for points, segment in _segments(doc, files):
        words = _words(segment["text"])
        matched = [g for g in remaining if _in(words, list(g))]
        if matched:
            subtotal = points * sum(len(g) for g in matched)
            score += subtotal
            evidence.append(dict(segment, terms=[" ".join(g) for g in matched], points=subtotal))
            remaining = [g for g in remaining if g not in matched]
            if not remaining:
                return score, "text", evidence
    return None


def amendment(doc, as_of):
    extra = doc["extra"]
    if not any(k in extra for k in ("material_amended_at", "amendment_citation")):
        return None
    when = utc(extra.get("material_amended_at"))
    citation = string(extra.get("amendment_citation"), 1024)
    require(doc["revision"] > 1 and when <= utc(doc["observed_at"]) and
            (not doc["publication"] or when >= utc(doc["publication"]["utc"])),
            "Unbound material amendment")
    if as_of and timedelta(0) <= utc(as_of) - when < timedelta(hours=24):
        return dict(reason="recent_material_amendment", points=3,
                    amended_at=extra["material_amended_at"], citation=citation)
    return None


def rank(doc, terms, filters, files):
    boost = amendment(doc, filters.get("as_of"))
    matched = _match(doc, terms, filters["approximate"], files)
    if not matched:
        return None
    score, kind, proof = matched
    return dict(score=score + (boost["points"] if boost else 0), match=kind, evidence=proof,
                boost=boost, exact=kind == "exact")
