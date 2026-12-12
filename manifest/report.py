"""Reconcile named expectations with scoped offline verification receipts."""
from base64 import b64decode, b64encode
from hashlib import sha256
import json

from identity.model import MAX_INPUT, encode, key
import lots
from lots.model import bounded, code, plain
from policy.model import fields, require
from validators.metadata import utc
from .sources import qualifiers, references


def _index(panel, tree):
    documents, sources = {}, {}
    for lot, role, url, ref, source in references(panel, tree):
        sources[ref["evidence"]["source_id"]] = source
        # A known-role URL may recur in several sources. Neither a repeated
        # filename nor a shared role establishes identity without that URL.
        target = url if url and role else ref["reference_id"]
        doc_id = key("document", lot["lot_id"], role, target, ref["issuer"])
        if doc_id not in documents:
            documents[doc_id] = dict(document_id=doc_id, lot=lot["id"], lot_id=lot["lot_id"],
                                     role=role, url=url, references=[], superseded_by=None,
                                     first_seen_at=source["observed_at"])
        doc = documents[doc_id]
        doc["first_seen_at"] = min(doc["first_seen_at"], source["observed_at"])
        doc["references"].append(ref)
    for doc in documents.values():
        ids = sorted(r["reference_id"] for r in doc["references"])
        doc["revision_id"] = key("revision", doc["document_id"], ids)
    return documents, sources


def _attempts(doc, review):
    history = []
    last_success = None
    for attempt in bounded(review.get("attempts", []), "attempts", 64):
        fields(attempt, "url at outcome", "complete length sha256 body_b64 reason")
        require(review["access"] == "reviewed_copy" and doc["url"] == attempt["url"],
                "Attempt outside reviewed resource")
        when = attempt["at"]
        require(utc(when) >= utc(review["observed_at"]) and (not history or when > history[-1]["at"]),
                "Invalid attempt order")
        if attempt["outcome"] == "failed":
            fields(attempt, "url at outcome reason")
            plain(attempt["reason"], 256)
        else:
            fields(attempt, "url at outcome complete length sha256 body_b64")
            require(attempt["outcome"] == "retrieved" and attempt["complete"] is True
                    and type(attempt["length"]) is int and 0 < attempt["length"] <= 524288
                    and isinstance(attempt["body_b64"], str)
                    and len(attempt["body_b64"]) <= 699052, "Incomplete receipt")
            body = b64decode(attempt["body_b64"], validate=True)
            require(b64encode(body).decode() == attempt["body_b64"] and len(body) == attempt["length"]
                    and sha256(body).hexdigest() == attempt["sha256"], "Unverified receipt")
            last_success = when
        history.append({k: v for k, v in attempt.items() if k != "body_b64"})
    doc.update(attempts=history, last_success_at=last_success,
               last_attempt=history[-1] if history else None)


def _review(panel, documents, sources):
    reviews, controlled = {}, set()
    for review in bounded(panel.get("reviews", []), "reviews", 512):
        fields(review, "document_id revision_id access citation observed_at", "route attempts")
        doc_id = plain(review["document_id"], 128)
        doc = documents.get(doc_id)
        require(doc and doc_id not in reviews and doc["revision_id"] == review["revision_id"],
                "Unbound document review")
        plain(review["citation"])
        latest = max(sources[r["evidence"]["source_id"]]["observed_at"] for r in doc["references"])
        require(utc(review["observed_at"]) >= utc(latest), "Review predates evidence")
        if review["access"] == "restricted":
            plain(review.get("route"))
        else:
            require(doc["url"] and review["access"] in ("official_link_only", "reviewed_copy")
                    and "route" not in review, "Unsupported access")
        if review["access"] != "reviewed_copy":
            require("attempts" not in review, "No retrieval permission")
            controlled.add(doc["url"])
        reviews[doc_id] = review
    for doc in documents.values():
        if doc["role"] == "external" or any(r["access"] == "official_link_only"
                                            for r in doc["references"]):
            controlled.add(doc["url"])
    for doc_id, doc in documents.items():
        review = reviews.get(doc_id, {})
        access = review.get("access", "unknown")
        if access == "reviewed_copy":
            require(doc["url"] not in controlled,
                    "Cannot expand document access")
        if access == "unknown" and any(r["access"] for r in doc["references"]):
            access = "official_link_only"
        doc.update(access=access, route=review.get("route"),
                   review={k: v for k, v in review.items() if k != "attempts"} or None)
        _attempts(doc, review)
        if access == "restricted":
            state = "restricted"
        elif access == "official_link_only":
            state = "link_only"
        elif not doc["url"]:
            state = "expected_unlocated"
        elif not doc["last_attempt"]:
            state = "first_seen"
        elif doc["last_attempt"]["outcome"] == "failed":
            state = "verification_failed"
        else:
            state = "verified_retrieved"
        doc["state"] = state


def _supersede(documents):
    for doc in documents.values():
        for ref in doc["references"]:
            if ref["replaces"] is None:
                continue
            prior = [d for d in documents.values() if d["lot_id"] == doc["lot_id"]
                     and doc["role"] and d["role"] == doc["role"]
                     and any(r["label"] == ref["replaces"] for r in d["references"])]
            require(len(prior) == 1 and prior[0] is not doc
                    and prior[0]["superseded_by"] in (None, doc["document_id"]),
                    "Ambiguous replacement")
            prior[0].update(superseded_by=doc["document_id"], state="superseded")
    for doc in documents.values():
        seen = set()
        while doc["superseded_by"]:
            require(doc["document_id"] not in seen, "Cyclic replacement")
            seen.add(doc["document_id"])
            doc = documents[doc["superseded_by"]]


def _checklist(lot, docs):
    expected = [d for d in docs if d["state"] != "superseded"]
    accessible = sum(d["access"] == "reviewed_copy" for d in expected)
    obtained = [d["document_id"] for d in expected if d["state"] == "verified_retrieved"]
    outstanding = []
    for doc in expected:
        if doc["state"] != "verified_retrieved":
            label = next((r["label"] for r in doc["references"] if r["label"]), None)
            outstanding.append(dict(document_id=doc["document_id"], label=label, role=doc["role"],
                                    reason=doc["state"], official_route=doc["route"]))
    return dict(lot=lot["id"], lot_id=lot["lot_id"], label=lot["label"], status=lot["status"],
                expected=[d["document_id"] for d in expected], obtained=obtained,
                outstanding=outstanding, accessible_expected=accessible,
                accessible_completeness=f"{len(obtained)}/{accessible}" if accessible else None)


def discover(panel, *, select=None):
    """Build a detached private checklist for all lots or one exact printed code."""
    fields(panel, "invitation", "listings details notices reviews select")
    frozen = encode(panel).encode()
    require(len(frozen) <= MAX_INPUT, "Panel too large")
    panel = json.loads(frozen)
    fields(panel["invitation"], "delivery events")
    tree = lots.inspect(panel["invitation"])
    if "select" in panel:
        require(select is None or select == panel["select"], "Conflicting selectors")
        select = code(panel["select"])
    units = [lot for lot in tree["lots"] if select is None or lot["id"] == code(select)]
    require(units, "Unknown lot")
    documents, sources = _index(panel, tree)
    _review(panel, documents, sources)
    _supersede(documents)
    visible = [d for d in documents.values() if select is None or d["lot"] == select]
    used, warnings = set(), []
    for doc in visible:
        for ref in doc["references"]:
            used.add(ref["evidence"]["source_id"])
            if "href_sha256" in ref["evidence"]:
                warnings.append(dict(code="unsupported_link", reference_id=ref["reference_id"]))
        if not doc["role"]:
            warnings.append(dict(code="unknown_role", document_id=doc["document_id"]))
        if doc["access"] == "unknown":
            warnings.append(dict(code="unknown_access", document_id=doc["document_id"]))
    checklists = []
    for lot in units:
        docs = [d for d in visible if d["lot"] == lot["id"]]
        if not docs:
            warnings.append(dict(code="no_document_evidence", lot=lot["id"]))
        if lot["status"] == "withdrawn":
            warnings.append(dict(code="withdrawn", lot=lot["id"]))
        checklists.append(_checklist(lot, docs))
    profile = tree["parent"]["profile"]
    identity = {k: profile[k] for k in ("source_key", "buyer", "source_id", "tenant", "selector")}
    return dict(scope=tree["parent"]["scope"], identity=identity,
                qualifiers=qualifiers(tree["parent"]),
                selected=select, lots=checklists, documents=visible,
                sources={s: sources[s] for s in sorted(used)}, warnings=warnings,
                fetch_allowed=False, publication_allowed=False, download_allowed=False)


def lookup(panel, lot, document_id):
    """Replay a scoped lookup instead of trusting an editable decision file."""
    report = discover(panel, select=code(lot))
    matches = [d for d in report["documents"] if d["document_id"] == document_id]
    require(len(matches) == 1, "Document outside lot")
    return matches[0]
