"""Keep the issuer's literal date, precision and time-zone evidence together."""
from datetime import date, datetime, timedelta, time, timezone
import re
from zoneinfo import ZoneInfo

from policy.model import require
from sources.samples import _timezone as reviewed_timezone


_MONTHS = "January February March April May June July August September October November December".split()
_DATE = r"[0-9]{4}-[0-9]{2}-[0-9]{2}|[0-9]{1,2} [a-zA-Z]+(?: [0-9]{4})?"
_TIME = r"[0-9]{2}:[0-9]{2}(?::[0-9]{2})?"
_ZONE = r"IST|Z|UTC(?:[+-][0-9]{2}:[0-9]{2})?|[+-][0-9]{2}:[0-9]{2}"
_ASSERTION = re.compile(
    rf"(?:(?P<day>{_DATE})(?:[ T](?P<clock>{_TIME}))?|(?P<alone>{_TIME}))"
    rf"(?: ?(?P<zone>{_ZONE}))?"
)


def _calendar(day):
    if "-" in day:
        return date.fromisoformat(day).isoformat(), None
    number, name, *year = day.split()
    month = _MONTHS.index(name.title()) + 1
    if year:
        return date(int(year[0]), month, int(number)).isoformat(), None
    # Validate February 29 without supplying a year to the assertion.
    date(2000, month, int(number))
    return None, f"{month:02}-{int(number):02}"


def _explicit(token):
    if token == "IST":  # Indian public procurement context
        return "Asia/Kolkata", ZoneInfo("Asia/Kolkata")
    if token in ("UTC", "Z"):
        return "UTC", timezone.utc
    offset = token.removeprefix("UTC")
    hours, minutes = int(offset[1:3]), int(offset[-2:])
    require(hours < 24 and minutes < 60 and offset != "-00:00", "Invalid or unknown offset")
    delta = timedelta(hours=hours, minutes=minutes)
    return "UTC" + offset, timezone(-delta if offset[0] == "-" else delta)


def _instants(local, zone):
    # A gap has no round-tripping candidate. A fold has two distinct instants.
    candidates = set()
    for fold in (0, 1):
        utc = local.replace(tzinfo=zone, fold=fold).astimezone(timezone.utc)
        if utc.astimezone(zone).replace(tzinfo=None) == local:
            candidates.add(utc)
    return candidates


def parse_time(raw, *, default_zone=None):
    """Interpret one issuer assertion. An unresolved value never gets a UTC instant."""
    require(isinstance(raw, str), "Expected original date text")
    raw.encode("utf-8")
    default = reviewed_timezone(default_zone)
    result = dict(raw=raw, precision=None, date=None, month_day=None, time=None,
                  zone_text=None, timezone=None, zone_origin=None, zone_evidence=None,
                  utc=None, reason=None)
    value = raw.strip()
    match = _ASSERTION.fullmatch(value)
    if not match:
        if not value:
            result["reason"] = "missing_time"
        elif re.match(r"[0-9]{1,2}/[0-9]{1,2}/[0-9]{2}", value):
            result["reason"] = "ambiguous_date"
        else:
            result["reason"] = "unsupported_format"
        return result

    day, clock, token = match["day"], match["clock"] or match["alone"], match["zone"]
    result.update(time=clock, zone_text=token,
                  precision=("second" if len(clock) == 8 else "minute") if clock else "day")
    try:
        if day:
            result["date"], result["month_day"] = _calendar(day)
    except ValueError:
        result["reason"] = "invalid_date"
        return result
    zone = None
    if token:
        try:
            result["timezone"], zone = _explicit(token)
        except ValueError:
            result["reason"] = "invalid_offset"
            return result
        result["zone_origin"] = "explicit"
    elif default:
        zone = ZoneInfo(default["name"])
        result.update(timezone=default["name"], zone_origin="source_default",
                      zone_evidence=default["evidence"])

    if not clock:
        result["reason"] = "missing_time"
    else:
        try:
            time.fromisoformat(clock)
        except ValueError:
            result["reason"] = "invalid_time"
            return result
        if not result["date"]:
            result["reason"] = "missing_year" if day else "missing_date"
        elif zone is None:
            result["reason"] = "missing_timezone"
        else:
            local = datetime.fromisoformat(result["date"] + "T" + clock)
            try:
                candidates = _instants(local, zone)
            except OverflowError:
                result["reason"] = "out_of_range"
                return result
            if len(candidates) == 1:
                result["utc"] = candidates.pop().isoformat().replace("+00:00", "Z")
            else:
                result["reason"] = "ambiguous_time" if candidates else "nonexistent_time"
    return result
