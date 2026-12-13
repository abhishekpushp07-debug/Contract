"""Field-level comparisons. The scan stays authoritative, even after review."""
import re

from budget.model import code, fields, number
from identity.model import encode
from policy.model import require

DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")


def text(value, limit=256):
    require(type(value) is str and value.strip() and len(value) <= limit and value.isprintable(),
            "Expected bounded text")
    return value


def character_errors(reference, observed):
    """Unit-cost Levenshtein distance over code points, including spaces."""
    require(type(reference) is str and reference.strip() and len(reference) <= 1024 and
            all(c.isprintable() or c == "\n" for c in reference), "Invalid reference")
    require(len(observed) <= 2048, "Comparison too long")
    row = list(range(len(observed)+1))
    for i, truth in enumerate(reference, 1):
        next_row = [i]
        for j, sample in enumerate(observed, 1):
            next_row.append(min(row[j]+1, next_row[-1]+1, row[j-1]+int(sample != truth)))
        row = next_row
    return dict(errors=row[-1], characters=len(reference), cer=row[-1]/len(reference))


def _amount(raw):
    if not re.fullmatch(r"₹[0-9][0-9,]{0,22}", raw):
        return None
    digits = raw[1:].replace(",", "")
    if len(digits) > 16 or (len(digits) > 1 and digits.startswith("0")):
        return None
    prefix, grouped = digits[:-3], digits[-3:]
    while prefix:
        prefix, grouped = prefix[:-2], prefix[-2:]+","+grouped
    grouped = "₹"+grouped
    if raw != grouped and raw != "₹"+digits and not any(
            raw == grouped[:i]+grouped[i+1:] for i, c in enumerate(grouped) if c == ","):
        return None
    return dict(grouped=grouped, rupees=int(digits), separator_repaired=raw != grouped)


def correction(spec, locator, readings):
    fields(spec, "reviewer citation locator prior revision corrected")
    code(spec["reviewer"])
    text(spec["citation"])
    text(spec["corrected"])
    require(encode(spec["locator"]) == encode(locator) and spec["corrected"] != spec["prior"]
            and sum((r["revision"], r["raw"]) == (spec["revision"], spec["prior"]) for r in readings) == 1,
            "Correction needs original crop and prior reading")
    return spec


def supplied(record, locator):
    fields(record, "model revision citation locator raw score_bp")
    require(encode(record["locator"]) == encode(locator), "Different crop")
    code(record["model"])
    code(record["revision"])
    text(record["citation"])
    if record["raw"] != "":
        text(record["raw"])
    number(record["score_bp"], 10000, minimum=0)
    return dict(record, origin="caller")


def region_result(spec, words, locator, scripts, model, issues):
    raw = " ".join(word["raw"] for word in words)
    value = raw.translate(DIGITS)
    result = dict(kind=spec["kind"], scripts=scripts, model=model, words=words, locator=locator,
                  raw=raw, normalized=value, warnings=issues)
    if "reference" in spec:
        reference = text(spec["reference"])
        result["comparison"] = dict(label=code(spec["label"]), reference=reference,
                                    match=raw == reference)
        if raw != reference:
            issues.append("field_mismatch")
    if spec["kind"] == "amount":
        amount = _amount(value) if not issues or issues == ["field_mismatch"] else None
        result["amount"] = amount
        if not amount:
            issues.append("amount_unresolved")
        elif amount["separator_repaired"]:
            issues.append("separator_review")
    lookup = []
    for term in ("धरोहर राशि", "EMD"):
        for hit in re.finditer(r"(?<!\S)" + term + r"(?!\S)", raw):
            lookup.append(dict(term="earnest_money_deposit", raw=term, span=list(hit.span())))
    result["lookup"] = sorted(lookup, key=lambda item: item["span"])
    if "disagreement" in issues:
        result["status"] = "disputed"
    elif issues or spec["kind"] == "deadline":
        # OCR alone cannot establish the operative date or time.
        result["status"] = "unconfirmed"
    else:
        result["status"] = "transcribed"
    return result
