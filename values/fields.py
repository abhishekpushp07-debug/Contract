"""Interpret a single labelled field, retaining raw wording and assumptions."""
from decimal import Decimal
import re

from budget.model import fields
from detail.readers import key
from normalize.money import money
from policy.model import require
from .milestones import milestone


FINANCE = {"estimate", "award", "fee", "processing_fee", "emd", "security", "deposit",
           "emd_exemption", "security_exemption", "amount", "rate"}
EVENTS = {"receipt", "submission", "purchase", "submission_start", "submission_end", "purchase_start", "purchase_end",
          "opening", "technical_opening", "price_opening", "inspection", "pre_bid",
          "issue_date", "order_date", "delivery"}
_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
_CURRENCIES = ("INR", "USD", "GBP", "EUR")
_DEPOSITS = {"emd", "security", "deposit", "emd_exemption", "security_exemption"}


def defaults(locale):
    """Locale is a reading convention, never evidence that a zone was printed."""
    if locale in ("en-IN", "hi-IN"):
        return dict(date_order="DMY", currency="INR", language=locale[:2])
    if locale == "unknown":
        return {}
    if locale in ("DMY", "MDY"):
        return dict(date_order=locale)
    fields(locale, "", "date_order currency portal_zone language")
    for name, options in (("date_order", ("DMY", "MDY")), ("currency", _CURRENCIES),
                          ("portal_zone", ("IST", "UTC")), ("language", ("hi", "en"))):
        require(name not in locale or locale[name] in options, "Unsupported locale convention")
    return dict(locale)


def _financial(raw, role, options):
    text = key(raw)
    if role in _DEPOSITS:
        waiver = re.fullmatch(r"(?:conditional (msme|mse|startup) waiver|"
                              r"(?:exempt |exemption applies )?only (?:to|for) "
                              r"(?:eligible|qualifying) (msme|mse|startups|bidders)\.?)", text)
        if waiver:
            return dict(state="conditional", eligibility=(waiver[1] or waiver[2]).upper(),
                        amount=None, condition=raw, warnings=["eligibility_unverified"])
        if role.endswith("_exemption"):
            return dict(state="unknown", amount=None, warnings=["unresolved_exemption"])
        if role == "security":
            text = text.removeprefix("security ")
        rate = re.fullmatch(r"([0-9]{1,3}(?:\.[0-9]{1,6})?) *%"
                            r"(?: with no base| of (quoted value|estimated value))?", text)
        if rate and 0 < Decimal(rate[1]) <= 100:
            return dict(state="percentage", amount=None, percent=rate[1], base=rate[2],
                        warnings=[] if rate[2] else ["percentage_base_unknown"])

    # Use the original decimal reader for full-string recognition, grouping,
    # threshold and tax phrases. Never infer a currency for unsupported text.
    result = money(role, dict(raw=raw, evidence=dict(excerpt=raw)), None)
    result["tax_basis"] = result.pop("basis", None)
    warnings = result["warnings"] = []
    if result["state"] in ("conflict", "blank", "unknown", "reference"):
        if role == "rate" and result["tax_basis"] and text == "rate " + key(result["tax_wording"]):
            result["state"] = "basis_only"
            warnings.append("rate_absent")
        else:
            warnings.append(result["state"] + "_amount")
        return result
    if (result["currency"] or options.get("currency")) == "INR":
        for token in re.findall(r"[0-9][0-9,]*", text):
            if "," in token and not re.fullmatch(r"[0-9]{1,2}(?:,[0-9]{2})*,[0-9]{3}", token):
                return dict(state="unknown", amount=None, warnings=["invalid_indian_grouping"])
    if "original_decimal" in result:
        result["scale"] = len(result["original_decimal"].partition(".")[2])
    if result["currency"]:
        result["currency_origin"] = "stated"
    elif "currency" in options:
        result.update(currency=options["currency"], currency_origin="assumed")
        warnings.append("assumed_currency")
    else:
        result["currency_origin"] = "unknown"
        warnings.append("currency_unknown")
    return result


def normalize(raw, role, locale):
    """Read one raw field. Use replay() when the reading needs a source locator."""
    require(type(raw) is str and len(raw) <= 512 and
            all(ch.isprintable() or ch in "\r\n\t\u00a0\u202f" for ch in raw),
            "Invalid field text")
    require(type(role) is str and role in FINANCE | EVENTS, "Unrecognized field role")
    options = defaults(locale)
    observation = dict(role=role, raw=raw, conventions=options)
    if re.search("[०-९]", raw):
        if options.get("language") != "hi" or re.search("[0-9]", raw):
            held = (dict(amount=None) if role in FINANCE else
                    dict(time=None, date=None, utc_time=None, utc=None, tentative=False))
            return dict(observation, state="unknown", warnings=["unsupported_digit_mix_or_locale"], **held)
        raw = raw.translate(_DIGITS)
        observation["digit_normalization"] = dict(script="Devanagari", normalized=raw)
    result = _financial(raw, role, options) if role in FINANCE else milestone(raw, role, options)
    return dict(observation, **result)
