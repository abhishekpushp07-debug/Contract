"""Local civil dates, time-of-day readings and unresolved delivery terms."""
from datetime import date, datetime, timedelta
import re

from detail.readers import key

_MONTHS = {
    name: i for names in (
        "january february march april may june july august september october november december",
        "जनवरी फरवरी मार्च अप्रैल मई जून जुलाई अगस्त सितंबर अक्टूबर नवंबर दिसंबर",
    ) for i, name in enumerate(names.split(), 1)
}
_MONTHS.update({"फ़रवरी": 2, "सितम्बर": 9, "नवम्बर": 11, "दिसम्बर": 12})
_CLOCK = re.compile(r"([0-9]{1,2}):([0-9]{2})(?: ?(am|pm))?(?: (ist|utc))?")
_NAMED = re.compile(r"([0-9]{1,2})(?:–([0-9]{1,2}))? ([^ 0-9]+)(?: ([0-9]{4}))?")
_OFFSETS = {"IST": 330, "UTC": 0}


def _local_date(day, has_year):
    return day.isoformat() if has_year else f"--{day.month:02}-{day.day:02}"


def _date(text, role, options):
    # Unknown years stay partial, even if validation needs a leap year.
    if match := _NAMED.fullmatch(text):
        start, end, month, year = match.groups()
        first = date(int(year) if year else 2000, _MONTHS[month], int(start))
        if end:
            last = first.replace(day=int(end))
            if role != "inspection" or first > last:
                raise ValueError("Invalid window")
            return dict(state="window", start=_local_date(first, year),
                        end=_local_date(last, year), inclusive=True)
        return dict(date=_local_date(first, year))
    if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", text):
        return dict(date=date.fromisoformat(text).isoformat())
    if match := re.fullmatch(r"([0-9]{1,2})/([0-9]{1,2})/([0-9]{2}|[0-9]{4})", text):
        if "date_order" not in options or len(match[3]) != 4:
            return dict(state="ambiguous", date=None)
        a, b, year = map(int, match.groups())
        day, month = (a, b) if options["date_order"] == "DMY" else (b, a)
        return dict(date=date(year, month, day).isoformat(), order=options["date_order"])
    raise ValueError("Unsupported date")


def _clock(text):
    parsed = _CLOCK.fullmatch(text)
    if not parsed:
        raise ValueError("Invalid clock")
    hour, minute = int(parsed[1]), int(parsed[2])
    if parsed[3]:
        if not 1 <= hour <= 12:
            raise ValueError("Invalid 12-hour clock")
        hour = hour % 12 + (12 if parsed[3] == "pm" else 0)
    if hour > 23 or minute > 59:
        raise ValueError("Out of range")
    return f"{hour:02}:{minute:02}", parsed[4].upper() if parsed[4] else None


def _read(text, role, options):
    base = dict(state="local", date=None, time=None, precision=None, zone=None, zone_origin=None,
                utc_time=None, utc=None, warnings=[])
    warnings = base["warnings"]
    if role == "delivery":
        duration = re.fullmatch(r"within ([1-9][0-9]{0,4}) (days|calendar days|working days|months) "
                                r"from (order|agreement|award|dispatch)", text)
        if duration:
            return dict(state="relative", quantity=int(duration[1]), unit=duration[2], anchor=duration[3],
                        deadline=None, warnings=["deadline_unresolved"])
    if role == "order_date" and text in ("unavailable", "order date unavailable"):
        return dict(base, state="unavailable", warnings=["missing_anchor"])
    if role == "inspection":
        text = text.removeprefix("inspection ")
    if role == "submission_end" and text.startswith("closes "):
        if text.endswith(", time absent") and ":" in text:
            raise ValueError("Contradictory closing wording")
        text = text.removeprefix("closes ").removesuffix(", time absent")

    if text.startswith("midnight at start of "):
        text = text.removeprefix("midnight at start of ") + " 00:00"
    # Match a complete trailing clock. Unsupported suffixes can never be dropped.
    suffix = re.search(r"(?:(?<= )|(?<=t)|^)(" + _CLOCK.pattern + r")$", text)
    zone = None
    if suffix:
        base["time"], zone = _clock(suffix[1])
        text = text[:suffix.start()]
        if text.endswith("t") and not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}t", text):
            raise ValueError("Invalid separator")
        text = text[:-1] if text else ""
        base["precision"] = "minute"
    if text:
        base.update(_date(text, role, options))
        if base["state"] == "window" and suffix:
            raise ValueError("Unsupported window clock")
        if base["state"] == "ambiguous":
            warnings.append("ambiguous_date")
        else:
            if not suffix:
                base["precision"] = "day"
            if (base["date"] or base["start"]).startswith("--"):
                warnings.append("year_absent")
    elif not suffix:
        raise ValueError("Missing milestone")
    else:
        warnings.append("date_absent")
    if not suffix:
        return base

    default = options.get("portal_zone")
    if zone:
        base.update(zone=zone, zone_origin="stated")
        if default and zone != default:
            warnings.append("zone_conflict")
            return base
    elif default:
        zone = default
        base.update(zone=zone, zone_origin="assumed")
        warnings.append("assumed_zone")
    else:
        warnings.append("zone_unknown")
        return base
    minutes = int(base["time"][:2])*60 + int(base["time"][3:]) - _OFFSETS[zone]
    day_shift, clock = divmod(minutes, 1440)
    base.update(utc_time=f"{clock//60:02}:{clock%60:02}", utc_day_shift=day_shift)
    if base["date"] and not base["date"].startswith("--"):
        local = datetime.fromisoformat(base["date"]+"T"+base["time"])
        utc = local - timedelta(minutes=_OFFSETS[zone])
        base["utc"] = utc.isoformat(timespec="minutes")+"Z"
    return base


def milestone(raw, role, options):
    text = key(raw)
    tentative = text.startswith("tentative ") or text.endswith((" (tentative)", " tentative"))
    if tentative:
        text = text.removeprefix("tentative ").removesuffix(" (tentative)").removesuffix(" tentative")
    try:
        result = _read(text, role, options)
    except (ValueError, KeyError, OverflowError):
        result = dict(state="unknown", date=None, time=None, precision=None, utc=None,
                      utc_time=None, warnings=["unrecognized_milestone"])
    result["tentative"] = tentative
    if tentative:
        result["warnings"].append("tentative")
    return result
