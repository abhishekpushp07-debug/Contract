"""Recover ordered, cited answers without guessing at row or lot boundaries."""
import re

from budget.model import fields, number
from policy.model import require
from .evidence import safe

SERIAL = r"Q[0-9]+(?:\.[0-9]+)*(?:\([a-zA-Z0-9]+\))*"
CLAUSE = r"[0-9]+(?:\.[0-9]+)*(?:\([a-zA-Z0-9]+\))*"
LOT = r"[A-Za-z0-9]+(?:[-._][A-Za-z0-9]+)*"
FLAGS = re.IGNORECASE | re.ASCII


def _scope(row, lots):
    printed = row.get("lot")
    if "lot" in row:
        require(printed in lots, "Unknown question lot")
    elif len(lots) == 1:
        printed, = lots
    # Only an explicit terminal scope can stand in for a missing lot column.
    marked = re.search(r"\bfor lot (" + LOT + r") only[?.]?$", row["question"], FLAGS)
    if marked:
        require(marked[1] in lots and printed in (None, marked[1]), "Conflicting printed scope")
        printed = marked[1]
    mentions = re.findall(r"\blot\s+(" + LOT + ")", row["question"], FLAGS)
    if mentions:
        require(printed is not None and all(v == printed for v in mentions),
                "Review conflicting lot references")
    return printed


def _region(row):
    return dict(page=number(row["page"], 9999), row=number(row["row"], 9999))


def _pair(rows, lots):
    require(isinstance(rows, list) and len(rows) <= 256, "Invalid minutes table")
    pairs, uncertain = {}, []
    previous, active = (0, 0), None
    for row in rows:
        at = _region(row)
        here = (at["page"], at["row"])
        require(here > previous, "Unordered or repeated table coordinates")
        if "candidates" in row:
            fields(row, "page row candidates answer")
            ids = row["candidates"]
            require(isinstance(ids, list) and 2 <= len(ids) <= 16
                    and len(set(ids)) == len(ids) and all(i in pairs for i in ids),
                    "Unknown ambiguous candidates")
            for i in ids:
                pairs[i]["warnings"].append("uncertain_alignment")
            uncertain.append(dict(at, candidates=ids, answer=safe(row["answer"])))
            active = None
        elif "continuation" in row:
            fields(row, "page row continuation answer")
            require(active and active == row["continuation"] and
                    (here == (previous[0], previous[1]+1) or here[0] == previous[0]+1),
                    "Orphan or discontinuous response")
            pairs[active]["fragments"].append(dict(at, raw=safe(row["answer"])))
        else:
            fields(row, "page row id question", "answer lot")
            serial = safe(row["id"], 48)
            require(re.fullmatch(SERIAL, serial) and serial not in pairs,
                    "Invalid or repeated question number")
            q = dict(id=serial, question=safe(row["question"]), region=at, lot=_scope(row, lots),
                     fragments=[], warnings=[])
            pairs[serial] = q
            active = serial
            if "answer" in row:
                q["fragments"].append(dict(at, raw=safe(row["answer"])))
        previous = here
    return list(pairs.values()), uncertain


def _clause(q, number, terms):
    matches = []
    if terms and terms["lot"] == q["lot"]:
        matches = [s for s in terms["passages"] if s["kind"] == "clause" and s["number"] == number]
    q["clause_number"] = number
    if len(matches) != 1 or matches[0]["incomplete"] or "unindexed_pages" in terms["warnings"]:
        q["warnings"].append("unresolved_clause")
        return None
    section, = matches
    q["clause"] = dict(hash=terms["hash"], section_id=section["id"], number=number,
                       pages=section["pages"], context=section["context"])
    return section


def _relaxation_request(question, passage):
    """A clause number embedded in an unrelated query gives no support for a concession."""
    if not passage or not passage["requirement"]:
        return False
    wording = " ".join(question.split())
    passive = re.fullmatch(r"(?:can|could|may) clause (" + CLAUSE + r") be relaxed[.?]?", wording, FLAGS)
    if passive:
        return passive[1] == passage["number"]
    request = re.fullmatch(
        r"(?:please |could you )?(?:relax |request (?:a )?relaxation of )"
        r"(?:(?:the )?(experience|certificate) requirement (?:in|under) )?"
        r"clause (" + CLAUSE + r")[.?]?", wording, FLAGS)
    return bool(request and request[2] == passage["number"]
                and (not request[1] or request[1].lower() == passage["requirement"]))


def _read(q, terms, lots):
    q.update(answer=None, status="unanswered", accepted_lot=None, clause_number=None,
             clause=None, corrigendum=None, material=False)
    if q["warnings"]:
        q["status"] = "review"
        return
    if not q["fragments"]:
        return
    q["answer"] = safe("\n".join(f["raw"] for f in q["fragments"]), 4096)
    response = " ".join(q["answer"].split())
    reference = re.fullmatch(r"refer to clause (" + CLAUSE + r")\.?", response, FLAGS)
    unchanged = re.fullmatch(r"as per existing bid\.?", response, FLAGS)
    accepted = re.fullmatch(r"accepted for lot (" + LOT + r")(?: only)?\.?", response, FLAGS)
    refusal = re.fullmatch(r"(?:not agreed|declined|not accepted)\.?", response, FLAGS)
    follow = re.fullmatch(r"(decision to follow in|refer to) (?:corrigendum )?(C[0-9]+)\.?", response, FLAGS)
    relaxed = re.fullmatch(r"clause (" + CLAUSE + r") is relaxed for lot (" + LOT + r")\.?", response, FLAGS)
    if reference:
        q["status"] = "reference"
        _clause(q, reference[1], terms)
    elif unchanged:
        q["status"] = "unchanged"
    elif refusal:
        q["status"] = "declined"
    elif follow:
        q["status"] = "deferred" if follow[1].lower().startswith("decision") else "reference"
        q["corrigendum"] = dict(target=follow[2], relation=q["status"], verified=False)
    elif accepted or relaxed:
        lot = relaxed[2] if relaxed else accepted[1]
        if lot not in lots or q["lot"] not in (None, lot):
            q["status"] = "review"
            q["warnings"].append("conflicting_lot")
        elif accepted:
            q.update(status="accepted", accepted_lot=lot)
        else:
            passage = _clause(q, relaxed[1], terms)
            if _relaxation_request(q["question"], passage) and not terms["warnings"]:
                q.update(status="explicit_relaxation", accepted_lot=lot, material=True)
            else:
                q["status"] = "review"
                q["warnings"].append("check_prior_criterion")
    else:
        q["status"] = "review"
        q["warnings"].append("unclassified_wording")
    if q["lot"] is None and not q["accepted_lot"]:
        q["warnings"].append("unknown_lot")


def parse_rows(rows, lots, terms):
    pairs, unpaired = _pair(rows, lots)
    for q in pairs:
        _read(q, terms, lots)
    audit = dict(queries=len(pairs), replies=sum(q["answer"] is not None for q in pairs),
                 unanswered=[q["id"] for q in pairs if q["status"] == "unanswered"],
                 review=[q["id"] for q in pairs if q["warnings"]])
    return dict(questions=pairs, unpaired=unpaired, audit=audit)
