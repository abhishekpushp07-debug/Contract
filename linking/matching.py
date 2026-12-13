"""A title score can nominate a review sample. It never authorizes a link."""
from unicodedata import category, normalize

from identity.model import key
from lots.model import plain
from network.rules import identifier
from policy.model import fields, require
from rights.schema import canonical_origin


def _terms(text):
    # An Indic vowel sign is part of its word even when it is a combining mark.
    terms, token = set(), []
    for char in normalize("NFC", text.casefold()):
        if char.isalnum() or char == "_" or (token and category(char).startswith("M")):
            token.append(char)
        elif token:
            terms.add("".join(token))
            token.clear()
    if token:
        terms.add("".join(token))
    return terms


def _match(order, claim, candidate, rule):
    identity, profile = order["identity"], candidate["profile"]
    conflicts, exact = [], []
    if any(profile[k] != identity[k] for k in ("buyer", "tenant", "selector")):
        conflicts.append("issuer_conflict")
    target = claim.get("alias", identity)
    if (any(profile[k] != target[k] for k in ("source_id", "source_key"))
            or canonical_origin(profile["url"]) != target["origin"]):
        conflicts.append("portal_conflict")
    for name in ("division", "financial_year", "round"):
        if claim.get(name) != candidate[name]:
            conflicts.append("issuer_conflict" if name == "division" else name + "_conflict")
    facts = (("reference", claim.get("reference"), candidate["reference"]),
             ("portal_id", claim.get("alias", claim).get("portal_id"), candidate["portal_id"]),
             ("href", claim.get("href"), candidate["issue"]["url"]),
             ("worksheet", claim.get("worksheet", {}).get("value"), candidate["portal_id"]))
    for name, printed, observed in facts:
        if printed is not None:
            if printed == observed:
                exact.append(name)
            else:
                conflicts.append(name + "_conflict")
    if "alias" in claim and "portal_id" in exact:
        exact.append("alias")
    if not exact:
        conflicts.append("no_exact_identifier")
    lots = candidate["lots"]
    missing = [code for code in claim["lots"] if code not in lots]
    if missing:
        conflicts.append("lot_conflict")
    # Inactivity or an obsolete deadline cannot disambiguate a reused number.
    scoped = not conflicts
    found = [lots[code] for code in claim["lots"] if code in lots]
    if any(lot["status"] != "active" for lot in found):
        conflicts.append("inactive_lot")
    if candidate["issue"]["issued_on"] > order["issued_on"] or any(
            lot["created"] > order["issued_on"] for lot in found):
        conflicts.append("chronology_conflict")
    if "deadline" in order:
        if candidate["last_issue"] > order["issued_on"]:
            conflicts.append("chronology_conflict")
        if "alias" in claim or any(lot["deadline"] != order["deadline"]["before"] for lot in found):
            conflicts.append("deadline_conflict")
    a, b = _terms(order["observation"]["title"]), _terms(candidate["title"])
    text_score = len(a & b) / max(len(a | b), 1)
    weight = 0.9 if rule == "r5" else 0.8
    weighted = round(weight * text_score + (1 - weight) * (not missing), 4)
    return dict(parent=candidate["parent"], portal_id=candidate["portal_id"], exact=exact,
                conflicts=sorted(set(conflicts)), scoped=scoped, eligible=not conflicts, missing_lots=missing,
                score=1.0 if not conflicts else min(weighted, 0.95), title_score=round(text_score, 4),
                evidence=candidate["observation_id"])


def _rank(order, claim, candidates, rule):
    ranked = [_match(order, claim, candidate, rule) for candidate in candidates.values()]
    ranked.sort(key=lambda r: (not r["eligible"], -r["score"], r["parent"]))
    eligible = [r["parent"] for r in ranked if r["eligible"]]
    alerts = set()
    if "reference" in claim and sum(c["reference"] == claim["reference"]
                                    for c in candidates.values()) > 1:
        alerts.add("repeated_reference")
    if sum(item["scoped"] for item in ranked) > 1:
        alerts.add("ambiguous_identifier")
    if not eligible:
        alerts.update(error for item in ranked for error in item["conflicts"])
        if not ranked:
            alerts.add("no_candidates")
        elif len(ranked) > 1 and ranked[0]["score"] >= 0.7 and (
                ranked[0]["score"] - ranked[1]["score"] <= 0.05):
            alerts.add("ambiguous_text")
    sample = [item["parent"] for item in ranked if 0.70 <= item["score"] <= 0.80]
    return dict(ranked=ranked, eligible=eligible, warnings=sorted(alerts),
                sample=sample, threshold=0.75)


def _review(review, matches, prior):
    fields(review, "action parent operator reason citation case")
    for name in ("operator", "case", "parent"):
        identifier(review[name])
    plain(review["reason"], 512)
    plain(review["citation"], 256)
    action, chosen = review["action"], review["parent"]
    require(len(matches) == 1, "Reviews require a single invitation claim")
    previous = {link["parent"] for link in prior}
    if action == "revoke":
        require(previous == {chosen}, "No such active link to revoke")
        return []
    require(action in ("approve", "replace") and chosen in matches[0]["eligible"],
            "Unsupported attribution")
    require((action == "approve" and not previous) or
            (action == "replace" and previous and chosen not in previous), "Invalid review sequence")
    return [chosen]


def decide(order, candidates, step, previous):
    matches = [_rank(order, claim, candidates, step["rule"]) for claim in order["parents"]]
    warnings = sorted({warning for match in matches for warning in match["warnings"]})
    previous_links = previous["links"] if previous else []
    review = step.get("review")
    if "review" in step:
        chosen = _review(review, matches, previous_links)
    elif previous and previous["status"] == "revoked":
        chosen = []
    else:
        chosen = [m["eligible"][0] for m in matches if len(m["eligible"]) == 1
                  and "ambiguous_identifier" not in m["warnings"]]
    links = []
    if len(chosen) == len(matches):
        require(len(set(chosen)) == len(chosen), "Combine lots under one parent claim")
        for index, parent in enumerate(chosen):
            candidate = candidates[parent]
            ranked = matches[index]["ranked"]
            basis = next(r["exact"] for r in ranked if r["parent"] == parent)
            for code in order["parents"][index]["lots"]:
                association = key("association", order["event_id"], parent, code)
                links.append(dict(association_id=association, parent=parent, scope=candidate["scope"], lot=code,
                                  lot_id=candidate["lots"][code]["lot_id"],
                                  portal_id=candidate["portal_id"], division=candidate["division"],
                                  financial_year=candidate["financial_year"], round=candidate["round"],
                                  claim=index, basis=basis, reviewed=bool(review)))
        status = "linked"
    elif review or (previous and previous["status"] == "revoked"):
        status = "revoked"
    elif not candidates or all(not any(r["exact"] for r in m["ranked"]) for m in matches):
        status = "review" if "ambiguous_text" in warnings else "unresolved"
    else:
        status = "review"
    return dict(**step, matches=matches, warnings=warnings, links=links, status=status)
