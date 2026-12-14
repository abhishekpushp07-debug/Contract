"""R33 Exit: every amount and date shown on a card must reopen at an exact page crop or workbook cell."""
from decimal import Decimal
from hashlib import sha256

from ocr import reopen as reopen_scan  # reuse the OCR crop re-reader (checks routing and grants again)
from values import normalize
from v3.r33 import characters, sheets
from v3.r33.core import Rejected, digest


def scan_fields(transcript):
    """R33-exit Amount and closing date read from a permitted scan, each with its word locator."""
    routed = characters.amount_review(transcript)
    fields = []
    for a in routed["amounts"][:1]:
        fields.append({"name": "emd", "kind": "amount", "value": a["decimal"], "ref": a["locator"],
                       "status": "review" if a["review"] else "ok", "reason": a["review"]})
    for region in transcript["pages"][0]["regions"]:
        for word in region["words"]:
            if "/" in word["raw"]:
                date = normalize(word["raw"], "submission_end", "hi-IN").get("date")
                fields.append({"name": "closing_date", "kind": "date", "value": date, "ref": word["locator"],
                               "status": "ok" if date and "uncertain_glyph" not in word["warnings"] else "review",
                               "reason": None})
    return fields


def verify_card(fields, scans, workbooks, ledger=None):
    """R33-exit Show a field only if it reopens exactly; otherwise suppress it and queue its page for review."""
    shown, suppressed, review = {}, [], []
    for f in fields:
        ref, reason = f.get("ref"), None
        if f.get("status") != "ok":
            reason = f.get("reason") or "uncertain_reading"
        elif not ref or not (ref.get("cell") or ref.get("page")):
            reason = "no_exact_reference"
        elif "cell" in ref:
            try:
                value = sheets.reopen(workbooks[ref["workbook"]], ref)
            except (KeyError, Rejected):
                value = None
            if value is None or Decimal(str(value)) != Decimal(f["value"]):
                reason = "cell_mismatch"
        else:
            saved = scans.get(ref.get("hash"))
            try:
                crop = reopen_scan(saved, ref) if saved else None
            except ValueError:
                crop = None
            if crop is None or sha256(crop).hexdigest() != ref.get("crop_sha256"):
                reason = "crop_mismatch"
        if reason:
            suppressed.append({"name": f["name"], "reason": reason})
            if ref and ref.get("page") and "cell" not in ref:
                item = {"hash": ref.get("hash"), "page": ref["page"], "field": f["name"], "reason": reason}
                review.append(item)
                if ledger is not None:
                    ledger.record("local_review", f"{ref.get('hash')}:{ref['page']}:{f['name']}", item)
        else:
            shown[f["name"]] = {"value": f["value"], "ref": ref}
    result = {"shown": shown, "suppressed": suppressed, "review": review}
    return dict(result, digest=digest(result))
