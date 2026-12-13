"""Interpret an explicitly labelled schedule row without guessing a year or cutoff."""
from datetime import datetime, timedelta
import re

from lots.model import plain
from network.rules import identifier
from normalize.report import _event
from policy.model import fields, require
from provenance import parse_time

LABELS = {
    "last date for submission": "submission_close",
    "bid submission deadline": "submission_close",
    "submission close": "submission_close",
    "technical cover opens": "technical_opening",
    "technical bid opening": "technical_opening",
    "technical opening": "technical_opening",
    "financial bid opening date": "financial_opening",
    "financial opening": "financial_opening",
    "pre-bid conference": "pre_bid",
    "pre-bid meeting": "pre_bid",
}
ROLES = tuple(dict.fromkeys(LABELS.values()))
ZONES = {"Asia/Kolkata": "IST", "UTC": "UTC"}


def _same_offset(reading, zone):
    """Compare actual instants for a dated clock, fixed aliases for incomplete clocks."""
    if reading["utc"]:
        local = reading["date"] + "T" + reading["time"]
        return parse_time(local, default_zone=zone)["utc"] == reading["utc"]
    offsets = {"UTC": {"Z", "+00:00", "UTC+00:00"}, "Asia/Kolkata": {"+05:30", "UTC+05:30"}}
    return reading["zone_text"] in offsets[zone["name"]]


def clock(raw, evidence, zone):
    """Reuse the procurement dictionary's time and zone conflict checks."""
    plain(raw, 128)
    cells = {}
    if zone is not None:
        cells["portal_time_zone"] = dict(raw=ZONES[zone["name"]], evidence=zone["evidence"])
    item = dict(raw=raw, evidence=evidence)
    reading = _event(item, cells)
    if reading["reason"] == "zone_conflict":
        # C038 flags unlike tokens. Keep both citations when their offsets agree.
        explicit = _event(item, {})
        if _same_offset(explicit, zone):
            reading = dict(explicit, portal_zone=zone)
    if raw.casefold() in ("to be notified", "to be announced"):
        reading["reason"] = "not_announced"
    require(reading["reason"] not in ("unsupported_format", "invalid_date", "invalid_time",
                                     "invalid_offset", "out_of_range", "ambiguous_date"),
            "Unsupported milestone reading")
    # A wall-clock conversion without a day is not a UTC timestamp.
    reading.update(raw=raw, utc_time=None, utc_day_shift=None)
    if reading["utc"]:
        reading["utc_time"] = reading["utc"][11:-1][:len(reading["time"])]
    elif (reading["reason"] in ("missing_date", "missing_year")
          and reading["zone_text"] in ("UTC", "Z", "IST", "+00:00", "UTC+00:00", "+05:30", "UTC+05:30")):
        local = datetime.fromisoformat("2000-01-01T" + reading["time"])
        india = reading["zone_text"] in ("IST", "+05:30", "UTC+05:30")
        converted = local - timedelta(minutes=330 if india else 0)
        reading.update(utc_time=converted.time().isoformat()[:len(reading["time"])],
                       utc_day_shift=(converted.date() - local.date()).days)
    return reading


def parse(row, evidence, zone):
    fields(row, "label value", "replaces before condition activates revoke undated citation")
    name = " ".join(plain(row["label"], 128).casefold().split())
    require(name in LABELS, "Unknown or ambiguous milestone")
    if "citation" in row:
        plain(row["citation"], 256)
    if "replaces" in row:
        identifier(row["replaces"])
    if "condition" in row:
        require(row["condition"] == "subject to activation notice", "Unsupported condition")
    if "activates" in row:
        identifier(row["activates"])
    for key in ("undated", "revoke"):
        require(key not in row or row[key] is True, "Invalid row flag")
    require(sum(key in row for key in ("condition", "activates", "revoke", "undated")) <= 1,
            "Ambiguous action")
    value = plain(row["value"], 256)
    before = row.get("before")
    require("before" not in row or isinstance(before, str), "Invalid previous value")
    match = re.fullmatch(r"from (.+?) to (.+)", value, re.I)
    if match:
        require(before is None, "Duplicate previous value")
        before, value = match.groups()
    return dict(role=LABELS[name], cell=row, replaces=row.get("replaces"),
                stated_previous=clock(before, evidence, zone) if before is not None else None,
                reading=clock(value, evidence, zone))
