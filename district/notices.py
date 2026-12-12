"""Conservative labels, notice identity and independent sample reconciliation."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
import re

from policy.model import fields, require, rows, text
from .reader import _SECRET, normalize


_INVITATIONS = {"quotation", "short_term_tender", "tender"}
_EXCLUSIONS = {
    "recruitment": r"\b(?:recruitment|shortlist(?:ed)?|interviews?|vacanc(?:y|ies)|hiring)\b|भर्ती|भरती|साक्षात्कार",
    "result": r"\b(?:results?|awards?|awarded|successful (?:bidder|tenderer)s?|comparative statement)\b|परिणाम|निविदा स्वीकृति",
    "disposal": r"\b(?:auction|disposal|sale of (?:scrap|obsolete))\b|नीलामी|लिलाव",
    "revision": r"\b(?:cancel(?:led|ed|lation)?|corrigend(?:um|a)|amendment|extension|postponed)\b|रद्द|निरस्त|शुद्धिपत्र",
}
_POSITIVES = {
    "quotation": r"\b(?:sealed quotations?|quotations? (?:are )?(?:invited|invitation)|inviting quotations?|rfq)\b|कोटेशन आमंत्र|दरपत्रक",
    "short_term_tender": r"\bshort[ -]term tenders?\b|अल्प[ -]?कालीन निविदा",
    "tender": r"\b(?:tender (?:invitation|notice)|inviting (?:[a-z]+ ){0,5}tenders?|tenders? (?:are )?invited|nit)\b|निविदा (?:आमंत्र|सूचना)|निविदा हेतु",
}


def classify(titles, fields):
    """A positive label describes printed wording only. An exclusion takes precedence."""
    status = [cell for cell in fields if cell["name"] == "status"]
    for rules, cells in ((_EXCLUSIONS, titles + status), (_POSITIVES, titles)):
        for kind, pattern in rules.items():
            for cell in cells:
                found = re.search(pattern, normalize(cell["raw"]))
                if found:
                    return dict(kind=kind, invitation=kind in _INVITATIONS, confidence="rule",
                                column=cell["column"], matched=found[0])
    return dict(kind=None, invitation=False, confidence="pending", column=None, matched=None)


def invitation_results(notices):
    """Return one representative per invitation, holding contradictory groups."""
    return [notice["id"] for notice in notices
            if all(item["classification"]["invitation"] for item in notice["appearances"])]


def _identity(item):
    # Require one confirmed document, no other unresolved references, and
    # the same printed dates. Annexures can be shared boilerplate.
    if len(item["files"]) != 1 or item["unresolved"] or item["details"]:
        return None
    file = item["files"][0]
    if not file["sha256"] or file["role"] != "file":
        return None
    return (file["sha256"], item["start"], item["end"])


def _compatible(left, right):
    old = {entry["language"]: entry["raw"] for entry in left["titles"]}
    new = {entry["language"]: entry["raw"] for entry in right["titles"]}
    # Compare one current and one archived appearance, or two distinct
    # language editions. Never collapse repeated rows within the same page.
    classes = {entry["classification"]["kind"] for entry in (left, right)}
    if len(classes) > 1 and classes.intersection(_EXCLUSIONS):
        return False
    if left["page"] == right["page"]:
        return False
    shared = old.keys() & new.keys()
    if shared:
        return (left["route"] != right["route"]
                and all(old[lang] == new[lang] for lang in shared))
    return set(old) | set(new) == {"hi", "en"}


def canonicalize(items, source_key, warnings):
    groups = defaultdict(list)
    for item in items:
        key = _identity(item)
        if key:
            groups[key].append(item)
    notices, linked = [], set()
    for item in items:
        if item["reference"] in linked:
            continue
        key = _identity(item)
        group = groups.get(key, [])
        evidence, movement = None, None
        if len(group) == 2 and _compatible(*group):
            entries = sorted(group, key=lambda entry: entry["observed_at"])
            linked.update(entry["reference"] for entry in entries)
            evidence = dict(kind="identical_notice_bytes", sha256=key[0])
            first, last = entries
            if (first["route"] == "current" and last["route"] == "archive"
                    and first["observed_at"] < last["observed_at"]):
                movement = dict(previous=first["reference"], archived=last["reference"],
                                at=last["observed_at"])
        else:
            entries = [item]
            if len(group) > 1:
                warnings.append(dict(code="identity_ambiguous", reference=item["reference"]))
        identity = [source_key, key] if evidence else [source_key, item["reference"]]
        notice_id = sha256(json.dumps(identity, ensure_ascii=False).encode()).hexdigest()
        notices.append(dict(id=notice_id, appearances=entries, confirmation=evidence, movement=movement))
    return notices


def confidence(notices):
    states = Counter()
    for notice in notices:
        kinds = {item["classification"]["kind"] for item in notice["appearances"]}
        kind = kinds.pop() if len(kinds) == 1 else None
        states[kind or "pending"] += 1
    return dict(total=len(notices), pending=states["pending"],
                classified=len(notices) - states["pending"], counts=dict(sorted(states.items())))


def audit(sample, items, parsed_routes):
    """Require a unique match in both directions within this board."""
    require(len(rows(sample, "sample")) <= 128, "Too many sample rows")
    matches, used = {}, Counter()
    for row in sample:
        fields(row, "id route title_fragment start end links")
        for field in ("id", "title_fragment", "start", "end"):
            value = text(row[field], field)
            require(len(value) <= 256 and value.isprintable() and not _SECRET.search(value),
                    "Invalid sample value")
        require(row["id"] not in matches and row["route"] in ("current", "archive")
                and type(row["links"]) is int and 0 <= row["links"] <= 1024,
                "Invalid sample")
        candidates = [item["reference"] for item in items
                      if all(item[k] == row[k] for k in ("route", "start", "end"))
                      and not item["unresolved"] and len(item["files"]) == row["links"]
                      and any(normalize(row["title_fragment"]) in normalize(title["raw"])
                              for title in item["titles"])]
        matches[row["id"]] = (candidates, row["route"])
        used.update(candidates)
    result = []
    for name, (candidates, route) in matches.items():
        confirmed = len(candidates) == 1 and used[candidates[0]] == 1
        state = "matched" if confirmed else "ambiguous" if candidates else "missing"
        if route not in parsed_routes:
            state = "unassessed"
        result.append(dict(id=name, state=state, reference=candidates[0] if confirmed else None))
    return result
