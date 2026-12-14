"""R33 Group 2 (character reliability): doubtful glyphs, digits, amount tokens, date checks and error rates."""
from decimal import Decimal
import re
import unicodedata

from ocr.fields import character_errors  # reuse the unit-cost edit distance
from ocr.glyphs import WIDTH
from values import normalize  # reuse the existing amount and milestone grammar
from v3.r33.core import Rejected, digest

TOKEN = re.compile(r"(?P<cur>₹|Rs\.? ?|INR ?)?(?P<int>[0-9][0-9,]*)(?P<dec>\.[0-9]+)?")
INDIAN = re.compile(r"[0-9]{1,2}(?:,[0-9]{2})*,[0-9]{3}")
CONFUSABLE = set("OoIlSBZ")


def doubtful(transcript, ledger=None):
    """R33.06 Keep page, word box, glyph box, raw token and engine score for every uncertain glyph."""
    out = []
    for page in transcript["pages"]:
        for r, region in enumerate(page["regions"]):
            for w, word in enumerate(region["words"]):
                reading = word["readings"][0]
                for g, glyph in enumerate(reading["glyphs"]):
                    if glyph["certain"]:
                        continue
                    left, top, _, bottom = word["box"]
                    item = {"page": page["page"], "region": r, "word": w, "glyph": g, "token": word["raw"],
                            "reading": glyph["raw"], "score": glyph["score"],
                            "alternatives": glyph["alternatives"], "word_box": word["box"],
                            "glyph_box": [left+g*WIDTH, top, left+(g+1)*WIDTH, bottom],
                            "pdf_box": word["locator"]["pdf_box"], "crop_sha256": word["locator"]["crop_sha256"],
                            "image_sha256": word["locator"]["image_sha256"]}
                    out.append(item)
                    if ledger is not None:
                        ledger.record("glyph_review", f"{item['image_sha256']}:{r}:{w}:{g}", item)
    return out


def digits(token):
    """R33.07 Map each digit by code point into a separate string; keep the token; mixed scripts need review."""
    if not token or not all(unicodedata.digit(ch, None) is not None for ch in token):
        raise Rejected("not_a_numeral", token=token)
    scripts = sorted({"Devanagari" if "०" <= ch <= "९" else "ASCII" if ch.isascii() else "other"
                      for ch in token})
    mapped = "".join(str(unicodedata.digit(ch)) for ch in token)
    mixed = len(scripts) > 1
    return {"source": token, "digits": mapped, "scripts": scripts,
            "map": [[ch, unicodedata.digit(ch)] for ch in token],
            "status": "review" if mixed else "mapped", "reason": "mixed_digit_scripts" if mixed else None}


def amount(token):
    """R33.08 Keep the exact token, symbol and punctuation offsets beside a decimal; grouping must hold."""
    m = TOKEN.fullmatch(token)
    if not m:
        return {"token": token, "status": "review", "reason": "not_an_amount", "decimal": None}
    whole, dec = m["int"], m["dec"] or ""
    punctuation = [[i, ch] for i, ch in enumerate(token) if ch in ",."]
    if "," not in whole:
        grouping = "none"
    elif INDIAN.fullmatch(whole):
        grouping = "indian"
    else:
        grouping = "mismatch"
    result = {"token": token, "symbol": (m["cur"] or "").strip() or None,
              "currency": "INR" if m["cur"] else None, "punctuation": punctuation, "grouping": grouping,
              "scale": len(dec)-1 if dec else 0}
    if grouping == "mismatch":
        return dict(result, status="review", reason="grouping_mismatch", decimal=None)
    value = format(Decimal(whole.replace(",", "") + dec), "f")
    cross = normalize(token.replace("Rs ", "₹"), "amount", "en-IN")
    return dict(result, status="parsed", reason=None, decimal=value, agrees_with_values=cross["amount"] == value)


def compare_dates(text_layer, image, role="submission_end"):
    """R33.09 Hold a critical date when text-layer and image readings at one clause differ."""
    if text_layer["clause"] != image["clause"]:
        raise Rejected("locator_mismatch", text=text_layer["clause"], image=image["clause"])
    dates = {}
    for name, reading in (("text_layer", text_layer), ("image", image)):
        dates[name] = normalize(reading["raw"], role, "hi-IN").get("date")
    if None in dates.values():
        hold = "unreadable"
    elif dates["text_layer"] != dates["image"]:
        hold = "date_conflict"
    else:
        hold = None
    return {"clause": text_layer["clause"], "dates": dates, "hold": hold, "publish": hold is None,
            "sources": {"text_layer": text_layer["locator"], "image": image["locator"]}}


def policy(text):
    """R33.10 Fixed normalisation: NFC, then single spaces, no outer whitespace."""
    return " ".join(unicodedata.normalize("NFC", text).split())


def error_rate(reference, observed):
    """R33.10 Character error rate = edit distance / reference length after the fixed policy."""
    ref, obs = policy(reference), policy(observed)
    counted = character_errors(ref, obs)
    rate = Decimal(counted["errors"]) / Decimal(len(ref))
    return {"errors": counted["errors"], "characters": len(ref), "rate": format(rate.quantize(Decimal("0.0001")), "f"),
            "percent": format((rate*100).quantize(Decimal("0.01")), "f"), "policy": "NFC+single-space"}


def amount_review(transcript, ledger=None):
    """R33-2 Route every amount word: doubtful glyphs, letter/digit confusion or bad grouping go to review."""
    unsure = {(d["region"], d["word"]) for d in doubtful(transcript)}
    out = []
    for page in transcript["pages"]:
        for r, region in enumerate(page["regions"]):
            for w, word in enumerate(region["words"]):
                token = word["readings"][0]["raw"] if (r, w) not in unsure else word["raw"]
                if "/" in token or not (token.startswith("₹") or token[:1].isdigit()):
                    continue  # dates are compared by R33.09, not routed as amounts
                body = token.lstrip("₹")
                if (r, w) in unsure:
                    reason = "doubtful_glyph"
                elif any(ch in CONFUSABLE for ch in body) and any(ch.isdigit() for ch in body):
                    reason = "digit_letter_confusion"
                else:
                    parsed = amount(token)
                    reason = parsed["reason"]
                item = {"page": page["page"], "token": token, "box": word["box"], "locator": word["locator"],
                        "crop_sha256": word["locator"]["crop_sha256"], "review": reason,
                        "decimal": None if reason else amount(token)["decimal"]}
                out.append(item)
                if reason and ledger is not None:
                    ledger.record("amount_review", f"{word['locator']['crop_sha256']}:{r}:{w}", item)
    return {"amounts": out, "review": [a for a in out if a["review"]], "digest": digest(out)}
