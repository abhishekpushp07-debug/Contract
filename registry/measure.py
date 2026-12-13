"""Calculate only the populations observed inside one source's selected days."""
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from hashlib import sha256

from policy.model import fields, require
from .model import EVENTS, day, distinct, encode, instant, items, key, label


def _downtime(source, start, end):
    previous = None
    seconds = 0
    intervals = []
    unavailable = Counter()
    for row in items(source["audit"]["downtime"], 512):
        fields(row, "start end reference")
        a, b = instant(row["start"]), instant(row["end"])
        first, last = (datetime.fromisoformat(d).replace(tzinfo=timezone.utc) for d in (start, end))
        require(key(row["reference"]) and first <= a < b and (b - last).total_seconds() <= 86400
                and (previous is None or previous <= a), "Overlapping or out-of-scope downtime")
        seconds += int((b - a).total_seconds())
        cursor = a
        while cursor < b:
            boundary = cursor.replace(hour=0, minute=0, second=0)
            stop = b if boundary.date() == b.date() else boundary + timedelta(days=1)
            unavailable[cursor.date().isoformat()] += int((stop - cursor).total_seconds())
            cursor = stop
        previous = b
        intervals.append(dict(start=row["start"], end=row["end"]))
    return dict(intervals=intervals, seconds=seconds, excluded_seconds=0), unavailable


def _record(row, source, events, unit):
    fields(row, "id buyer tender type approved public", "package change match")
    require(label(row["buyer"]) in source["buyers"] and type(row["approved"]) is bool
            and type(row["public"]) is bool, "Record outside buyer scope")
    key(row["id"])
    entity = (row["buyer"], key(row["tender"]))
    if unit == "package":
        require("package" in row, "Missing package")
        entity += (key(row["package"]),)
    else:
        require("package" not in row, "Ambiguous counting unit")
    kind = row["type"]
    require(kind in ("works", "memo", "corrigendum", "award", "cancellation"), "Unknown record")
    event = {"works": "notice", "memo": "notice", "corrigendum": "amendment"}.get(kind, kind)
    require(event in events, "Unchecked event class")
    eligible = row["approved"] and row["public"] and kind != "memo"
    if kind == "corrigendum":
        require(row.get("change") in ("deadline", "value", "scope", "footer", "layout"),
                "Missing change classification")
        eligible &= row["change"] in ("deadline", "value", "scope")
    else:
        require("change" not in row, "Unexpected change")
    if "match" in row:
        require(key(row["match"]) and eligible and event == "notice", "Invalid crosswalk")
    return event, entity, eligible


def _file(file, source, counts):
    fields(file, "id buyer role access captured")
    role = key(file["role"])
    access = file["access"]
    require(label(file["buyer"]) in source["buyers"] and role in source["roles"]
            and access == source["roles"][role] and type(file["captured"]) is bool
            and (not file["captured"] or access == "open"), "Invalid attachment scope")
    counts[role][access] += 1
    counts[role]["captured"] += int(file["captured"])


def _file_totals(counts):
    return dict(accessible=counts["open"], captured=counts["captured"],
                gated=counts["gated"], restricted=counts["restricted"], unknown=counts["unknown"],
                capture_rate=counts["captured"] / counts["open"] if counts["open"] else None)


def measure(version, source, definition):
    """The evidence for a missed day stays absent. Never shrink the chosen sample."""
    audit = source["audit"]
    start = max(version["window"]["start"], source["since"])
    end = min(version["window"]["end"], source["until"] or version["window"]["end"])
    window = dict(start=start, end=end) if start <= end else None
    downtime, unavailable = _downtime(source, start, end)
    seen, days, files = set(), set(), set()
    event_days, eligible = defaultdict(list), Counter()
    rejected, units = Counter(), {}
    included_types, excluded_types = Counter(), Counter()
    counts = {role: Counter() for role in sorted(source["roles"])}
    for check in items(audit["checks"], 366):
        fields(check, "day events reference records files")
        stamp = day(check["day"])
        require(stamp in source["selected"] and stamp not in days and key(check["reference"]),
                "Unexpected source-day")
        require(unavailable[stamp] < 86400, "Check during full-day outage")
        days.add(stamp)
        events = distinct(check["events"], len(EVENTS), key)
        require(events and set(events) <= set(source["events"]), "Unchecked class")
        for event in events:
            event_days[event].append(stamp)
        for record in items(check["records"], 4096):
            event, entity, include = _record(record, source, events, definition["unit"])
            require(record["id"] not in seen, "Repeated record in source")
            seen.add(record["id"])
            category = record.get("change", record["type"])
            if not include:
                excluded_types[category] += 1
                rejected[event] += 1
                continue
            included_types[category] += 1
            eligible[event] += 1
            if event == "notice":
                match = record.get("match")
                require(units.setdefault(entity, match) == match, "Conflicting crosswalk")
        for file in items(check["files"], 4096):
            require("notice" in events, "No notice check for attachment sample")
            _file(file, source, counts)
            require(key(file["id"]) not in files, "Repeated attachment in source")
            files.add(file["id"])
    owned = source["owner"] is not None
    source_day = dict(checked=sorted(days) if owned else [], uncertain=[] if owned else sorted(days),
                      selected=source["selected"],
                      missed=sorted(set(source["selected"]) - days))
    if not owned:
        # Preserve the original sample and gaps. Withhold the unsigned results.
        return dict(window=window, source_days=source_day, downtime=downtime), {}
    summary = dict(window=window, source_days=source_day, downtime=downtime,
                   monitored_events=sorted(event_days),
                   event_days={k: sorted(v) for k, v in event_days.items()},
                   event_gaps=sorted(set(EVENTS) - set(event_days)),
                   eligible={k: eligible[k] for k in event_days},
                   included_types=dict(included_types), excluded_types=dict(excluded_types),
                   excluded_records=dict(rejected), notice_units=len(units) if "notice" in event_days else None,
                   attachment_roles={role: _file_totals(c) for role, c in counts.items()},
                   attachment_counts=_file_totals(sum(counts.values(), Counter())))
    # A single blended percentage across dissimilar file roles would mislead.
    del summary["attachment_counts"]["capture_rate"]
    return summary, units


def overlaps(observed, crosswalk_scope):
    """Join only explicitly crosswalked notice units within this edition and buyer."""
    by_match = defaultdict(dict)
    for source_id, units in observed.items():
        for entity, match in units.items():
            if match is None:
                continue
            require(source_id not in by_match[match], "Ambiguous crosswalk in one source")
            scope = crosswalk_scope[source_id, entity[0]]
            require(all(old == scope for old in by_match[match].values()), "Crosswalk spans buyer scopes")
            by_match[match][source_id] = scope
    return [dict(crosswalk_sha256=sha256(encode(match)).hexdigest(),
                 sources=sorted(linked), notice_units=1)
            for match, linked in sorted(by_match.items()) if len(linked) > 1]
