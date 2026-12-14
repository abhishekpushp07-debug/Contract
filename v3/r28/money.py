"""R28 group 4: integer-paise ranges, deposit states, unknown-value grouping and one-lot evaluation."""
import re

from v3.r28.core import Rejected

AMOUNT = re.compile(r"(\d{1,13})(?:\.(\d{1,2}))?")
GROUPED = re.compile(r"\d{1,3}(?:,\d{2})*,\d{3}(?:\.\d{1,2})?|\d{1,3}(?:,\d{3})+(?:\.\d{1,2})?")
DEPOSIT_STATES = ("required", "zero", "conditional_exemption", "unknown")


def paise(text):
    """R28.16 Exact rupee text (optional Indian or international grouping) to integer paise; floats refused."""
    if not isinstance(text, str):
        raise Rejected("amount_must_be_text", value=repr(text))
    raw = text.strip().removeprefix("₹").strip()
    if "," in raw:
        if not GROUPED.fullmatch(raw):
            raise Rejected("invalid_amount", value=text)
        raw = raw.replace(",", "")
    match = AMOUNT.fullmatch(raw)
    if not match:
        raise Rejected("invalid_amount", value=text)
    return int(match.group(1)) * 100 + int((match.group(2) or "0").ljust(2, "0"))


def bounds(lo_text=None, hi_text=None):
    lo = paise(lo_text) if lo_text is not None else None
    hi = paise(hi_text) if hi_text is not None else None
    if lo is not None and hi is not None and lo > hi:
        raise Rejected("empty_amount_range", value=[lo_text, hi_text])
    return lo, hi


def within(value, lo, hi):
    """R28.16/17 Inclusive integer comparison on both bounds; no display rounding."""
    return (lo is None or value >= lo) and (hi is None or value <= hi)


def lakh(amount):
    """R28 Display only: rupees in lakh to two places (never used for comparison)."""
    return f"₹{amount / 10_000_000:.2f} lakh"


def estimate_ok(lot, lo, hi):
    return lot["estimate"] is not None and within(lot["estimate"], lo, hi)


def emd_ok(lot, lo, hi):
    """R28.17 The lot's own verified deposit amount, inclusive; unknown or conditional amounts never pass a bound."""
    emd = lot["emd"]
    if lo is None and hi is None:
        return True
    return emd["state"] in ("required", "zero") and within(emd["amount"], lo, hi)


def deposit_from_cell(cell, condition=None):
    """R28.18 Keep required, zero, conditional exemption and unknown apart; the amount stays nullable."""
    text = (cell or "").strip()
    if not text:
        return {"state": "conditional_exemption" if condition else "unknown", "amount": None,
                "condition": condition}
    amount = paise(text)
    if amount == 0:
        return {"state": "zero", "amount": 0, "condition": None}
    return {"state": "required", "amount": amount, "condition": condition}


def estimate_group(lot, lo, hi, include_unknown=False):
    """R28.19 (unknown estimate AND option on) OR (known estimate within range)."""
    if lot["estimate"] is None:
        return bool(include_unknown) or (lo is None and hi is None)
    return within(lot["estimate"], lo, hi)


def current_lots(notice):
    """R28.20 One row per lot: the highest revision only, so facts from different revisions never mix."""
    latest = {}
    for lot in notice["lots"]:
        if lot["id"] not in latest or lot["revision"] > latest[lot["id"]]["revision"]:
            latest[lot["id"]] = lot
    return [latest[k] for k in sorted(latest)]


def financial_lots(notice, f):
    """R28.20 Correlated EXISTS: estimate group and EMD bounds must both hold on the same current lot."""
    est = bounds(f.get("estimate_min"), f.get("estimate_max"))
    emd = bounds(f.get("emd_min"), f.get("emd_max"))
    return [lot["id"] for lot in current_lots(notice)
            if estimate_group(lot, *est, f.get("include_unknown_estimate", False)) and emd_ok(lot, *emd)]
