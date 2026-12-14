"""R32 group 4: page-by-page PDF text with reading order, margins, quality flags and labels."""
from collections import Counter

from inspection.limits import Budget
from inspection.pdf import read_pdf
from pdftext.layout import arrange, margin_keys
from pdftext.syntax import Document

REPLACEMENT = "\ufffd"
MAX_REPLACEMENT_SHARE = 0.02  # more than 2% replacement characters routes the page to review
MIN_VISIBLE_CHARS = 8  # fewer visible characters than this is an almost empty text layer


def _quality(text):
    """R32.19 Replacement-character share and visible-character coverage of one page."""
    visible = sum(1 for c in text if not c.isspace())
    bad = text.count(REPLACEMENT)
    return dict(chars=len(text), visible=visible, replacement=bad,
                replacement_share=round(bad / visible, 4) if visible else 0.0)


def read_pages(body, page_cap=256):
    """R32.16-20 One record per physical page index: text or a reason, never invented text."""
    inventory = dict(warnings=[])
    read_pdf(body, inventory, Budget({"pages": page_cap}))  # indices fixed before any text is read
    document = Document(body, inventory["pages"])
    raw = [document.read(n) for n in range(1, inventory["page_count"] + 1)]
    margins = Counter()
    for record in raw:
        margins.update({key for _, key in margin_keys(record)})
    pages = []
    for record in raw:
        page = arrange(record, "B", margins)
        entry = dict(index=page["page"], label=page["label"] or None,
                     printed_label=page["printed_label"], status=page["status"])
        if page["status"] == "failed":
            entry.update(text=None, passages=[], review=True,
                         reasons=["unreadable_page"], error=page["warnings"][0]["reason"])
            pages.append(entry)
            continue
        roles = Counter(s["role"] for s in page["spans"])
        bands = {span["id"]: key[0] for span, key in margin_keys(page)}  # unique text left in a margin
        passages = [dict(text=s["text"], column=s["column"], box=s["box"], band=bands.get(s["id"], "body"))
                    for s in page["spans"] if "column" in s]
        passages.sort(key=lambda p: [p["column"], -p["box"][1], p["box"][0]])
        quality = _quality(page["verbatim"])
        reasons = []
        if quality["replacement_share"] > MAX_REPLACEMENT_SHARE:
            reasons.append("corrupt_characters")
        if quality["visible"] < MIN_VISIBLE_CHARS:
            reasons.append("sparse_text")
        entry.update(text=None if reasons else page["verbatim"], passages=[] if reasons else passages,
                     review=bool(reasons), reasons=reasons, quality=quality,
                     repeated=sorted(s["text"] for s in page["spans"] if s["role"].startswith("repeated_")),
                     roles=dict(sorted(roles.items())))
        pages.append(entry)
    return pages


def review_queue(pages):
    """R32.19 Physical indices routed to manual review, one entry per page."""
    return [dict(index=p["index"], reasons=p["reasons"]) for p in pages if p["review"]]


def by_label(pages, label):
    """R32.20 Find the page carrying a printed label, independent of its physical index."""
    found = [p for p in pages if p["label"] == label]
    return found[0] if len(found) == 1 else None
