"""Verify supplied document bytes and cite caller-supplied page transcriptions."""
from base64 import b64decode, b64encode
from hashlib import sha256
import re

from policy.model import fields, require, rows, text
from .reader import _SECRET


_NIT = re.compile(r"\bN\.?I\.?T\.?(?:[ \t]+(?:No\.?|number))?[ \t:#-]+"
                  r"([A-Z0-9]+(?:[/.\-][A-Z0-9]+)*)(?![\w/-]|\.[\w])", re.I | re.ASCII)
_OFFICE = re.compile(r"(?:(?:issued by|issuing (?:office|cell))[ \t]*:[ \t]*)?"
                     r"([\w .'-]{2,120} (?:Cell|Office|Division|Department))", re.I)


def _transcripts(data, digest):
    require(len(rows(data, "transcripts")) <= 32, "Too many transcriptions")
    seen, facts = set(), []
    for entry in data:
        fields(entry, "page text kind")
        page, kind = entry["page"], entry["kind"]
        require(type(page) is int and 1 <= page <= 10000 and page not in seen
                and (kind == "scan" or kind == "cover" and page == 1), "Invalid transcript page")
        seen.add(page)
        raw = text(entry["text"], "transcript")
        require(len(raw) <= 8192 and not _SECRET.search(raw)
                and all(c.isprintable() or c in "\t\n\r" for c in raw), "Invalid page text")
        citation = dict(sha256=digest, page=page, kind=kind,
                        transcript_sha256=sha256(raw.encode()).hexdigest())
        if kind == "cover":
            for line in raw.splitlines():
                match = _OFFICE.fullmatch(line.strip())
                if match:
                    facts.append(dict(citation, field="issuer", value=match[1].strip(), raw=match[0]))
        for match in _NIT.finditer(raw):
            if re.search("[0-9]", match[1]):
                require(len(match[1]) <= 128, "Oversized NIT")
                facts.append(dict(citation, field="nit", value=match[1], raw=match[0]))
        require(len(facts) <= 64, "Too many transcript matches")
    return facts


def bind_documents(documents, items, warnings):
    """Bind to an exact appearance and URL, including file tables on secondary pages."""
    available = {}
    for item in items:
        for file in item["files"]:
            available.setdefault((file["page"], file["url"]), []).append(file)
    require(len(rows(documents, "documents")) <= 128, "Too many documents")
    seen = set()
    for document in documents:
        fields(document, "page url access body_b64 sha256", "transcripts")
        page = document["page"]
        key = page, text(document["url"], "document URL")
        require(type(page) is int and key in available and key not in seen, "Unbound document")
        require(len(available[key]) == 1, "Ambiguous document reference")
        seen.add(key)
        if document["access"] != "public":
            warnings.append(dict(code="public_document_required", page=page))
            continue
        encoded = text(document["body_b64"], "body_b64")
        require(len(encoded) <= 349528, "Oversized PDF")
        body = b64decode(encoded, validate=True)
        digest = sha256(body).hexdigest()
        require(len(body) <= 262144 and b64encode(body).decode() == encoded
                and body.startswith(b"%PDF-") and body.rstrip().endswith(b"%%EOF")
                and digest == document["sha256"], "Invalid PDF envelope or digest")
        facts = _transcripts(document.get("transcripts", []), digest)
        available[key][0].update(sha256=digest, transcript_facts=facts)
    for item in items:
        for field in ("issuer", "nit"):
            facts = [dict(fact, source_page=file["page"], ordinal=file["ordinal"])
                     for file in item["files"] if file["role"] == "file"
                     for fact in file.get("transcript_facts", []) if fact["field"] == field]
            if len({fact["value"] for fact in facts}) > 1:
                warnings.append(dict(code="conflicting_" + field, reference=item["reference"]))
                facts = []
            item[field] = facts[0] if facts else None
