"""Recognize explicit railway station phrases with positions in the printed description."""
import re

_CODE = r"[A-Z][A-Z0-9]{0,7}"
_STATION = re.compile(rf"\b(?i:station) +({_CODE})(?![\w/-])")
_JOIN = r"(?: *, *(?:(?i:and) +)?| +(?i:and) +| *& *)"
_GROUP = re.compile(rf"(?<![\w/-])({_CODE}){_JOIN}({_CODE})(?:{_JOIN}({_CODE}))? +(?i:stations)\b")
_MARKER = re.compile(r"\bstations?\b", re.I)
_OTHER_STATIONS = {"bus", "power", "police", "fire", "pumping", "pump", "radio",
                   "filling", "gas", "generating", "charging"}
_PROSE = {"AT", "BY", "FOR", "FROM", "IN", "IS", "AND", "TO", "OR", "ON", "OF", "WITH",
          "ROAD", "WORKS", "BUILDING", "NAME", "MASTER", "CODE", "AREA", "YARD", "ROOF"}
_AMBIGUOUS = _PROSE | {word.upper() for word in _OTHER_STATIONS} | {
    "PSU", "IREPS", "HQ", "AAI", "NIT", "SBD", "UNIT", "ZONE", "DIVISION", "BID",
    "NEW", "OLD", "RAIL", "RAILWAY", "MAJOR", "MINOR", "URBAN", "RURAL", "CITY",
}


def within_limit(description):
    # Count each marker at least once, then charge the extra codes within plural phrases.
    markers = len(_MARKER.findall(description))
    return markers <= 32 and markers + sum(
        2 if match[3] else 1 for match in _GROUP.finditer(description)) <= 32


def _partial_group(prefix):
    """Don't accept just the last two or three codes in a longer or malformed list."""
    before = prefix.rstrip()
    return (before.endswith((",", "&", "/", "-"))
            or before.rpartition(" ")[-1].casefold() in {"and", "or"})


def stations(field, warn):
    description = field["raw"]
    mentions, sections = [], []
    remaining = len(_MARKER.findall(description))
    previous = None
    for match in _STATION.finditer(description):
        code = match[1]
        prefix = description[:match.start()].rstrip()
        if (code in _PROSE or prefix.endswith("-")
                or prefix.rpartition(" ")[-1].casefold() in _OTHER_STATIONS):
            continue
        remaining -= 1
        mentions.append((match.start(), match.end(), code))
        if (previous and re.search(r"\bfrom +$", description[:previous.start()], re.I)
                and description[previous.end():match.start()].strip().casefold() == "to"):
            if previous[1] == code:
                warn("identical_endpoints", "Work Description")
            else:
                sections.append(dict(endpoints=[previous[1], code], evidence=dict(
                    cell=field["cell"], start=previous.start(), end=match.end(),
                    text=description[previous.start():match.end()])))
        previous = match

    for group in _GROUP.finditer(description):
        if (_partial_group(description[:group.start()])
                or any(code in _AMBIGUOUS for code in group.groups())):
            continue
        remaining -= 1
        for index, code in enumerate(group.groups(), 1):
            if code:
                mentions.append((*group.span(index), code))

    if remaining:
        warn("station_unresolved", "Work Description")
    sites = {}
    for start, end, code in sorted(mentions):
        if code not in sites:
            sites[code] = dict(kind="station", code=code, evidence=dict(
                cell=field["cell"], start=start, end=end, text=description[start:end]))
    return list(sites.values()), sections
