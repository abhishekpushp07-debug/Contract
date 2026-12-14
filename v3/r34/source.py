"""R34 Clause source: read synthetic PDFs with the existing clause index and cite every passage it returns."""
from hashlib import sha256
import re

from clauses import extract_sections  # reuse the clause index over the private PDF reader
from clauses.fixtures import sample
from ingestion import replay
from ingestion.fixtures import example, joint
from pdftext import Reader
from pdftext.fixtures import pdf
from v3.r34.core import Rejected, fold


class Packet:
    """R34 One read document version: clause sections keyed by number, each citable to page and box."""

    def __init__(self, document, index, name):
        self.document, self.index, self.name = document, index, name
        self.sha = document["hash"]
        self.pages = {p["page"]: p for p in index["pages"]}
        self.sections = index["sections"]

    def clause(self, number):
        found = [s for s in self.sections if s["kind"] == "clause" and s["number"] == number]
        if len(found) != 1:
            raise Rejected("clause_not_found", clause=number)
        return found[0]

    def numbers(self):
        return [s["number"] for s in self.sections if s["kind"] == "clause"]

    def text(self, number):
        section = self.clause(number)
        return " ".join(section["raw"][section["body_start"]:].split())

    def cite(self, number, quote=None):
        """R34.22 Typed PDF-span locator: file version, clause, page and the exact quoted passage."""
        section = self.clause(number)
        quote = quote if quote is not None else self.text(number)
        if fold(quote) not in fold(self.text(number)):
            raise Rejected("quote_not_in_clause", clause=number)
        return {"type": "pdf_span", "file": self.sha, "document": self.name, "clause": number,
                "section": section["id"], "page": section["citations"][0]["locator"]["page"],
                "quote": quote, "locators": [c["locator"] for c in section["citations"]]}


def read(*pages, name="SBD"):
    """R34 Each list holds the physical lines of one synthetic page."""
    document = sample(*pages)
    return Packet(document, extract_sections(document), name)


def read_pages(specs, name="SBD"):
    """R34 Like read() but each page is a PDF-writer spec, so a page can carry a scanned image."""
    body = pdf(specs)
    file, = joint([("SBD", "sbd", body, f"{name}.pdf", None)])
    source = example(file, readers=("pdf", "review"))
    source["manifest"]["terminal"] = [
        dict(job_id=job["job_id"], outcome="done", at="2026-04-07T12:30:00Z", citation="Synthetic clearance")
        for job in replay(source)["jobs"] if job["reader"] == "review"]
    document = dict(source=source, hash=sha256(body).hexdigest())
    return Packet(document, extract_sections(document), name)


def reopen(packet, citation):
    """R34.22 Resolve a PDF-span locator against the exact cited file version and return the reopened text."""
    if citation["file"] != packet.sha:
        raise Rejected("version_mismatch", expected=citation["file"], found=packet.sha)
    reader = Reader(packet.document["source"], "A")
    text = " ".join(reader.reopen(loc)["text"] for loc in citation["locators"])
    if fold(citation["quote"]) not in fold(text):
        raise Rejected("quote_mismatch", clause=citation["clause"])
    return {"page": citation["page"], "clause": citation["clause"], "text": " ".join(text.split())}


def find(packet, pattern, flags=re.I):
    """R34 Clause numbers whose body matches the pattern, in document order."""
    return [n for n in packet.numbers() if re.search(pattern, packet.text(n), flags)]
