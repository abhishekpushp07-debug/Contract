"""R26 group 3: reference, bilingual title, department and category matching."""
import re
import unicodedata

from taxonomy.rules import path
from v3.r26.core import Rejected, fold, words


def lookup_key(raw):
    """R26.12 Whole-reference key: letter and digit runs in order, any separator run treated alike."""
    text = unicodedata.normalize("NFKC", raw).casefold()
    return "/".join(re.findall(r"\d+|[^\W\d_]+", text))


def reference_record(raw):
    """R26.11 Keep the issuer's verbatim reference beside its separate lookup key."""
    if not isinstance(raw, str) or not lookup_key(raw):
        raise Rejected("empty_reference")
    return {"verbatim": raw, "key": lookup_key(raw)}


def card_text(doc):
    """R26.11 Card text uses the verbatim field, never the lookup key."""
    return f"{doc['reference']['verbatim']} | {doc['title']}"


def reference_index(docs):
    index = {}
    for doc in docs:
        index.setdefault(doc["reference"]["key"], []).append(doc["notice_id"])
    return {k: sorted(v) for k, v in index.items()}


def find_reference(index, query):
    """R26.12 Equality on whole normalized keys, so a longer identifier never matches."""
    return index.get(lookup_key(query), [])


def title_postings(notices):
    """R26.13 Per-language postings from NFC-normalized title variants, merged on notice ID at query time."""
    postings = {}
    for notice in notices:
        for lang, title in sorted(notice["titles"].items()):
            for token in words(title):
                postings.setdefault(lang, {}).setdefault(token, set()).add(notice["notice_id"])
    return postings


def search_titles(postings, query):
    wanted = words(query)
    if not wanted:
        return []
    hits = set()
    for table in postings.values():
        found = [table.get(w, set()) for w in wanted]
        hits |= set.intersection(*found)
    return sorted(hits)


def expand_abbreviation(records, term, scope):
    """R26.14 Expand only a unique verified alias for this scope; ambiguous initials stay unexpanded."""
    found = {(r["department_id"], r["full_name"]) for r in records
             if r["verified"] and r["scope"] == scope and fold(r["abbreviation"]) == fold(term)}
    if len(found) > 1:
        return {"expanded": None, "reason": "ambiguous_abbreviation", "candidates": sorted(d for d, _ in found)}
    if not found:
        return {"expanded": None, "reason": "no_verified_alias", "candidates": []}
    department_id, full_name = next(iter(found))
    return {"expanded": full_name, "department_id": department_id, "reason": "unique_verified_alias",
            "candidates": [department_id]}


def search_department(notices, records, term, scope):
    """R26.14 Match the department text itself, or the expanded full name of a unique verified alias."""
    expansion = expand_abbreviation(records, term, scope)
    wanted = [fold(term)] + ([fold(expansion["expanded"])] if expansion["expanded"] else [])
    hits = sorted(n["notice_id"] for n in notices
                  if n["scope"] == scope and any(w == fold(n["department"]) for w in wanted))
    return {"hits": hits, "expansion": expansion}


def resolve_category(term, table, edition):
    """R26.15 Resolve a saved term to a category ID with the alias table pinned to the index edition."""
    if table["edition"] != edition:
        raise Rejected("alias_edition_mismatch", table=table["edition"], index=edition)
    entry = table["aliases"].get(fold(term))
    if entry is None:
        raise Rejected("unknown_category_term", term=term)
    if not entry["approved"]:
        raise Rejected("unapproved_alias", term=term)
    path(entry["category"], "T3")
    return entry["category"]


def search_category(docs, saved_query, table, edition):
    category = resolve_category(saved_query["category"], table, edition)
    hits = sorted(d["notice_id"] for d in docs if category in path(d["category"], "T3"))
    return {"category": category, "hits": hits}
