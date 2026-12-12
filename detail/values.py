"""Normalize reviewed labels and values. The enclosing field keeps literal evidence."""
import re

from provenance import parse_time
from .readers import key


_LABELS = {
    "tender id": "official_id", "title": "title", "tender title": "title",
    "reference": "reference", "tender reference number": "reference",
    "issuing organization": "organization", "issuing office": "office",
    "organization chain": "issuer_chain", "organisation chain": "issuer_chain",
    "tender type": "tender_type", "procurement category": "category",
    "offered currency": "offered_currency", "estimate": "estimate",
    "estimated value": "estimate", "accepted price": "accepted_price",
    "emd": "emd", "emd amount": "emd", "tender fee": "tender_fee",
    "processing fee": "processing_fee", "emd exemption": "emd_exemption",
    "submission mode": "submission_mode", "issue date": "issue_date",
    "submission start": "submission_start", "submission end": "submission_end",
    "bid opening": "bid_opening", "pre-bid meeting": "pre_bid",
    "work duration": "work_duration", "contract period": "contract_period",
    "inviting authority": "issuer_address", "work location": "work_location",
    "tender status": "status",
}
_CODES = {
    "tender_type": {"limited": "limited", "open": "open", "single": "single"},
    "category": {"civil construction": "works", "works": "works",
                 "goods": "goods", "services": "services"},
    "submission_mode": {"offline sealed bid": "physical", "online": "online"},
    "status": {"technical evaluation": "technical_evaluation", "cancelled": "cancelled",
               "open": "open", "awarded": "awarded"},
}
_EVENTS = {"issue_date", "submission_start", "submission_end", "bid_opening", "pre_bid"}
_MONEY = {"emd", "tender_fee", "processing_fee", "estimate", "accepted_price"}
_CURRENCY = {"₹": "INR", "INR": "INR", "USD": "USD", "EUR": "EUR", "GBP": "GBP"}
_PRICE = re.compile(
    r"(?:(₹|INR|USD|EUR|GBP)\s*)?"
    r"(nil|(?:[0-9]{1,15}|[0-9]{1,2}(?:,[0-9]{2}){1,5},[0-9]{3}|"
    r"[0-9]{1,3}(?:,[0-9]{3}){1,4})(?:\.[0-9]{1,2})?)"
    r"(?:\s+(lakhs?|crores?))?", re.ASCII | re.I)
_PERIOD = re.compile(r"(?:within )?([1-9][0-9]{0,5}) (calendar days?|working days?|(?:calendar )?months?)")


def role(label):
    return _LABELS.get(key(label))


def _price(raw):
    value = key(raw)
    unresolved = dict(amount=None, currency=None)
    if not value:
        return dict(unresolved, state="blank")
    if value in {"refer nit", "refer to nit", "as per nit"}:
        return dict(unresolved, state="reference", referral=raw)
    match = _PRICE.fullmatch(value)
    if not match or (match[2] == "nil" and match[3]):
        return dict(unresolved, state="unknown")
    currency = _CURRENCY.get((match[1] or "").upper())
    if match[2] == "nil":
        return dict(state="zero", amount=0, currency=currency)
    whole, _, fraction = match[2].replace(",", "").partition(".")
    # Shift the decimal point with integer arithmetic. Never pass through float.
    digits = int(whole + fraction)
    if match[3]:
        places = 5 if match[3].startswith("lakh") else 7
        amount = digits * 10 ** (places - len(fraction))
    elif digits and fraction:
        amount = f"{int(whole)}.{fraction}"
    else:
        amount = digits
    return dict(state="number" if digits else "zero", amount=amount, currency=currency)


def interpret(name, raw):
    """Return the derived facts and a possible reason for review."""
    value = key(raw)
    if name in _MONEY:
        price = _price(raw)
        if price["state"] in ("blank", "reference", "unknown"):
            return price, price["state"] + "_amount"
        return price, None if price["currency"] else "currency_unknown"
    if name in _EVENTS:
        event = parse_time(raw)
        return dict(time=event), event["reason"]
    if not value:
        return dict(value=None), "blank_field"
    if name in _CODES or name == "offered_currency":
        code = (_CURRENCY.get(raw.strip().upper()) if name == "offered_currency"
                else _CODES[name].get(value))
        return dict(code=code), None if code else "unmapped_value"
    if name in ("work_duration", "contract_period"):
        period = _PERIOD.fullmatch(value)
        if not period:
            return dict(count=None, unit=None), "unknown_duration"
        unit = period[2].removesuffix("s").replace(" ", "_")
        return dict(count=int(period[1]), unit="calendar_month" if unit == "month" else unit), None
    if name == "issuer_chain":
        parts = raw.split(">")
        if len(parts) == 2 and all(p.strip() for p in parts):
            return dict(organization=parts[0].strip(), office=parts[1].strip()), None
        return dict(organization=None, office=None), "ambiguous_issuer"
    return dict(value=raw), None
