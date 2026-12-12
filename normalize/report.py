"""Normalize cited cells only after the detail reader binds the response."""
import json
import re

from adapter.cli import PANEL_LIMIT
from detail import inspect
from detail.readers import key
from detail.report import _review
from policy.model import fields, require
from provenance import parse_time
from .money import money


_VERSION = "v3"
_MONEY = {"estimate", "accepted_price", "emd", "tender_fee", "processing_fee",
          "bid_security", "turnover_threshold"}
_DATES = {"submission_start", "submission_end", "bid_opening", "issue_date", "pre_bid"}
_LABELS = {"bid security": "bid_security", "turnover threshold": "turnover_threshold",
           "date format": "date_format", "portal time zone": "portal_time_zone",
           "awarded value": "accepted_price", "portal processing fee": "processing_fee",
           "bid security exemption": "security_exemption"}
_SLASH = re.compile(r"([0-9]{1,2})/([0-9]{1,2})(?:/([0-9]{4}))?([ T].*)?")
_EXEMPT = re.compile(
    r"(?:exemption applies |exempt )?only (?:to|for) (?:qualifying|eligible) "
    r"(mse|msme|startups|bidders)\.?"
)


def _event(item, cells):
    raw = item["raw"]
    text = raw.strip()
    slash = _SLASH.fullmatch(text)
    convention = cells.get("date_format")
    zone = cells.get("portal_time_zone")
    if slash:
        if not convention or convention["raw"].strip().upper() != "DD/MM/YYYY":
            return dict(date=None, utc=None, precision=None, reason="ambiguous_date")
        if not slash[3]:
            return dict(date=None, utc=None, precision=None, reason="missing_year",
                        format_evidence=convention["evidence"])
        text = f"{slash[3]}-{slash[2]:0>2}-{slash[1]:0>2}" + (slash[4] or "")
    event = parse_time(text)
    if event["zone_origin"] == "explicit":
        event["zone_evidence"] = item["evidence"]
        if zone and zone["raw"].strip() in {"IST", "UTC"} and zone["raw"].strip() != event["zone_text"]:
            event.update(utc=None, reason="zone_conflict", conflicting_evidence=zone["evidence"])
    elif zone and event["reason"] == "missing_timezone" and zone["raw"].strip() in {"IST", "UTC"}:
        event = parse_time(text + " " + zone["raw"].strip())
        event.update(zone_origin="portal", zone_evidence=zone["evidence"])
    if slash:
        event["format_evidence"] = convention["evidence"]
    # Never pass reconstructed text off as the original wording.
    del event["raw"]
    return event


def _convert(name, item, cells, rounding):
    if name in {"emd_exemption", "security_exemption", "emd", "bid_security"}:
        text = key(item["raw"])
        match = _EXEMPT.fullmatch(text)
        separate = name in {"emd_exemption", "security_exemption"}
        if match and (separate or text.startswith(("exemption applies ", "exempt "))):
            return dict(state="conditional", eligibility=match[1].upper(), condition=item["raw"],
                        amount=None), None
        if separate:
            return dict(state="unknown", eligibility=None), "unresolved_exemption"
    if name in _MONEY:
        value = money(name, item, rounding)
        if value["state"] in {"conflict", "unknown", "blank", "reference"}:
            return value, value["state"] + "_amount"
        if value["currency"] is None and value["state"] != "percentage":
            return value, "currency_unknown"
        return value, None
    if name in _DATES:
        event = _event(item, cells)
        return dict(time=event), event["reason"]
    if name in {"contract_period", "work_duration"}:
        if item.get("unit") is None:
            return dict(unit=None, quantity=None), "unknown_duration"
        basis, unit = item["unit"].split("_")
        return dict(unit=unit, basis=basis, quantity=item["count"]), None
    if name in {"date_format", "portal_time_zone"}:
        valid = (item["raw"].strip().upper() == "DD/MM/YYYY" if name == "date_format"
                 else item["raw"].strip() in {"IST", "UTC"})
        return {}, None if valid else "unsupported_declaration"
    # The surrounding detail fields retain their literal label, evidence and text.
    return {}, None


def _options(panel):
    fields(panel, "identity request capture", "max_bytes budget_ms rounding")
    size = len(json.dumps(panel, allow_nan=False, ensure_ascii=False, separators=(",", ":")).encode())
    require(size <= PANEL_LIMIT, "Oversized normalization panel")
    if "rounding" not in panel:
        return None
    options = panel["rounding"]
    fields(options, "mode places")
    require(options["mode"] == "half_up" and type(options["places"]) is int
            and 0 <= options["places"] <= 9, "Unknown rounding policy")
    return dict(options)


def normalize(panel):
    """Read one saved table, maintaining the distinction between terms and amounts."""
    rounding = _options(panel)
    detail = inspect({k: v for k, v in panel.items() if k != "rounding"})
    result = dict(status=detail["status"], source=detail["source"], dictionary=_VERSION,
                  fields={}, unmapped=[], warnings=[], held_for_review=[], zero_deposit=False,
                  fetch_allowed=False, publication_allowed=False)
    if detail["status"] != "parsed":
        result["warnings"] = detail["warnings"]
        return result
    cells = dict(detail["fields"])
    for item in detail["unmapped"]:
        name = _LABELS.get(key(item["label"]))
        if name is None:
            result["unmapped"].append(item)
            result["warnings"].append(dict(code="unmapped_label", cell=item["evidence"]["cell"]))
        else:
            require(name not in cells, "Duplicate normalization role")
            cells[name] = item
    for name, item in cells.items():
        value, reason = _convert(name, item, cells, rounding)
        original = {k: item[k] for k in ("raw", "label", "evidence")}
        result["fields"][name] = dict(original, **value)
        if reason:
            result["warnings"].append(dict(field=name, code=reason))
    facts = result["fields"]
    if "submission_end" in facts:
        # Recheck ordering after applying the issuer's date and zone declarations.
        review = dict(fields=facts, notice=None, warnings=result["warnings"])
        _review(review)
        result["held_for_review"] = review["held_for_review"]
    # This filter requires an explicit, unconditional EMD zero. Unknown extra
    # clauses, even on an unfamiliar row, may change who owes the deposit.
    result["zero_deposit"] = (
        facts.get("emd", {}).get("state") == "zero" and
        not {"emd_exemption", "security_exemption", "bid_security"}.intersection(facts) and
        not result["unmapped"]
    )
    return result
