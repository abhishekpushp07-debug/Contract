"""Pairwise comparisons. Weak context cannot authorize a join."""
from datetime import date
from decimal import Decimal
import re

from identity.model import comparison
from .model import QUALIFIERS, canonical_bid, portal, raw, scope, target


def _similarity(a, b):
    def words(event):
        return set(re.findall(r"[^\W_]+", raw(event, "title").casefold()))
    x, y = words(a), words(b)
    return round(len(x & y) / len(x | y), 6) if x | y else None


def _context(a, b, tolerance):
    def values(field):
        return raw(a, field), raw(b, field)

    def equal(field):
        left, right = values(field)
        return left == right if left and right else None

    issued = values("extra_issued")
    days = None
    if all(issued):
        start, end = map(date.fromisoformat, issued)
        days = abs((start - end).days)
    currency = equal("extra_currency")
    amounts = values("extra_amount")
    equivalent = None
    if all(amounts) and currency is not None:
        equivalent = currency and Decimal(amounts[0]) == Decimal(amounts[1])
    return dict(title_jaccard=_similarity(a, b), same_city=equal("extra_city"),
                same_category=equal("extra_category"), issue_gap_days=days,
                compatible_dates=days <= tolerance if days is not None else None,
                same_currency=currency, equivalent_amount=equivalent,
                same_file=equal("extra_file_sha256"))


def _cite(name, event, field):
    fact = event["fields"].get(field)
    if fact:
        raw_value, evidence = fact["raw"], fact["evidence"]
    else:
        # A target URL is attested by the exact onboarded profile and capture.
        evidence = {k: event["metadata"][k] for k in ("url", "source_key", "sha256")}
        raw_value = evidence["url"]
    return dict(notice=name, observation_id=event["observation_id"], field=field,
                raw=raw_value, evidence=evidence)


def _directions(left, right, active, index, signatures, signals, holds):
    source, dest = active[left], active[right]
    bid = target(source)
    url = raw(source, "extra_official_url")
    if bid:
        if index.by_bid.get(bid) == {right} and dest["kind"] == "detail":
            edge = dict(reason="named_bid", origin=_cite(left, source, "extra_target_bid"),
                        destination=_cite(right, dest, "portal_id"), lookup=bid[-1],
                        source_id=bid[0], tenant=bid[1])
            if left in signatures:
                edge["signature_review"] = signatures[left]
            signals.append(edge)
        else:
            holds.append("ambiguous_or_unmatched_bid")
    if url:
        if index.by_url.get(url) == {right} and dest["kind"] == "detail":
            signals.append(dict(reason="official_url", origin=_cite(left, source, "extra_official_url"),
                                destination=_cite(right, dest, "url")))
        else:
            holds.append("ambiguous_or_unmatched_url")


def _alias_conflicts(left, right):
    """Honor the C031 ledger's unique alias per namespace, over both histories."""
    bound = {}
    conflicts = []
    for source in (left, right):
        for alias in source["aliases"]:
            namespace = (alias["kind"], tuple(sorted(alias["namespace"].items())),
                         alias["financial_year"], alias["round"])
            value = alias["comparison"]
            if bound.setdefault(namespace, value) != value and alias["field"] not in conflicts:
                conflicts.append(alias["field"])
    return conflicts


def compare(names, active, index, panel, sources):
    left, right = names
    a, b = active[left], active[right]
    conflicts, holds, decisive = [], [], []
    for key, x, y in zip(("issuer", *QUALIFIERS), scope(a), scope(b)):
        if x is None or y is None:
            holds.append("missing_" + key)
        elif x != y:
            conflicts.append(key)

    conflicts.extend(_alias_conflicts(sources[left], sources[right]))
    for field, transform in (("reference", comparison), ("portal_id", canonical_bid)):
        if field == "portal_id" and portal(a) != portal(b):
            continue
        x, y = raw(a, field), raw(b, field)
        if x and y and not conflicts and not holds and transform(x) == transform(y):
            decisive.append(dict(reason=field, lookup=transform(x),
                                 origin=_cite(left, a, field), destination=_cite(right, b, field)))
    signatures = panel.get("attestations", {})
    for source, dest in ((left, right), (right, left)):
        _directions(source, dest, active, index, signatures, decisive, holds)

    weak = _context(a, b, panel["tolerance_days"])
    for feature in ("same_city", "same_category", "compatible_dates", "same_currency",
                    "equivalent_amount"):
        if weak[feature] is False:
            holds.append(feature + "_conflict")
    if any(w["code"] == "missing_prior_identifier" for name in names for w in sources[name]["warnings"]):
        holds.append("missing_prior_identifier")
    if not decisive:
        holds.append("no_decisive_evidence")
    outcome = "reject" if conflicts else "review" if holds else "link"
    confidence = "blocked" if conflicts else "low" if holds else "high"
    return dict(pair=list(names), observations=[a["observation_id"], b["observation_id"]],
                conflicts=conflicts, holds=holds, decisive=decisive, weak=weak,
                confidence=confidence, outcome=outcome)
