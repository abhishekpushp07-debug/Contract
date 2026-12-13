"""Reconcile scoped references, verified receipts, reuse and selected revisions."""
from collections import defaultdict
import json
from unicodedata import normalize

from audit.engine import _metric
from budget.model import digest
from identity.model import MAX_INPUT, encode
from lots.model import bounded
from policy.model import fields, require
from validators.metadata import utc
from .evidence import reconcile


def _strata(ref):
    now = utc(ref["as_of"])
    age = (now - utc(ref["opened_at"])).days
    left = (utc(ref["closes_at"]) - now).total_seconds() if ref["closes_at"] else None
    notices, value = ref["authority_notices"], ref["value_inr"]
    return dict(family=ref["family"], age_days=age,
                closing="unknown" if left is None else "closed" if left <= 0 else
                        "within_24_hours" if left <= 86400 else "later",
                authority="unknown" if notices is None else "small" if notices == 1 else "multiple",
                value_band="unknown" if value is None else "under_1_crore" if value < 10**7
                           else "1_crore_or_more")


def _broken(doc):
    # Bound the interval by actual failed checks, never the audit clock.
    checks = []
    for attempt in doc["attempts"]:
        if attempt["outcome"] == "retrieved":
            checks.clear()
        elif attempt["reason"] == "HTTP 404":
            checks.append(attempt["at"])
    if checks:
        return dict(first=checks[0], last=checks[-1], checks=len(checks),
                    seconds=int((utc(checks[-1]) - utc(checks[0])).total_seconds()))


def _replacement(item, doc, sources, correct):
    if "replacement_visible_at" not in item or not correct:
        return None
    candidates = [sources[r["evidence"]["source_id"]] for r in doc["references"]
                  if r["label"] == item["replacement_label"]]
    if not candidates:
        return None
    first = min(candidates, key=lambda s: s["observed_at"])
    visible = item["replacement_visible_at"]
    observed = first["observed_at"]
    # An older observation of a reused URL cannot prove this replacement.
    if observed < visible:
        return None
    seconds = int((utc(observed) - utc(visible)).total_seconds())
    return dict(visible=visible, detected=observed, processed=first.get("processed_at"),
                lag_seconds=seconds, lag_minutes=seconds / 60)


def _reference(item, match, sibling, sources):
    issues = []
    result = dict(item, discovered=bool(match), document_id=None, pack_id=None, evidence=[],
                  wrong_lot=sibling and sibling["lot"], wrong_lot_id=sibling and sibling["lot_id"],
                  misplaced_document=sibling and sibling["document_id"],
                  observed_role=None, unresolved_role=False, availability=None, route=None,
                  selected_version=None, download=None, mirror_granted=False, mirror_checks=[],
                  archive_eligible=False, official_link_only=False,
                  pack_verified_current=False, verified_current=False, correct=False,
                  transfer_limit=None, near_limit=None, replacement=None, broken_link=None,
                  missing_binary=None, warnings=[], issues=issues)
    if not match:
        issues.append("wrong_lot" if sibling else "not_discovered")
        return result

    row, doc, limit = match["row"], match["doc"], match["limit"]
    unresolved = doc["role"] is None
    role_matches = not unresolved and row["issuer_role"] == item["role"] and item["role"] is not None
    office = row["availability"] == "office_inspection"
    restricted = row["availability"] in ("sign_in", "restricted", "paper_sale", "fee_gated", "pickup")
    public = item["access"] == "public" and not office and not restricted
    if unresolved:
        issues.append("unresolved_role")
    elif row["issuer_role"] is None:
        issues.append("role_withheld")
    elif not role_matches:
        issues.append("role_mismatch")
    if not (public or (office and item["access"] == "office")
            or (restricted and item["access"] == "restricted")):
        issues.append("access_unconfirmed")
    if row["requirement"] != "unknown" and (row["requirement"] == "mandatory") != item["mandatory"]:
        issues.append("requirement_mismatch")
    if row["availability"] in ("missing", "unverified", "temporary_failure", "verification_failed",
                                "placeholder", "unsupported_link"):
        issues.append("unavailable")
    receipts = [a for a in doc["attempts"] if a["outcome"] == "retrieved"]
    require(bool(receipts) == row["verified_retrieved"], "Receipt discrepancy")
    receipt = None
    if public and receipts:
        receipt = {k: receipts[-1][k] for k in ("sha256", "length", "at")}
        if row["evidence"]:
            receipt["transfer_id"] = row["evidence"]["transfer_id"]
    grants = [dict(checked_at=row[when]["checked_at"], layers=[c["mirror"]
              for c in row[when]["checks"]]) for when in ("generation", "delivery")]
    mirror = bool(receipt and all(len(g["layers"]) == 2 and
                  all(m["status"] == "allow" for m in g["layers"]) for g in grants))
    eligible = bool(mirror and row["delivery"]["eligible"] and row["member"])
    verified = bool(receipt and row["verified_current"] and role_matches)
    correct = bool(verified and item["version"] and row["version"] == item["version"])
    if item["version"] is not None and not correct:
        issues.append("current_version_unconfirmed")
    replacement = _replacement(item, doc, sources, correct)
    if "replacement_visible_at" in item and replacement is None:
        issues.append("replacement_unconfirmed")
    if item["mandatory"] and public and not (verified or row["official_url"]):
        issues.append("mandatory_unverified")
    if row["access"] == "review":
        issues.append("review_required")
    result.update(document_id=row["document_id"], revision_id=row["revision_id"],
                  pack_id=match["pack_id"], evidence=row["references"],
                  observed_role=row["issuer_role"], unresolved_role=unresolved, availability=row["availability"],
                  route=row["route"], selected_version=row["version"], download=receipt,
                  mirror_granted=mirror, mirror_checks=grants,
                  official_link_only=bool(public and row["official_url"] and row["availability"] == "link_only"),
                  archive_eligible=eligible, pack_verified_current=row["verified_current"],
                  verified_current=correct, correct=correct,
                  transfer_limit=limit, near_limit=(receipt["length"] * 10 >= 9 * limit
                                                   if limit and receipt else None),
                  replacement=replacement, broken_link=_broken(doc),
                  missing_binary=(not receipt if public and doc["access"] == "reviewed_copy" else None),
                  warnings=row["warnings"])
    return result


def _counts(rows):
    def count(field):
        return sum(bool(r[field]) for r in rows)
    return dict(expected=len(rows), declared_files=len({(r["source_key"], r["tender_id"], r["locator"])
                                                       for r in rows}),
                discovered=count("discovered"), occurrences=sum(len(r["evidence"]) for r in rows),
                downloads=count("download"), physical_files=len({r["download"]["sha256"]
                                             for r in rows if r["download"]}),
                mirror_grants=count("mirror_granted"), archive_eligible=count("archive_eligible"),
                pack_verified_current=count("pack_verified_current"), verified_current=count("verified_current"),
                link_only=count("official_link_only"), office=sum(r["route"] == "office_inspection" for r in rows),
                unresolved_roles=count("unresolved_role"), misassignments=count("wrong_lot_id"),
                correct=count("correct"), version_denominator=sum(r["version"] is not None for r in rows))


def _audit(panel):
    fields(panel, "samples sha256")
    samples = bounded(panel["samples"], "tender samples", 32)
    require(samples and digest(samples) == panel["sha256"], "Changed frozen sample")
    tenders, rows, misses, holds = [], [], [], []
    seen, families, owners = set(), {}, {}
    references, collectors = set(), set()
    remediation, groups = defaultdict(list), defaultdict(lambda: defaultdict(list))
    for sample in samples:
        pack, sources, expected, matches, siblings, extras, failures = reconcile(sample)
        ref, collector = sample["reference"], sample["collector"]
        identity, tender = ref["identity"], ref["tender_id"]
        key = identity["source_key"]
        require((key, tender) not in seen, "Duplicate tender sample")
        seen.add((key, tender))
        require(families.setdefault(key, ref["family"]) == ref["family"], "Conflicting family")
        for citation, citations in ((ref["citation"], references), (collector["citation"], collectors)):
            citations.add(" ".join(normalize("NFKC", citation).casefold().split()))
        require(not references & collectors, "Reused citation")
        strata = _strata(ref)
        scope = dict(**identity, tender_id=tender)
        lots = {p["lot"]: p for p in pack["packs"]}
        items = []
        for slot, item in expected.items():
            lot = lots[item["lot"]]
            row = _reference(item, matches.get(slot), siblings.get(slot), sources)
            row.update(scope, lot_id=lot["lot_id"], issuer_citation=ref["citation"], **strata)
            row["role_group"] = row["role"] or "unknown"
            if row["id"] in failures:
                failure = failures[row["id"]]
                decoder, owner = failure["decoder"], failure["owner"]
                require(owners.setdefault(decoder, owner) == owner, "Conflicting decoder owners")
                remediation[decoder].append(dict(scope, lot=row["lot"], failure=failure))
            rows.append(row)
            items.append(row)
            for dim in (*strata, "role_group", "source_key", "tenant", "lot_id", "access"):
                groups[dim][str(row[dim])].append(row)
        badge = collector["complete_badge"]
        defective = [r["id"] for r in items if r["mandatory"] and (r["issues"] or not r["correct"])]
        misleading = bool(badge and defective)
        for row in items:
            reasons = row["issues"].copy()
            if misleading and row["id"] in defective:
                reasons.append("misleading_complete_badge")
            if reasons:
                issue = dict(scope, lot=row["lot"], lot_id=row["lot_id"], role=row["role"],
                             id=row["id"], clause=row["clause"], reasons=reasons)
                misses.append(issue)
                holds.append(dict(issue, route="documents", disposition="hold"))
        header = pack["header"]
        tenders.append(dict(scope, **strata, as_of=ref["as_of"], opened_at=ref["opened_at"],
                            closes_at=ref["closes_at"], authority_notices=ref["authority_notices"],
                            value_inr=ref["value_inr"], issuer_citation=ref["citation"],
                            collector_citation=collector["citation"], reference_sha256=digest(ref),
                            publication_sha256=header["sha256"], terms_sha256=header["terms_sha256"],
                            pack_sha256=digest(pack), revision=header["revision"], collector_only=extras,
                            counts=_counts(items), complete_badge=badge, misleading_badge=misleading,
                            warnings=[w for lot in lots.values() for w in lot["warnings"]]))
    strata = {dim: {label: _counts(group) for label, group in values.items()}
              for dim, values in groups.items()}
    uncertain = _metric(dict(matched=[r for r in rows if r["discovered"]],
                             missing=[r for r in rows if not r["discovered"]]))
    return dict(sample_sha256=panel["sha256"], counts=_counts(rows), strata=strata, tenders=tenders,
                references=rows, misses=misses, holds=holds,
                remediation=[dict(decoder=d, owner=owners[d], affected=affected)
                             for d, affected in remediation.items()],
                sample_size=len(tenders), discovery=uncertain, coverage="unknown",
                inference="Sample only. Wilson interval assumes independent references. Tender clustering "
                          "and selection bias limit inference.",
                publication_allowed=False, network_started=False)


def audit(panel):
    """Accept only a bounded, frozen JSON sample. Return private audit evidence."""
    try:
        raw = encode(panel).encode()
        require(len(raw) <= MAX_INPUT, "Sample too large")
        return _audit(json.loads(raw))
    except (TypeError, KeyError, IndexError, AttributeError, RecursionError, OverflowError, OSError):
        raise ValueError("Invalid attachment evidence") from None


def validate(panel, report):
    """Replay every field and type, including denominators and evidence."""
    def compare(left, right, path):
        require(type(left) is type(right), "Incorrect " + path)
        if isinstance(left, list):
            require(len(left) == len(right), "Incorrect " + path)
            for i, item in enumerate(left):
                compare(item, right[i], f"{path}.{i}")
        elif isinstance(left, dict):
            for name, item in left.items():
                child = path + "." + name
                require(name in right, "Incorrect " + child)
                compare(item, right[name], child)
            require(left.keys() == right.keys(), "Incorrect " + path)
        else:
            require(left == right, "Incorrect " + path)
    compare(audit(panel), report, "report")
    return True
