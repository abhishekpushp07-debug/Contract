"""R28 group 3: publication, submission-start and closing ranges evaluated in the issuer's time."""
from datetime import date, datetime, time, timedelta, timezone
import re
from zoneinfo import ZoneInfo

from v3.r28.core import Rejected

DAY = re.compile(r"\d{4}-\d{2}-\d{2}")
MINUTE = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2})?")
PRESETS = {"today": 1, "7d": 7}


def local(text):
    """R28 Parse a source-local value into ('day', date) or ('minute', naive datetime)."""
    if isinstance(text, str) and DAY.fullmatch(text):
        return "day", date.fromisoformat(text)
    if isinstance(text, str) and MINUTE.fullmatch(text):
        return "minute", datetime.fromisoformat(text)
    raise Rejected("invalid_local_time", value=text)


def instant(text, tz):
    precision, value = local(text)
    if precision != "minute":
        raise Rejected("time_required", value=text)
    return value.replace(tzinfo=ZoneInfo(tz)).astimezone(timezone.utc)


def utc(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00")).astimezone(timezone.utc)


def day_window(date_from, date_to, tz):
    """R28.11 Inclusive calendar dates become [start of from-day, start of the day after to-day) in source time."""
    if not (DAY.fullmatch(date_from or "") and DAY.fullmatch(date_to or "")):
        raise Rejected("invalid_date", value=[date_from, date_to])
    lo, hi = date.fromisoformat(date_from), date.fromisoformat(date_to)
    if lo > hi:
        raise Rejected("empty_date_range", value=[date_from, date_to])
    zone = ZoneInfo(tz)
    return {"from": lo, "to": hi, "start": datetime.combine(lo, time(), zone).astimezone(timezone.utc),
            "end": datetime.combine(hi + timedelta(days=1), time(), zone).astimezone(timezone.utc)}


def published_in(notice, date_from, date_to):
    """R28.11 Half-open comparison of the publication instant with the inclusive range (None if unstated)."""
    window = day_window(date_from, date_to, notice["tz"])
    if notice["published"] is None:
        return None
    precision, parsed = local(notice["published"])
    if precision == "day":
        return window["from"] <= parsed <= window["to"]
    return window["start"] <= instant(notice["published"], notice["tz"]) < window["end"]


def verified_start(notice, lot):
    """R28.12 Only a verified submission start is usable; publication never stands in for it."""
    return instant(lot["start"], notice["tz"]) if lot["start"] and lot["start_verified"] else None


def start_in(notice, lot, date_from, date_to):
    """R28.12 True/False for a verified start, None (unknown) when the start is missing or unverified."""
    value = verified_start(notice, lot)
    if value is None:
        return None
    window = day_window(date_from, date_to, notice["tz"])
    return window["start"] <= value < window["end"]


def effective_closing(notice, lot):
    """R28.13 The latest verified correction for this lot (or all lots) wins over the printed deadline."""
    applicable = [c for c in notice["corrections"] if c["verified"] and c["lot"] in (lot["id"], "*")]
    return max(applicable, key=lambda c: c["seq"])["closing"] if applicable else lot["closing"]


def closing_in(notice, lot, date_from, date_to):
    """R28.13/15 Date-only deadlines compare as calendar dates; timed ones use the half-open window."""
    value = effective_closing(notice, lot)
    if value is None:
        return None
    window = day_window(date_from, date_to, notice["tz"])
    precision, parsed = local(value)
    if precision == "day":
        return window["from"] <= parsed <= window["to"]
    return window["start"] <= instant(value, notice["tz"]) < window["end"]


def closing_lots(notice, date_from, date_to):
    return [lot["id"] for lot in notice["lots"] if closing_in(notice, lot, date_from, date_to)]


def closing_soon(notices, now, preset="today", device_tz="Asia/Kolkata"):
    """R28.14 Preset day boundaries come from a fixed instant in each issuer's zone; the device zone is display only."""
    if preset not in PRESETS:
        raise Rejected("unknown_preset", preset=preset)
    moment = utc(now)
    ids = []
    for notice in notices:
        zone = ZoneInfo(notice["tz"])
        today = moment.astimezone(zone).date()
        end_day = today + timedelta(days=PRESETS[preset])
        end = datetime.combine(end_day, time(), zone).astimezone(timezone.utc)
        for lot in notice["lots"]:
            value = effective_closing(notice, lot)
            if value is None:
                continue
            precision, parsed = local(value)
            if (today <= parsed < end_day) if precision == "day" else (moment <= instant(value, notice["tz"]) < end):
                ids.append(notice["id"])
                break
    return {"ids": sorted(ids), "preset": preset,
            "device_clock": moment.astimezone(ZoneInfo(device_tz)).strftime("%Y-%m-%d %H:%M")}


def deadline_view(notice, lot):
    """R28.15 Render the effective deadline with its precision; a date-only value gets no invented time."""
    value = effective_closing(notice, lot)
    if value is None:
        return {"date": None, "time": None, "precision": "unknown", "text": "Closing date not stated"}
    precision, parsed = local(value)
    if precision == "day":
        return {"date": parsed.isoformat(), "time": None, "precision": "day",
                "text": f"{parsed:%d %b %Y} (time not stated)"}
    zone = parsed.replace(tzinfo=ZoneInfo(notice["tz"])).tzname()
    return {"date": parsed.date().isoformat(), "time": f"{parsed:%H:%M}", "precision": "minute",
            "text": f"{parsed:%d %b %Y}, {parsed:%H:%M} {zone}"}
