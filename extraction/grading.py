"""Keep source observations, manual answers and candidate claims separate."""
from decimal import Decimal
import re

from budget.model import code, digest, fields
from policy.model import require
from values import normalize


FORMATS = {
    "deadline": ("text", "deadline", "cell"),
    "emd": ("text", "amount", "cell"),
    "fee": ("text", "amount", "cell"),
    "text": ("text", "paragraph", "heading", "cell"),
    "clause": ("clause",), "unit": ("unit",), "format": ("format",), "member": ("member",)
}
PREFIXES = {
    "deadline": ("Submission End: ", "Closing: ", "अंतिम दिनांक "),
    "fee": ("Tender Fee: ", "Fee: "),
    "emd": ("EMD: ",),
}


def text(value):
    require(isinstance(value, str) and 0 < len(value) <= 512 and value.strip() == value
            and all(c.isprintable() or c == "\n" for c in value)
            and not re.search(r"//|[?@=]|\bbearer\s", value, re.I), "Invalid field text")
    return value


def extract(anchor, field):
    require(field in FORMATS and anchor["role"] in FORMATS[field], "Incompatible label type")
    raw = anchor["raw"]
    for marker in PREFIXES.get(field, ()):
        if raw.startswith(marker):
            return raw[len(marker):]
    return raw


def comparable(value, field, language):
    """Return None for unknown, incomplete, tentative or qualified critical values."""
    if value is None or "�" in value:
        return None
    if field not in PREFIXES:
        return value
    parsed = normalize(value, "submission_end" if field == "deadline" else field, language+"-IN")
    if parsed["warnings"]:
        return None
    if field == "deadline":
        if parsed.get("utc") and parsed["precision"] == "minute" and not parsed["tentative"]:
            return parsed["utc"]
    elif (parsed["state"] == "number" and parsed.get("amount") is not None
          and parsed.get("currency_origin") == "stated" and not parsed.get("tax_basis")
          and not parsed.get("approximate") and not parsed.get("comparison")):
        return parsed["currency"]+" "+format(Decimal(parsed["amount"]).normalize(), "f")
    return None


def _reference(label, anchor, version, excluded):
    fields(label, "key field locator version readings", "adjudication")
    require(label["version"] == version, "Guidelines differ from lock")
    values = label["readings"]
    require(type(values) is dict and 2 <= len(values) <= 4, "Require independent readings")
    readers = {code(name).casefold() for name in values}
    require(len(readers) == len(values) and readers.isdisjoint(excluded), "Review roles overlap")
    choices = {text(value) for value in values.values()}
    source = extract(anchor, label["field"])
    if "adjudication" in label:
        decision = label["adjudication"]
        fields(decision, "reviewer value citation")
        require(code(decision["reviewer"]).casefold() not in readers | excluded and
                len(choices) > 1 and decision["value"] in choices, "Invalid adjudication")
        code(decision["citation"])
        truth = decision["value"]
    elif len(choices) > 1:
        return None, "adjudication_required"
    else:
        truth, = choices
    # The only unreadable exception is a damaged transcript. It cannot pass a release gate.
    if "�" in source:
        return None, "unreadable"
    require(truth == source, "Manual value not supported by source locator")
    return truth, "adjudicated" if len(choices) > 1 else "agreed"


def prediction(value):
    if value is None:
        return
    fields(value, "value locator confidence")
    text(value["value"])
    text(value["locator"])
    require(value["confidence"] in ("high", "normal", "low"), "Unknown confidence")


def grade(doc, reading, predictions, version, excluded):
    labels = doc["labels"]
    require(type(labels) is list and 1 <= len(labels) <= 64, "Missing or excessive labels")
    keys = {code(label["key"]) for label in labels}
    addresses = {text(label["locator"]) for label in labels}
    require(len(labels) == len(keys) == len(addresses) and type(predictions) is dict
            and keys == predictions.keys(), "Repeated or omitted labels")
    results = []
    for label in labels:
        key, field = label["key"], label["field"]
        anchor = reading.anchors[label["locator"]]
        truth, state = _reference(label, anchor, version, excluded)
        target = comparable(truth, field, doc["language"])
        guess = predictions[key]
        prediction(guess)
        abstained = guess is None
        actual = None if abstained else comparable(guess["value"], field, doc["language"])
        located = not abstained and guess["locator"] == label["locator"]
        matched = target is not None and actual == target
        correct = matched and located
        reasons = []
        if target is None:
            reasons.append(state if truth is None else "unknown_reference")
        if abstained:
            reasons.append("abstention")
        else:
            if not located:
                reasons.append("bad_locator")
            if not matched and target is not None:
                reasons.append(dict(unit="unit_error", clause="context_loss").get(field, field+"_error"))
            if guess["confidence"] == "high" and not correct:
                reasons.append("false_certainty")
        results.append(dict(key=key, field=field, version=version, review=state,
                            readings=label["readings"], adjudication=label.get("adjudication"),
                            truth=truth, locator=label["locator"], evidence=anchor,
                            prediction=guess, expected_value=target, observed_value=actual,
                            value_match=matched, locator_match=located, exact=correct, reasons=reasons))
        if not abstained and not located:
            results[-1]["candidate_evidence"] = reading.anchors.get(guess["locator"])
    return results


def counts(rows):
    n = len(rows)
    exact = sum(r["exact"] for r in rows)
    return dict(n=n, exact=exact, accuracy_pct=round(100*exact/n, 6) if n else None,
                abstentions=sum(r["prediction"] is None for r in rows),
                bad_locators=sum("bad_locator" in r["reasons"] for r in rows),
                false_certainty=sum("false_certainty" in r["reasons"] for r in rows),
                unresolved=sum(r["expected_value"] is None for r in rows))


def previous(run, documents):
    """Compare frozen, same-file outputs. Re-read only the identified repair targets."""
    history = run["history"]
    fields(history, "files", "faulty_parser repair")
    by_id = {d["id"]: d for d in documents}
    files = history["files"]
    require(type(files) is dict and files and files.keys() <= by_id.keys(), "Unknown prior document")
    fault = history.get("faulty_parser")
    repair = history.get("repair", False)
    require(type(repair) is bool and (not repair or fault) and
            (fault is None or code(fault) != run["parser"]), "Invalid repair request")
    require(not fault or files.keys() == by_id.keys(), "Incomplete impact register")
    affected, recomputed, regressions, manifest = [], [], [], {}
    for name, prior in sorted(files.items()):
        fields(prior, "parser sha256 predictions")
        doc = by_id[name]
        parser = code(prior["parser"])
        require(doc["sha256"] == prior["sha256"] and parser != run["parser"] and
                set(prior["predictions"]) == {r["key"] for r in doc["labels"]},
                "Invalid comparison lineage")
        selected = parser == fault
        if selected:
            affected.append(dict(id=name, sha256=doc["sha256"]))
        fixed = {}
        for row in doc["labels"]:
            key = row["key"]
            old = prior["predictions"][key]
            prediction(old)
            before = old and comparable(old["value"], row["field"], doc["language"])
            if (before is not None and before == row["expected_value"]
                    and old["locator"] == row["locator"] and not row["exact"]):
                regressions.append(dict(id=name, sha256=doc["sha256"], key=key, field=row["field"],
                                        before=old, after=row["prediction"], previous_parser=parser,
                                        candidate_parser=run["parser"]))
            if repair and selected:
                # Replay the source at the old address. Do not substitute an annotation.
                require(old and old["locator"] == row["locator"], "Cannot repair a missing address")
                raw = extract(row["evidence"], row["field"])
                require(comparable(raw, row["field"], doc["language"]) is not None,
                        "Unresolved repair source")
                fixed[key] = dict(locator=old["locator"], value=raw, confidence="normal")
        after = prior
        if repair and selected:
            recomputed.append(name)
            after = dict(prior, parser=run["parser"], predictions=fixed)
        manifest[name] = dict(before_sha256=digest(prior), after_sha256=digest(after), result=after)
    return dict(affected=affected, recomputed=recomputed, regressions=regressions, manifest=manifest)
