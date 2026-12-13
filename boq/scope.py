"""Reject inconsistent printed lot labels before assigning any BOQ items."""
from collections import defaultdict
import re
from urllib.parse import unquote, urlsplit

from locators import resolve
from manifest import lookup
from pdftext import Reader
from policy.model import require
from tables.layout import inside


_MARK = re.compile(r"(?<![a-z0-9])lots?(?![a-z])", re.I | re.ASCII)
_CODE = re.compile(r"[\s:#=._–—-]*(?:(?:no|number|code|id)[\s:#=._–—-]+)?"
                   r"([a-z0-9]+(?:[./_-][a-z0-9]+)*)", re.I | re.ASCII)


def check_label(lot, text):
    """Match the printed code exactly, including case, separators and leading zeros."""
    if not text:
        return
    text = re.sub(r"\.(?:pdf|xlsx?|xlsm|zip)$", "", " ".join(text.split()), flags=re.I)
    for marker in _MARK.finditer(text):
        token = _CODE.match(text, marker.end())
        require(marker[0].lower() == "lot" and token and token[1] == lot
                and not re.match(r"\s*(?:[,/&+]|and\b|or\b|to\b)", text[token.end():], re.I),
                "Conflicting or ambiguous printed lot")


def check_attachment(panel, route):
    """Check the saved filename, register references and selected download label."""
    lot = route["lot"]
    saved = panel["file"]
    check_label(lot, saved["name"])
    doc = lookup(panel["manifest"]["checklist"], lot, route["document_id"])
    for reference in doc["references"]:
        check_label(lot, reference["filename"])
        check_label(lot, reference["label"])
    transfer = saved["transfer"]
    report = resolve(transfer["locator"])
    target = dict(page_id=report["cursor"]["page_id"], anchor=transfer["anchor"])
    event, = [e for e in report["events"] if e["evidence"] == target]
    check_label(lot, event["text"])
    check_label(lot, event["label"])
    check_label(lot, unquote(urlsplit(event["url"]).path.rsplit("/", 1)[-1]))


def check_pdf(panel, result):
    """Check printed headings even if a region cuts them out of the selection."""
    lot = result["scope"]["route"]["lot"]
    for title in result["titles"]:
        check_label(lot, title["text"])
    for cell in result["cells"]:
        if cell.get("kind") != "header":
            check_label(lot, cell["value"])
    reader = Reader(panel["source"])
    require(reader.page_count <= 12, "Too many PDF pages for scope verification")
    regions = {item["page"]: item["box"] for item in result["pages"]}
    body = {(c["page"], run["id"]) for c in result["cells"] for run in c["locator"]["runs"]}
    for n in range(1, reader.page_count+1):
        page = reader.extract_page(result["hash"], n)
        labels = defaultdict(list)
        outside = n not in regions
        for run in page["spans"]:
            if (n, run["id"]) in body:
                continue
            if n not in regions or not inside(run["box"], regions[n]):
                outside = True
            labels[run["box"][3]].append(run)
        for line in labels.values():
            check_label(lot, " ".join(s["text"] for s in sorted(line, key=lambda s: s["box"][0])))
        if outside:
            result["warnings"].append(dict(page=n, reason="unselected_pdf_content"))
