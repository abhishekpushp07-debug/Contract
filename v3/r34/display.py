"""R34 Group 5 (contractor display): fixed sections, typed locators, governing clarifications, warnings, no verdicts."""
import re

from tables import reopen as reopen_table  # reuse the table reader's cell reopen
from workbook import inspect_sheets  # reuse the inert OOXML reader
from v3.r34.core import Rejected, fold
from v3.r34.source import reopen as reopen_span

SECTIONS = (("experience", "Experience"), ("turnover", "Turnover"), ("other", "Other conditions"))
GAP = "No clause located in the cited documents. This is not a waiver and no eligibility is inferred."
MESSAGES = {"illegible": "Text could not be read in full; open the official page.",
            "awaiting_verification": "Readable, but not yet checked against the official copy."}
REQUEST = ("tender_id", "lot_id")
FORBIDDEN = re.compile(r"eligib|verdict|qualif(?:y|ies|ied)|score|pass_fail|profile", re.I)
ISSUED = re.compile(r"\bDate of (?:issue|order): (?P<d>[0-9]{2})\.(?P<m>[0-9]{2})\.(?P<y>[0-9]{4})", re.I)
REVISES = re.compile(r"\bClause (?P<clause>[0-9]+(?:\.[0-9]+)*) is revised:\s*(?P<text>.+)$", re.I)


def shown(rule_id, criterion, text, locator, legibility="legible", verification="pending"):
    """R34.24 One displayed condition: legibility and verification kept apart, the warning derived from both."""
    warning = "illegible" if legibility == "illegible" else (
        "awaiting_verification" if verification != "verified" else None)
    return {"id": rule_id, "criterion": criterion, "text": text if legibility == "legible" else None,
            "legibility": legibility, "verification": verification, "warning": warning,
            "message": MESSAGES.get(warning), "locator": locator}


def card(tender_id, lot_id, rules):
    """R34.21 Fixed section list; an empty section carries an explicit evidence gap, never a silent omission."""
    keys = [k for k, _ in SECTIONS]
    stray = sorted({r["criterion"] for r in rules} - set(keys))
    if stray:
        raise Rejected("unknown_category", categories=stray)
    sections = []
    for key, title in SECTIONS:
        items = [r for r in rules if r["criterion"] == key]
        sections.append({"key": key, "title": title, "rules": items, "gap": None if items else GAP})
    return check_card({"tender": tender_id, "lot": lot_id, "sections": sections,
                       "ai": {"calls": 0, "spend_ceiling": "0"}, "synthetic": True})


def table_locator(saved, report, index):
    """R34.22 Typed locator for one table row: file version, page, row and each cell's reopenable locator."""
    row = report["rows"][index]
    cells = [report["cells"][c - 1] for c in row["cells"]]
    return {"type": "table_row", "file": saved["hash"], "page": row["page"], "row": row["id"],
            "quote": " | ".join(c["text"] for c in cells), "cells": [c["locator"] for c in cells]}


def sheet_locator(book, sheet, cell):
    """R34.22 Typed locator for one workbook cell, bound to the workbook digest and sheet part."""
    found = [s for s in book["sheets"] if s["name"] == sheet]
    if len(found) != 1 or cell not in found[0]["cells"]:
        raise Rejected("cell_not_found", sheet=sheet, cell=cell)
    entry = found[0]["cells"][cell]
    return {"type": "sheet_cell", "file": entry["evidence"]["sha256"], "sheet": sheet, "cell": cell,
            "part": entry["evidence"]["part"], "quote": entry["value"]}


def resolve(locator, files):
    """R34.22 Reopen a displayed rule's locator against the exact cited file version."""
    if locator["file"] not in files:
        raise Rejected("version_unavailable", file=locator["file"])
    held = files[locator["file"]]
    if locator["type"] == "pdf_span":
        return reopen_span(held, locator)
    if locator["type"] == "table_row":
        text = " | ".join(reopen_table(held, c)["text"] for c in locator["cells"])
        if text != locator["quote"]:
            raise Rejected("quote_mismatch", row=locator["row"])
        return {"page": locator["page"], "row": locator["row"], "text": text}
    if locator["type"] == "sheet_cell":
        book = inspect_sheets(held)
        sheets = [s for s in book["sheets"] if s["name"] == locator["sheet"]]
        cell = sheets[0]["cells"].get(locator["cell"]) if len(sheets) == 1 else None
        if cell is None:
            raise Rejected("cell_not_found", sheet=locator["sheet"], cell=locator["cell"])
        if cell["value"] != locator["quote"]:
            raise Rejected("quote_mismatch", sheet=locator["sheet"], cell=locator["cell"], found=cell["value"])
        if (cell["evidence"]["sha256"], cell["evidence"]["part"]) != (locator["file"], locator["part"]):
            raise Rejected("locator_mismatch", sheet=locator["sheet"], cell=locator["cell"])
        return {"sheet": locator["sheet"], "cell": locator["cell"], "text": cell["value"]}
    raise Rejected("unknown_locator_type", type=locator["type"])


def printed_date(packet):
    hits = [(n, m) for n in packet.numbers() for m in [ISSUED.search(packet.text(n))] if m]
    if len(hits) != 1:
        raise Rejected("printed_date_missing" if not hits else "printed_date_ambiguous", document=packet.name)
    n, m = hits[0]
    return f"{m['y']}-{m['m']}-{m['d']}", packet.cite(n, m[0])


def governing(invitation, clarifications, topic):
    """R34.23 Join a clause to the clarification that revises it; the card date is the order's own printed date."""
    base = [n for n in invitation.numbers() if fold(topic) in fold(invitation.text(n)) and n.count(".")]
    if len(base) != 1:
        raise Rejected("topic_clause_not_found", topic=topic)
    issued, _ = printed_date(invitation)
    out = {"topic": topic, "base": invitation.cite(base[0]), "invitation_date": issued}
    found = []
    for packet, record in clarifications:
        for n in packet.numbers():
            m = REVISES.search(packet.text(n))
            if not m or m["clause"] != base[0] or fold(topic) not in fold(m["text"]):
                continue
            day, day_cite = printed_date(packet)
            warnings = [] if record.get("date") == day else ["register_date_mismatch"]
            found.append({"document": record["document"], "date": day, "date_citation": day_cite,
                          "citation": packet.cite(n, m["text"]), "text": m["text"], "warnings": warnings})
    later = sorted((f for f in found if f["date"] > issued), key=lambda f: f["date"])
    if not later:
        reason = "clarification_not_after_invitation" if found else "no_clarification"
        state = "withheld" if found else "base_clause"
        return dict(out, state=state, reason=reason, text=None if found else invitation.text(base[0]),
                    governing=None, official=[out["base"], *[f["citation"] for f in found]])
    rule = later[-1]
    return dict(out, state="governed_by_clarification", text=rule["text"], warnings=rule["warnings"],
                governing={k: rule[k] for k in ("document", "date", "date_citation", "citation")})


def legibility(packet, n):
    """R34.24 A clause is legible only when its page was indexed and its text is complete."""
    section = packet.clause(n)
    page = section["citations"][0]["locator"]["page"]
    return "illegible" if section["incomplete"] or not packet.pages[page]["indexed"] else "legible"


def condition(packet, n, criterion, reviews):
    return shown(f"{criterion}:{n}", criterion, packet.text(n), packet.cite(n), legibility(packet, n),
                 reviews.get(n, "pending"))


def request(params):
    """R34.25 Anonymous card requests carry the tender and lot IDs only; any profile input is refused."""
    extra = sorted(set(params) - set(REQUEST))
    if extra:
        raise Rejected("profile_input_refused", fields=extra)
    if not all(isinstance(params.get(k), str) and params[k] for k in REQUEST):
        raise Rejected("ids_required")
    return {k: params[k] for k in REQUEST}


def _keys(value, path=""):
    if isinstance(value, dict):
        for k, v in value.items():
            yield f"{path}.{k}" if path else k, k
            yield from _keys(v, f"{path}.{k}" if path else k)
    elif isinstance(value, list):
        for i, v in enumerate(value):
            yield from _keys(v, f"{path}[{i}]")


def check_card(value):
    """R34.25 The response schema has no verdict, score or profile field anywhere."""
    for path, key in _keys(value):
        if FORBIDDEN.search(key):
            raise Rejected("verdict_field_refused", field=path)
    if value.get("ai", {}).get("calls") != 0 or value.get("ai", {}).get("spend_ceiling") != "0":
        raise Rejected("paid_ai_not_allowed")
    return value


def render(params, store):
    """R34.25 Public rule data looked up by tender and lot IDs alone."""
    ids = request(params)
    return card(ids["tender_id"], ids["lot_id"], store.get((ids["tender_id"], ids["lot_id"]), []))
