"""Find supported document roles in one verified, offline invitation."""
from base64 import b64decode
import json
import re

from identity.model import MAX_INPUT, encode
from lots.model import bounded, plain
from manifest import discover
from policy.model import fields, require
from validators.metadata import utc
from .readers import read

# Match complete headings only. Neither "see NIT" nor "not a BOQ" is a title.
TITLES = {
    "notice inviting tender": "nit", "nit": "nit",
    "short notice": "short_notice", "short tender notice": "short_notice",
    "short tender advertisement": "short_notice", "संक्षिप्त निविदा सूचना": "short_notice",
    "detailed notice inviting tender": "detailed_notice", "detailed tender notice": "detailed_notice",
    "standard bidding document": "sbd", "standard bidding documents": "sbd", "sbd": "sbd",
    "specific conditions": "specific_conditions", "special conditions": "specific_conditions",
    "special conditions of contract": "specific_conditions",
    "particular conditions of contract": "specific_conditions",
    "particular conditions": "specific_conditions",
    "commercial bid form": "commercial_bid_form", "financial offer declaration": "commercial_bid_form",
    "technical specifications": "specification", "technical specification": "specification",
    "material and testing requirements": "specification",
    "eligibility annexure": "eligibility_annexure", "eligibility certificates": "eligibility_annexure",
    "turnover affidavit": "eligibility_annexure", "qualification certificates": "eligibility_annexure",
    "pre-bid meeting minutes": "pre_bid_minutes", "minutes of pre-bid meeting": "pre_bid_minutes",
    "corrigendum": "corrigendum", "addendum": "corrigendum",
    "letter of award": "letter_of_award", "letter of acceptance": "letter_of_award",
}
LABELS = {**TITLES, "bill of quantities": "boq", "boq": "boq",
          "drawing": "drawing", "drawings": "drawing"}
ROLES = frozenset(LABELS.values())


def _name(text):
    return " ".join(text.casefold().split())


def _sections(pages):
    for i, lines in enumerate(pages, 1):
        if lines and _name(lines[0]) in ("contents", "table of contents"):
            yield i, 1, lines
            continue
        starts = [0] + [j for j, text in enumerate(lines) if j and _name(text).startswith("section: ")]
        for start, stop in zip(starts, starts[1:] + [len(lines)]):
            yield i, start + 1, lines[start:stop]


def _pages(pages, obtained):
    for i, line, page in _sections(pages):
        if not page:
            continue
        title = page[0]
        normalized = _name(title)
        if normalized in ("contents", "table of contents"):
            for j, raw in enumerate(page[1:], 2):
                entry = re.sub(r" \.{2,} [0-9]+$", "", _name(raw))
                entry = entry.removeprefix("section: ")
                if entry in LABELS:
                    yield dict(role=LABELS[entry], kind="contents", page=i, line=j, raw=raw,
                               candidate=True)
            continue
        if normalized.startswith("title block: "):
            if normalized[13:] in ("site plan", "engineering drawing", "layout plan",
                                    "section drawing", "foundation plan", "general arrangement"):
                yield dict(role="drawing", kind="title_block", page=i, line=line, raw=title,
                           scale=next((v for v in page if re.fullmatch(r"Scale: 1:[1-9]\d*", v)), None))
            continue
        if normalized.startswith("section: "):
            kind = "section"
            normalized = normalized[9:]
        else:
            kind = "cover" if i == 1 else "section"
        role = TITLES.get(normalized)
        if not role:
            continue
        evidence = dict(role=role, kind=kind, page=i, line=line, raw=title)
        if role == "pre_bid_minutes":
            meetings = [(j, v[9:]) for j, v in enumerate(page, line) if v.startswith("Meeting: ")]
            if meetings:
                require(len(meetings) == 1 and utc(meetings[0][1]) <= utc(obtained),
                        "Invalid meeting time")
                evidence.update(meeting_at=meetings[0][1], meeting_line=meetings[0][0])
        yield evidence


def _positive(text):
    return bool(re.fullmatch(r"[0-9]{1,15}(?:\.[0-9]{1,6})?", text) and re.search(r"[1-9]", text))


def _words(value):
    return re.sub(r"[\W_]+", " ", value.casefold()).strip()


def _pricing_sheet(name):
    """A priced historical table has the same columns as a current offer."""
    words = _words(name)
    if re.search(r"\b(?:eligibil\w*|qualif\w*|certificat\w*|turnover|experience|performance|"
                 r"past|prior|previous\w*|histor\w*|old|earlier|former|completed|executed|"
                 r"awards?|awarded|delivered|reference|similar|archiv\w*)\b", words):
        return False
    return bool(re.search(r"\b(?:boq\d*|b o q|quantit(?:y|ies)|rates?|prices?|priced|pricing|"
                          r"financial bid|commercial bid|financial offer|work item|items|schedule|quotation)\b", words))


def _historical_item(description):
    """Separate the work being priced from the source of its materials."""
    text = _words(description)
    # Future obligations describe the requested work. Past delivery records
    # and dates still count as historical even in a sheet titled "Prices".
    text = re.sub(r"\b(?:to|must|shall|will) be (?:delivered|supplied|completed|executed)\b",
                  " ", text)
    if re.search(r"\b(?:supplied|delivered)\b.{0,64}\b(?:19|20)\d{2}\b", text):
        return True
    action = re.match(r"(?:install|commission|test|fit|mount|connect|lay|inspect|transport|"
                      r"erect|assemble|repair|replace|maintain|remove|use|"
                      r"installation|assembly|commissioning|testing|fitting|replacement)\b", text)
    if action:
        # The service is being priced, even if the equipment has already
        # arrived. Keep separate evidence of a previous contract or award.
        text = re.sub(r"\b(?:previously )?(?:delivered|supplied)\b", " ", text)
    return bool(re.search(r"\b(?:completed|executed|awarded|delivered|supplied|previously|"
                          r"historic(?:al)?|experience|past performance|track record)\b"
                          r"|\b(?:prior|past|previous|earlier|former|old|similar)\b.{0,48}"
                          r"\b(?:works?|awards?|orders?|contracts?|projects?)\b"
                          r"|\b(?:19|20)\d{2} (?:awards?|contracts?|projects?)\b", text))


def _item_table(rows):
    """Require aligned pricing columns and at least one actual work item."""
    if len(rows) < 2:
        return False
    names = [_name(cell) for cell in rows[0]]
    aliases = {"work item": "item", "description of work": "item", "item description": "item",
               "qty": "quantity", "unit rate": "rate", "unit price": "rate"}
    names = [aliases.get(name, name) for name in names]
    if len(set(names)) != len(names) or not {"item", "quantity", "rate"}.issubset(names):
        return False
    if not set(names) <= {"item", "quantity", "rate", "unit", "amount", "serial", "item no."}:
        return False
    for row in rows[1:]:
        if len(row) != len(names):
            return False
        data = dict(zip(names, row))
        if (not any(c.isalpha() for c in data["item"]) or _historical_item(data["item"])
                or not _positive(data["quantity"]) or not _positive(data["rate"])):
            return False
    return True


def _sheets(sheets):
    for index, (name, rows) in enumerate(sheets.items(), 1):
        if not rows or not rows[0]:
            continue
        sheet = _name(name)
        headings = [_name(value) for value in rows[0]]
        eligibility = (sheet in {"eligibility", "certificates", "qualification", "eligibility certificates"}
                       or "eligibility certificate" in headings)
        if eligibility and headings[0] in {"certificate", "eligibility certificate", "turnover affidavit",
                                         "qualification certificate", "turnover certificate"}:
            role = "eligibility_annexure"
        elif not eligibility and _pricing_sheet(sheet) and _item_table(rows):
            role = "boq"
        else:
            continue
        yield dict(role=role, kind="sheet", sheet=index, name=name, first_row=1,
                   headers=rows[0], sample=rows[1] if len(rows) > 1 else None)


def _classify(doc, copy, withdrawn):
    supported, candidates, warnings, evidence = [], [], [], []
    kind = None
    if doc["state"] == "verified_retrieved" and not withdrawn:
        receipt = doc["last_attempt"]
        kind, contents = read(b64decode(copy["body_b64"], validate=True))
        if kind == "unreadable":
            warnings.append("unreadable_layout")
        else:
            matches = _sheets(contents) if kind == "xlsx" else _pages(contents, receipt["at"])
            for match in matches:
                require(len(evidence) < 256, "Too many matches")
                match.update(sha256=receipt["sha256"], retrieved_at=receipt["at"])
                evidence.append(match)
                target = candidates if match.get("candidate") else supported
                if match["role"] not in target:
                    target.append(match["role"])
        for ref in doc["references"]:
            title = (ref["filename"] or "").rsplit(".", 1)[0]
            if _name(title) == "संक्षिप्त निविदा सूचना":
                evidence.append(dict(kind="filename", reference_id=ref["reference_id"], candidate=True,
                                     role="short_notice", raw=title))
                if "short_notice" not in candidates:
                    candidates.append("short_notice")
    else:
        warnings.append("withdrawn" if withdrawn else "no_current_reviewed_copy")
    candidates = [role for role in candidates if role not in supported]
    if candidates:
        warnings.append("candidate_requires_review")
    if not supported and not candidates:
        warnings.append("unknown_role")
    conflicts = []
    for ref in doc["references"]:
        claim = LABELS.get(_name(ref["label"] or ""))
        if not claim:
            claim = {"nit": "nit", "sbd": "sbd", "drawing": "drawing",
                     "boq": "boq", "amendment": "corrigendum"}.get(doc["role"])
        if claim and supported and claim not in supported:
            conflicts.append(dict(reference_id=ref["reference_id"], label=ref["label"],
                                  claimed_role=claim, supported_roles=supported.copy()))
    if conflicts:
        warnings.append("portal_role_conflict")
    doc.update(manifest_role=doc.pop("role"), format=kind, roles=supported, candidates=candidates,
               evidence=evidence, conflicts=conflicts, pricing_boq_supported="boq" in supported,
               warnings=warnings, needs_review=bool(warnings),
               status="supported" if supported else "candidate" if candidates else "unknown")


def _audit(sample, documents):
    seen, results = set(), []
    for case in bounded(sample, "audit", 512):
        fields(case, "document_id revision_id sha256 roles citation")
        doc_id = plain(case["document_id"], 128)
        doc = documents.get(doc_id)
        require(doc and doc_id not in seen and doc["state"] == "verified_retrieved"
                and doc["revision_id"] == case["revision_id"]
                and doc["last_attempt"]["sha256"] == case["sha256"]
                and "withdrawn" not in doc["warnings"], "Invalid audit binding")
        seen.add(doc_id)
        plain(case["citation"])
        roles = bounded(case["roles"], "roles", len(ROLES))
        require(roles and all(type(r) is str and r in ROLES for r in roles)
                and len(roles) == len(set(roles)), "Expected reviewed roles")
        results.append(dict(case, matched=set(doc["roles"]) == set(roles)))
    count = sum(r["matched"] for r in results)
    return dict(reviewed=len(results), correct=count, accuracy=f"{count}/{len(results)}" if results else None,
                results=results)


def classify(panel):
    """Classify all visible C041 expectations without expanding their access."""
    fields(panel, "manifest processed_at", "audit")
    frozen = encode(panel).encode()
    require(len(frozen) <= MAX_INPUT, "Panel too large")
    panel = json.loads(frozen)
    processed_at = panel["processed_at"]
    now = utc(processed_at)
    report = discover(panel["manifest"])
    copies = {r["document_id"]: r["attempts"][-1] for r in panel["manifest"].get("reviews", [])
              if r.get("attempts")}
    index = {d["document_id"]: d for d in report["documents"]}
    withdrawn = {lot["lot_id"] for lot in report["lots"] if lot["status"] == "withdrawn"}
    for doc_id, doc in index.items():
        clocks = []
        for ref in doc["references"]:
            source = report["sources"][ref["evidence"]["source_id"]]
            clocks.extend(source[k] for k in ("observed_at", "fetched_at", "processed_at") if k in source)
        if doc["review"]:
            clocks.append(doc["review"]["observed_at"])
        if doc["last_attempt"]:
            clocks.append(doc["last_attempt"]["at"])
        require(all(utc(t) <= now for t in clocks), "Processing predates evidence")
        _classify(doc, copies.get(doc_id), doc["lot_id"] in withdrawn)
    report.update(processed_at=processed_at, audit=_audit(panel.get("audit", []), index),
                  manifest_warnings=report.pop("warnings"),
                  review_queue=[i for i, doc in index.items() if doc["needs_review"]])
    return report


def validate(panel, report):
    """Replay an editable private decision before relying on its classifications."""
    fresh = classify(panel)
    require(isinstance(report, dict) and isinstance(report.get("documents"), list)
            and len(report["documents"]) == len(fresh["documents"]), "Document count mismatch")
    for doc, source in zip(report["documents"], fresh["documents"]):
        require(isinstance(doc, dict) and doc.get("document_id") == source["document_id"]
                and doc.get("revision_id") == source["revision_id"], "Document identity mismatch")
        require(doc.get("roles") == source["roles"], "Supported roles differ from evidence")
    require(encode(report) == encode(fresh), "Document decision does not match source evidence")
    return fresh
