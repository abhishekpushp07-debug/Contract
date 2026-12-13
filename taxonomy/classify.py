"""Run classification and faceting on a bounded group of private snapshots."""
from collections import Counter
import json
import re

from detail import inspect
from policy.model import fields, require, rows, text
from .rules import SPLIT, key, path, publisher_code, read_scope


LIMIT = 1024 * 1024
_MAX_RECORDS = 64
_EXTRA = {"principal scope": "principal", "work description": "scope",
          "scope of work": "scope", "secondary scope": "secondary",
          "schedule": "schedule", "amendment": "amendment"}
_PRIORITY = ("principal", "scope", "title", "schedule", "item", "amendment", "secondary")


def _bounded(evidence):
    """Bound direct Python input too, including deep, cyclic or shared structures."""
    stack = [(evidence, 0)]
    total = nodes = 0
    while stack:
        value, depth = stack.pop()
        nodes += 1
        require(depth <= 16 and nodes <= 30000, "Input structure too large")
        if type(value) in (dict, list):
            require(len(value) <= 256, "Collection too large")
            if type(value) is dict:
                for name in value:
                    require(type(name) is str and len(name) <= 128, "Invalid field name")
                    stack.append((name, depth + 1))
                value = value.values()
            stack.extend((item, depth + 1) for item in value)
        elif type(value) is str:
            total += len(value)
            require(total <= LIMIT, "Input text too large")
        else:
            require(value is None or type(value) is bool
                    or (type(value) is int and value.bit_length() <= 64), "Invalid scalar")
    require(len(json.dumps(evidence, ensure_ascii=False, separators=(",", ":")).encode()) <= LIMIT,
            "Evidence too large")


def _labels(labels, version):
    labels = rows(labels, "categories")
    for name in labels:
        path(name, version)
    require(len(labels) == len(set(labels)), "Repeated category")
    return labels[:]


def _reference(value):
    value = text(value, "review")
    require(len(value) <= 256 and value.isprintable() and "://" not in value, "Bad review citation")
    return value


def _inspect(panel):
    # The underlying detail reader owns ID, citation, tenant, digest, access
    # and time checks. Never accept a previously derived assignment as evidence.
    fields(panel, "identity request capture", "max_bytes budget_ms")
    result = inspect(panel)
    require(result["status"] == "parsed", "A parsed detail is required")
    source = result["source"]
    identifier = result["fields"]["official_id"]["raw"]
    require(all(len(x) <= 256 and x.isprintable() for x in (
        source["selector"], source["tenant"], identifier)), "Bad detail scope")
    return result, (source["source_key"], source["selector"], identifier)


def _aliases(items, version, scopes):
    rules = {}
    for item in rows(items, "aliases"):
        fields(item, "source_key selector label category review", "revoked_by")
        scope = (text(item["source_key"], "source_key"), text(item["selector"], "selector"))
        require(scope in scopes, "Alias outside panel")
        label = key(_reference(item["label"]))
        path(item["category"], version)
        _reference(item["review"])
        if "revoked_by" in item:
            _reference(item["revoked_by"])
        token = (*scope, label)
        require(token not in rules, "Duplicate source alias")
        rules[token] = item.copy()
    return rules


def _clauses(detail):
    clauses = {"title": [detail["fields"]["title"]]}
    for item in detail["unmapped"]:
        label = key(item["label"])
        page = re.fullmatch(r"item list p([1-9][0-9]{0,3})", label)
        role = "item" if page else _EXTRA.get(label)
        if role:
            clause = dict(item, page=int(page[1])) if page else item
            clauses.setdefault(role, []).append(clause)
    require(len(clauses.get("principal", [])) <= 1, "Ambiguous principal")
    # Explicit scope outranks titles that may name only the larger project.
    if "principal" in clauses or "scope" in clauses:
        del clauses["title"]
    return clauses


def _assign(detail, identity, version, aliases):
    clauses = _clauses(detail)
    warnings, by_code, proposals = [], {}, []
    primary = None

    def support(code, role, field, rule, expansion=None):
        nonlocal primary
        if primary is None and role != "secondary" and ("principal" not in clauses or role == "principal"):
            primary = code
        reason = dict(role=role, rule=rule, label=field["label"], excerpt=field["raw"],
                      evidence=field["evidence"])
        if "page" in field:
            reason["page"] = field["page"]
        if expansion:
            reason["expansion"] = expansion
        by_code.setdefault(code, []).append(reason)

    for role in _PRIORITY:
        for field in clauses.get(role, []):
            matches, warning = read_scope(field["raw"], version)
            if warning:
                warnings.append(dict(code=warning, role=role, cell=field["evidence"]["cell"]))
            for code, rule, expansion in matches:
                support(code, role, field, rule, expansion)

    category = detail["fields"].get("category")
    publisher, alias = None, None
    if category and key(category["raw"]):
        label = key(category["raw"])
        publisher = publisher_code(category)
        alias = aliases.get((*identity[:2], label))
        if alias:
            require(publisher is None, "Alias cannot replace a known publisher code")
            if "revoked_by" in alias:
                warnings.append(dict(code="alias_revoked", review=alias["revoked_by"]))
            else:
                publisher = alias["category"]
        if publisher:
            if not by_code and not any(w["code"] == "uncertain_scope" for w in warnings):
                support(publisher, "publisher", category, "local_alias" if alias else "publisher_label")
            elif not any(publisher in path(code, version) for code in by_code):
                warnings.append(dict(code="publisher_scope_conflict", category=publisher))
        elif not alias:
            proposals.append(dict(status="pending_review", production=False, raw=category["raw"],
                                  evidence=category["evidence"]))
            warnings.append(dict(code="unknown_publisher_category"))

    assignments = [dict(category=code, path=path(code, version), support=supports,
                        role="primary" if code == primary else "secondary")
                   for code, supports in by_code.items()]
    if not assignments:
        warnings.append(dict(code="unclassified"))
    elif primary is None:
        warnings.append(dict(code="missing_primary"))
    roots = sorted({item["path"][0] for item in assignments})
    return dict(version=version, capture_sha256=detail["source"]["sha256"],
                publisher_label=category, publisher_code=publisher, alias=alias,
                status="classified" if assignments else "unclassified", searchable=True,
                assignments=assignments, primary=primary, roots=roots, mixed=len(roots) > 1,
                categories=sorted({code for item in assignments for code in item["path"]}),
                proposals=proposals, warnings=warnings)


def _score(sample):
    """One judgement per exact identity. Include false negatives and undefined rates."""
    result = []
    for category in sorted(set().union(*(truth | assigned for truth, assigned in sample))):
        predicted = sum(category in assigned for _, assigned in sample)
        positives = sum(category in truth for truth, _ in sample)
        correct = sum(category in truth and category in assigned for truth, assigned in sample)
        result.append(dict(category=category, predicted=predicted, positives=positives,
                           correct=correct, precision=correct / predicted if predicted else None,
                           recall=correct / positives if positives else None))
    return dict(scope="reviewed_sample", size=len(sample), by_category=result)


def _compare(evidence, version):
    compare = evidence.get("compare_t2", False)
    require(type(compare) is bool and (not compare or version == "T3"), "Invalid comparison")
    split = dict(parent="water", children=list(SPLIT), status="pending_review", bulk_relabel=False)
    if "split_review" in evidence:
        review = evidence["split_review"]
        fields(review, "parent children citation")
        require(compare and review["parent"] == "water" and review["children"] == list(SPLIT),
                "Wrong hierarchy review")
        split.update(status="reviewed", citation=_reference(review["citation"]))
    return dict(previous="T2", current="T3", split=split) if compare else None


def _classify(evidence):
    fields(evidence, "records", "version aliases query compare_t2 split_review")
    records = rows(evidence["records"], "records")
    require(0 < len(records) <= _MAX_RECORDS, "Expected 1 to 64 tenders")
    version = evidence.get("version", "T3")
    require(version in ("T2", "T3"), "Unknown taxonomy version")
    comparison = _compare(evidence, version)
    query = _labels(evidence.get("query", []), version)
    snapshots = {}
    for row in records:
        fields(row, "detail", "previous review")
        detail, identity = _inspect(row["detail"])
        require(identity not in snapshots, "Duplicate tender in source and selector")
        snapshots[identity] = (row, detail)
    aliases = _aliases(evidence.get("aliases", []), version, {i[:2] for i in snapshots})
    if comparison:
        require(not aliases, "Compare releases without local alias changes")
    tenders, matches, sample, reindex = [], [], [], []
    facets = Counter()
    for identity, (row, detail) in snapshots.items():
        ref = dict(zip(("source_key", "selector", "official_id"), identity))
        current = _assign(detail, identity, version, aliases)
        tender = dict(ref=ref, detail=detail, current=current)
        if comparison:
            tender["t2"] = _assign(detail, identity, "T2", {})
        if "previous" in row:
            old, old_identity = _inspect(row["previous"])
            require(old_identity == identity
                    and old["source"]["observed_at"] < detail["source"]["observed_at"]
                    and old["source"]["sha256"] != detail["source"]["sha256"]
                    and any(s["role"] == "amendment" for entry in current["assignments"]
                            for s in entry["support"]),
                    "Previous snapshot requires a later amended detail for the same tender")
            prior = _assign(old, identity, version, aliases)
            tender["previous"] = dict(detail=old, assignment=prior)
            old_labels = {x["category"] for x in prior["assignments"]}
            new_labels = {x["category"] for x in current["assignments"]}
            tender["scope_change"] = dict(added=sorted(new_labels - old_labels),
                                          removed=sorted(old_labels - new_labels))
        if current["alias"] and "revoked_by" in current["alias"]:
            reindex.append(dict(ref=ref, removed=current["alias"]["category"],
                                source_label=current["publisher_label"]["raw"]))
        categories = set(current["categories"])
        if "review" in row:
            review = row["review"]
            fields(review, "citation labels")
            labels = _labels(review["labels"], version)
            tender["review"] = dict(citation=_reference(review["citation"]), labels=labels)
            sample.append(({a for code in labels for a in path(code, version)}, categories))
        tenders.append(tender)
        if categories.issuperset(query):
            matches.append(ref)
            facets.update(categories)
    return dict(version=version, hierarchy_change=comparison, tenders=tenders,
                query=dict(require_all=query, matches=matches, total=len(matches),
                           facets=dict(sorted(facets.items()))),
                metrics=_score(sample), reindex=reindex,
                scope="supplied_evidence_only", fetch_allowed=False, publication_allowed=False)


def classify_work(evidence):
    """Inspect supplied private detail panels and return a deterministic classification."""
    _bounded(evidence)
    try:
        return _classify(evidence)
    except (KeyError, TypeError, OverflowError) as error:
        raise ValueError("Invalid taxonomy evidence") from error
