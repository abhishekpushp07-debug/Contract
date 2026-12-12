"""Exact decimal and Indian number-word readings of a single printed value."""
from decimal import Context, Decimal, ROUND_HALF_UP
import re

from detail.readers import key


_CURRENCY = {"₹": "INR", "inr": "INR", "usd": "USD", "gbp": "GBP", "eur": "EUR"}
_PLACES = {"base": 0, "lakh": 5, "crore": 7}
_TAX = {"excludes taxes": "net", "excluding gst": "net", "exclusive of gst": "net",
        "includes taxes": "gross", "gst inclusive": "gross", "inclusive of gst": "gross"}
_COMPARE = {"not less than": "≥", "at least": "≥", "more than": ">",
            "not more than": "≤", "at most": "≤", "less than": "<"}
_PREFIX = re.compile(r"(₹|(?:INR|USD|GBP|EUR)(?=\s|[0-9]|$))\s*", re.ASCII | re.I)
_NUM = (r"(?:[0-9]{1,18}|[0-9]{1,2}(?:,[0-9]{2}){1,7},[0-9]{3}|"
        r"[0-9]{1,3}(?:,[0-9]{3}){1,5})(?:\.[0-9]{1,9})?")
_FIGURES = re.compile(rf"({_NUM})(?: *(?:-|–|to) *({_NUM}))?(?: (lakhs?|crores?))?")
_RATE = re.compile(r"([0-9]{1,3}(?:\.[0-9]{1,6})?) *% of (quoted value|estimated value)")
_SMALL = {word: n for n, word in enumerate(
    "one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
    "fifteen sixteen seventeen eighteen nineteen".split(), 1)}
_TENS = {word: n * 10 for n, word in enumerate(
    "twenty thirty forty fifty sixty seventy eighty ninety".split(), 2)}


def _group(words):
    """An English integer group between one and nine hundred ninety-nine."""
    hundreds = 0
    if len(words) > 1 and words[1] == "hundred":
        if not 1 <= _SMALL.get(words[0], 0) <= 9:
            return None
        hundreds = 100 * _SMALL[words[0]]
        words = words[2:]
        if not words:
            return hundreds
        if words[0] == "and":
            words = words[1:]
    if len(words) == 1:
        rest = _SMALL.get(words[0]) or _TENS.get(words[0])
        return hundreds + rest if rest else None
    if len(words) == 2 and words[0] in _TENS and 1 <= _SMALL.get(words[1], 0) <= 9:
        return hundreds + _TENS[words[0]] + _SMALL[words[1]]
    return None


def _words(value):
    words = value.removesuffix(" only").split()
    if words == ["zero"]:
        return 0
    if not words or len(words) > 24:
        return None
    total = 0
    for scale, factor in (("crore", 10**7), ("lakh", 10**5), ("thousand", 1000)):
        if scale in words:
            index = words.index(scale)
            part = _group(words[:index])
            if part is None or part >= 100:
                return None
            total += part * factor
            words = words[index + 1:]
    if not words:
        return total
    part = _group(words)
    return None if part is None else total + part


def _scaled(token, unit):
    """Move the decimal point exactly, independent of the ambient Decimal context."""
    original = Decimal(token.replace(",", ""))
    sign, digits, exponent = original.as_tuple()
    result = Decimal((sign, digits, exponent + _PLACES[unit]))
    return dict(original_decimal=format(original, "f"), amount=format(result, "f"))


def _qualifiers(raw, result):
    text = raw.strip()
    # Preserve the exact tax phrase, including case and intervening whitespace.
    suffix = re.search(r"(?:^|\s)((?:excludes|includes)\s+taxes|gst\s+inclusive|"
                       r"excluding\s+gst|(?:inclusive|exclusive)\s+of\s+gst)$", text, re.I)
    if suffix and key(suffix[1]) in _TAX:
        result.update(tax_wording=suffix[1], basis=_TAX[key(suffix[1])])
        text = text[:suffix.start()].strip()
    value = key(text)
    if value.startswith("approximately "):
        result["approximate"] = True
        value = value.removeprefix("approximately ")
    for wording, operator in _COMPARE.items():
        if value.startswith(wording + " "):
            result.update(comparison=operator, threshold=wording)
            value = value.removeprefix(wording + " ")
            break
    prefix = _PREFIX.match(value)
    if prefix:
        result["currency"] = _CURRENCY[prefix[1]]
        value = value[prefix.end():]
    return value


def money(name, item, rounding):
    raw = item["raw"]
    result = dict(state="unknown", amount=None, currency=None, approximate=False)
    if not raw.strip():
        return dict(result, state="blank")
    if len(raw) > 512:
        return result
    if key(raw) in {"refer to nit", "refer nit", "as per nit"}:
        return dict(result, state="reference")
    if name in {"bid_security", "emd"}:
        rate = _RATE.fullmatch(key(raw))
        if rate and 0 < Decimal(rate[1]) <= 100:
            return dict(result, state="percentage", percent=rate[1], of=rate[2])
    value = _qualifiers(raw, result)
    qualified = result["approximate"] or "comparison" in result
    if value == "nil" and not qualified:
        return dict(result, state="zero", amount="0", unit="base", form="nil")

    # A second, parenthesized number in words must agree with the figures.
    figures, opening, rest = value.partition("(")
    match = _FIGURES.fullmatch(figures.rstrip())
    if match is None:
        spelled = _words(value)
        if spelled is None:
            return result
        result.update(unit="base", form="words", amount=str(spelled),
                      words_evidence=item["evidence"])
    else:
        if any(len(token.partition(".")[0].replace(",", "")) > 18 for token in match.groups()[:2] if token):
            return result
        unit = (match[3] or "base").removesuffix("s")
        low = _scaled(match[1], unit)
        if match[2]:
            high = _scaled(match[2], unit)
            if opening or "comparison" in result or Decimal(low["amount"]) > Decimal(high["amount"]):
                return result
            return dict(result, state="range", unit=unit, minimum=low["amount"], maximum=high["amount"])
        result.update(form="figures", unit=unit, **low)
        if opening:
            spelled = _words(rest[:-1].strip()) if rest.endswith(")") else None
            printed = result["amount"]
            result.update(amount=None, figures=printed, words_evidence=item["evidence"])
            if spelled is None:
                return result
            result.update(words=str(spelled), form="figures_and_words")
            if Decimal(printed) != spelled:
                return dict(result, state="conflict")
            result["amount"] = printed
    amount = Decimal(result["amount"])
    if "comparison" in result:
        result["state"] = "threshold"
    elif not amount and not qualified:
        result["state"] = "zero"
    else:
        result["state"] = "number"
    if rounding:
        quantum = Decimal((0, (1,), -rounding["places"]))
        rounded = amount.quantize(quantum, context=Context(prec=48, rounding=ROUND_HALF_UP))
        result["rounding"] = dict(rounding, rounded=format(rounded, "f"), evidence=item["evidence"])
    return result
