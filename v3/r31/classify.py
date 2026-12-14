"""R31 group 2 controls: content-based roles, heading spans, BOQ columns, annexure parts and event labels."""
import re

from documents.readers import read  # reuse the narrow, fail-closed PDF/XLSX reader
from v3.r31.core import Rejected, fold

HEADINGS = {
    "notice inviting tender": "invitation", "invitation for bids": "invitation", "tender notice": "invitation",
    "instructions to bidders": "bidder_instructions", "instructions to tenderers": "bidder_instructions",
    "standard bidding document": "sbd", "general conditions of contract": "general_conditions",
    "special conditions of contract": "special_conditions",
    "particular conditions of contract": "special_conditions", "evaluation": "evaluation",
}
LISTED = {"nit": "invitation", "tender notice": "invitation", "invitation": "invitation",
          "boq": "boq", "bill of quantities": "boq", "price schedule": "boq", "drawing": "drawing",
          "instructions to bidders": "bidder_instructions"}
NAME_HINTS = (("invitation", "invitation"), ("nit", "invitation"), ("instruction", "bidder_instructions"),
              ("boq", "boq"))
ITEM = {"item", "description of item", "item description", "description"}
QUANTITY = {"quantity", "qty"}
RATE = {"rate", "unit rate", "rate (inr)"}


def _heading(line):
    text = fold(line)
    if text.startswith("section: "):
        text = text[len("section: "):]
    return HEADINGS.get(text)


def heading_spans(pages):
    """R31.07 Index heading spans by (page, line); each span runs until the next recognised heading."""
    marks = []
    for p, lines in enumerate(pages, 1):
        for n, line in enumerate(lines, 1):
            first = n == 1
            if (first or fold(line).startswith("section: ")) and _heading(line):
                marks.append((p, n, _heading(line), line))
    if not marks:
        return []
    spans = []
    for (p, n, label, line), nxt in zip(marks, marks[1:] + [None]):
        end = (nxt[0], nxt[1] - 1) if nxt and nxt[1] > 1 else ((nxt[0] - 1, len(pages[nxt[0] - 2])) if nxt else
                                                                (len(pages), len(pages[-1])))
        spans.append({"label": label, "heading": line, "start": [p, n], "end": list(end)})
    return spans


def identify(filename, body):
    """R31.06 Role from the cover heading; operative sections tagged separately; the filename is only a hint."""
    kind, pages = read(body)
    if kind != "pdf":
        raise Rejected("expected_pdf")
    cover = _heading(pages[0][0]) if pages and pages[0] else None
    spans = heading_spans(pages)
    sections = [s for s in spans if s["start"] != [1, 1]]
    tokens = re.split(r"[^a-z0-9]+", fold(filename.rsplit(".", 1)[0]))
    hint = next((role for word, role in NAME_HINTS if any(t.startswith(word) for t in tokens)), None)
    return {"file": filename, "cover_role": cover or "unknown",
            "sections": [{"role": s["label"], "start": s["start"]} for s in sections],
            "filename_hint": hint, "label_conflict": hint is not None and hint != cover}


def invitations(results):
    return sorted(r["file"] for r in results if r["cover_role"] == "invitation")


def document_labels(files):
    """R31.07 Labels per file with the line where special conditions begin, if they do."""
    out = {}
    for name, body in sorted(files.items()):
        spans = heading_spans(read(body)[1])
        scc = next((s["start"] for s in spans if s["label"] == "special_conditions"), None)
        out[name] = {"labels": [s["label"] for s in spans], "spans": spans, "special_conditions_start": scc}
    return out


def boq_sheets(sheets):
    """R31.08 Sheets whose header row jointly carries item, quantity and rate columns with data rows."""
    found = []
    for name, rows in sheets.items():
        if len(rows) < 2:
            continue
        head = {fold(c) for c in rows[0]}
        if head & ITEM and head & QUANTITY and head & RATE:
            found.append(name)
    return found


def classify_file(listed_label, filename, body):
    """R31.08 Compare the content role with the listed label; a conflict goes to review, never auto-accepted."""
    listed = LISTED.get(fold(listed_label), "unknown")
    kind, content = read(body)
    if kind == "xlsx":
        sheets = boq_sheets(content)
        role = "boq" if sheets else "unknown"
        evidence = {"sheets": sheets}
    else:
        role = identify(filename, body)["cover_role"]
        evidence = {"cover": content[0][0] if content and content[0] else None}
    review = role != listed or role == "unknown"
    return {"file": filename, "listed_label": listed_label, "listed_role": listed, "content_role": role,
            "status": "review" if review else "accepted",
            "reason": ("label_conflict" if role != listed and role != "unknown" else
                       "unrecognised_content" if role == "unknown" else None),
            "evidence": evidence}


def review_queue(results):
    return sorted(r["file"] for r in results if r["status"] == "review")


def accepted(results, role):
    return sorted(r["file"] for r in results if r["status"] == "accepted" and r["content_role"] == role)


FORM = re.compile(r"form (\d+): (.+)")
DRAWING = re.compile(r"title block: (.+)")


def annexure_parts(annexure_id, body):
    """R31.09 Roles per page span under a parent annexure, addressed by printed label not page position."""
    parts = []
    for p, lines in enumerate(read(body)[1], 1):
        first = fold(lines[0]) if lines else ""
        form, drawing = FORM.fullmatch(first), DRAWING.fullmatch(first)
        if form:
            parts.append({"part_id": f"{annexure_id}/form-{form[1]}", "role": "form", "title": lines[0],
                          "parent": annexure_id, "pages": [p]})
        elif drawing:
            slug = re.sub(r"[^a-z0-9]+", "-", drawing[1]).strip("-")
            parts.append({"part_id": f"{annexure_id}/drawing-{slug}", "role": "drawing", "title": lines[0],
                          "parent": annexure_id, "pages": [p]})
        elif parts:
            parts[-1]["pages"].append(p)
        else:
            raise Rejected("unlabelled_first_page")
    ids = [x["part_id"] for x in parts]
    if len(ids) != len(set(ids)):
        raise Rejected("duplicate_part_label")
    return parts


ELIGIBILITY = {"turnover_min_inr", "experience_years", "similar_work_inr"}
DATES = {"bid_due", "bid_opening"}


def _kind(label):
    text = fold(label)
    if any(w in text for w in ("corrigendum", "addendum", "amendment")):
        return "corrigendum"
    if any(w in text for w in ("clarification", "pre-bid", "reply")):
        return "clarification"
    return "unknown"


def record_event(event_id, issuer_label, before, after):
    """R31.10 Keep the issuer's label verbatim; flag eligibility and date changes from a separate field diff."""
    diff = [{"field": f, "before": before.get(f), "after": after[f],
             "class": "eligibility" if f in ELIGIBILITY else "dates" if f in DATES else "other"}
            for f in sorted(after) if before.get(f) != after[f]]
    flags = {"eligibility": any(d["class"] == "eligibility" for d in diff),
             "dates": any(d["class"] == "dates" for d in diff)}
    kind = _kind(issuer_label)
    return {"event_id": event_id, "issuer_label": issuer_label, "kind": kind, "diff": diff, "flags": flags,
            "needs_review": flags["eligibility"] or flags["dates"] or kind == "unknown"}
