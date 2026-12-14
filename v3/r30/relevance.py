"""R30 group 1: frozen query sample, tiered ranking, cross-source collapse and top-result review."""
from v3.r30.core import Rejected, digest, reference_key, words

LANGS = ("hi", "en", "zxx")  # zxx: no linguistic content (a bare reference or number)
KINDS = ("text", "reference", "short_name", "numeric_id")
TIERS = ("exact_reference", "identifier", "short_name", "text")
WEIGHTS = (("title", 7), ("lot_titles", 6), ("aliases", 3), ("department", 2), ("reference", 2))


def freeze_sample(queries, selected_on, version):
    """R30.01 Versioned manifest of the original UTF-8 query strings, language tags and selection date."""
    rows, seen = [], set()
    for q in queries:
        if q["qid"] in seen:
            raise Rejected("duplicate_query_id", qid=q["qid"])
        if q["lang"] not in LANGS or q["kind"] not in KINDS:
            raise Rejected("unknown_language_or_kind", qid=q["qid"])
        if type(q["text"]) is not str or not q["text"].strip():
            raise Rejected("empty_query", qid=q["qid"])
        seen.add(q["qid"])
        rows.append({"qid": q["qid"], "lang": q["lang"], "kind": q["kind"], "text": q["text"],
                     "utf8": q["text"].encode("utf-8").hex()})
    body = {"version": version, "selected_on": selected_on, "queries": rows}
    return dict(body, digest=digest(body))


def replay_sample(manifest):
    """R30.01 Return the frozen inputs byte for byte; any edit without a new digest is refused."""
    body = {k: manifest[k] for k in ("version", "selected_on", "queries")}
    if digest(body) != manifest["digest"]:
        raise Rejected("sample_digest_mismatch", version=manifest["version"])
    for row in manifest["queries"]:
        if row["text"].encode("utf-8").hex() != row["utf8"]:
            raise Rejected("query_bytes_changed", qid=row["qid"])
    return [(row["qid"], row["lang"], row["text"]) for row in manifest["queries"]]


def _text_score(doc, qwords):
    """R30.03 Every query word must appear in some field; each word scores once, in its best field."""
    remaining, score = list(dict.fromkeys(qwords)), 0
    for field, weight in WEIGHTS:
        values = doc[field] if isinstance(doc[field], list) else [doc[field] or ""]
        present = {w for v in values for w in words(v)}
        hit = [w for w in remaining if w in present]
        score += weight * len(hit)
        remaining = [w for w in remaining if w not in present]
    return None if remaining or not qwords else score


def classify(doc, q, short):
    """R30.02/R30.03 Return (tier index, text score) for one document, or None when it does not match."""
    qref, qwords = reference_key(q), words(q)
    score = _text_score(doc, qwords) or 0
    if doc["reference"] and any(c.isdecimal() for c in qref) and reference_key(doc["reference"]) == qref:
        return 0, score
    if len(qwords) == 1 and qwords[0].isdecimal() and qwords[0] in words(doc["reference"]):
        return 1, score
    if short.get(q.strip().upper()) == doc["department_id"]:
        return 2, score
    text = _text_score(doc, qwords)
    return None if text is None else (3, text)


def rank(docs, q, short):
    """R30.03 Exact references first, then identifiers, short names and text; popularity only within a tier."""
    hits = []
    for doc in docs:
        found = classify(doc, q, short)
        if found:
            tier, score = found
            hits.append({"doc_id": doc["doc_id"], "invitation_id": doc["invitation_id"],
                         "department_id": doc["department_id"], "tier": TIERS[tier],
                         "score": score + doc["popularity"], "_order": (tier, -(score + doc["popularity"]))})
    hits.sort(key=lambda h: (h["_order"], h["doc_id"]))
    for position, hit in enumerate(hits, 1):
        del hit["_order"]
        hit["rank"] = position
    return hits


def department_check(docs, pairs, short):
    """R30.02 Compare each short name or numeric ID's top result to its expected canonical department."""
    rows = []
    for pair in pairs:
        ranked = rank(docs, pair["query"], short)
        top = ranked[0] if ranked else None
        rows.append({"query": pair["query"], "kind": pair["kind"], "expected": pair["department_id"],
                     "top_department": top and top["department_id"], "top_doc": top and top["doc_id"],
                     "top_tier": top and top["tier"],
                     "ok": bool(top) and top["department_id"] == pair["department_id"]})
    return {"rows": rows, "passed": all(r["ok"] for r in rows)}


def rank_unique(docs, q, short):
    """R30.04 Collapse verified copies by canonical invitation ID; the best copy keeps every locator."""
    index = {d["doc_id"]: d for d in docs}
    if len(index) != len(docs):
        raise Rejected("duplicate_doc_id")
    groups, unverified = {}, []
    for hit in rank(docs, q, short):
        source = index[hit["doc_id"]]["source"]
        if not source["verified"]:
            unverified.append(hit["doc_id"])
            continue
        group = groups.setdefault(hit["invitation_id"], dict(hit, copies=[], locators=[]))
        group["copies"].append(hit["doc_id"])
        group["locators"] = sorted(set(group["locators"]) | {source["locator"]})
    results = sorted(groups.values(), key=lambda g: g["rank"])
    for position, group in enumerate(results, 1):
        group["copy_rank"], group["rank"] = group["rank"], position
    return {"results": results, "unverified": unverified}


def review(expected, ranked_ids, cutoff):
    """R30.05 Diff expected IDs against the top results: missing (with actual rank) and irrelevant hits."""
    if len(set(ranked_ids)) != len(ranked_ids):
        raise Rejected("duplicate_result_id")
    position = {doc_id: i for i, doc_id in enumerate(ranked_ids, 1)}
    top = ranked_ids[:cutoff]
    missing = [{"id": e, "rank": position.get(e)} for e in sorted(expected) if e not in top]
    irrelevant = [{"id": doc_id, "rank": i} for i, doc_id in enumerate(top, 1) if doc_id not in expected]
    found = [{"id": doc_id, "rank": i} for i, doc_id in enumerate(top, 1) if doc_id in expected]
    return {"cutoff": cutoff, "found": found, "missing": missing, "irrelevant": irrelevant,
            "passed": not missing and not irrelevant}
