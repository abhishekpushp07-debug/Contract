"""Compare a manual register and a collector snapshot within each declared window."""

from bisect import bisect_right
from datetime import date, timedelta, timezone
from itertools import pairwise
from operator import itemgetter
import re

from policy.model import fields, instant, require, rows, text


IST = timezone(timedelta(hours=5, minutes=30))


def _date(value):
    day = date.fromisoformat(text(value, "date"))
    require(day.isoformat() == value, "Use YYYY-MM-DD for window dates")
    return day


def _identifier(value, name):
    require(text(value, name).isprintable(), f"Expected a printable {name}")
    return value


def _ids(values):
    return {_identifier(item, "ID") for item in rows(values, "IDs")}


def _reference(record):
    if record is None:
        return None, "missing", None
    fields(record, "origin citation invitations", "zero_confirmed")
    require(record["origin"] == "manual", "Use an independent manual reference")
    citation = _identifier(record["citation"], "reference citation")
    zero = record.get("zero_confirmed", False)
    require(type(zero) is bool, "zero_confirmed must be a boolean")

    lots = {}
    for invitation in rows(record["invitations"], "reference invitations"):
        fields(invitation, "id", "lots")
        key = _identifier(invitation["id"], "invitation ID")
        lots.setdefault(key, set()).update(_ids(invitation.get("lots", [])))
    if not lots:
        if zero:
            return citation, "confirmed_zero", []
        return citation, "unconfirmed", None
    require(not zero, "Cannot confirm zero with observed invitations")
    invitations = [dict(id=key, lots=sorted(lots[key])) for key in sorted(lots)]
    return citation, "observed", invitations


def _collector(record):
    if record is None:
        return None, None
    fields(record, "citation invitations")
    return _identifier(record["citation"], "collector citation"), sorted(_ids(record["invitations"]))


def _window(row):
    fields(row, "source stratum label start end reference collector")
    source = _identifier(row["source"], "source")
    stratum = _identifier(row["stratum"], "stratum")
    label = row["label"]
    require(isinstance(label, str) and label.strip() and label.isprintable(), "Expected a window label")
    require(_date(row["start"]) <= _date(row["end"]), "Window ends before it starts")

    citation, status, invitations = _reference(row["reference"])
    snapshot, collected = _collector(row["collector"])
    matched = missing = collector_only = None
    if invitations is not None and collected is not None:
        observed = {item["id"] for item in invitations}
        found = set(collected)
        matched = sorted(observed & found)
        missing = sorted(observed - found)
        collector_only = sorted(found - observed)
    return dict(source=source, stratum=stratum, label=label, start=row["start"], end=row["end"],
                reference_citation=citation, reference_status=status, invitations=invitations,
                reference_count=len(invitations) if invitations is not None else None,
                collector_citation=snapshot, collector_ids=collected,
                matched=matched, missing=missing, collector_only=collector_only)


def _local_time(value):
    # Reject unknown offsets and values fromisoformat would normalize or truncate.
    require(re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?(?:Z|[+-]\d\d:[0-5]\d)",
                         text(value, "timestamp"), re.ASCII) and not value.endswith("-00:00"),
            "Use a timestamp with seconds and a known UTC offset")
    try:
        return instant(value).astimezone(IST)
    except OverflowError as exc:
        raise ValueError("Timestamp outside the supported calendar") from exc


def _partition(snapshot, bounds, *, manual):
    """Assign one side independently. Keep each timestamp even when IDs repeat."""
    if snapshot is None:
        return [(None, None)] * len(bounds)
    fields(snapshot, "origin citation invitations" if manual else "citation invitations",
           "zero_confirmed" if manual else "")
    parts = [(dict(snapshot, invitations=[]), []) for _ in bounds]
    for item in rows(snapshot["invitations"], "invitations"):
        fields(item, "id published_at", "lots" if manual else "")
        day = _local_time(item["published_at"]).date()
        pos = bisect_right(bounds, day, key=itemgetter(0)) - 1
        require(pos >= 0 and day <= bounds[pos][1], "Publication outside the declared windows")
        _, _, index = bounds[pos]
        record, publications = parts[index]
        key = item["id"]
        record["invitations"].append(dict(id=key, lots=item.get("lots", [])) if manual else key)
        publications.append(dict(id=key, published_at=item["published_at"]))
    return parts


def _batch(batch):
    fields(batch, "source stratum windows reference collector")
    periods = rows(batch["windows"], "windows")
    require(periods, "Supply at least one window per batch")
    bounds = []
    for index, period in enumerate(periods):
        fields(period, "label start end")
        bounds.append((_date(period["start"]), _date(period["end"]), index))
    bounds.sort()  # Search by local start date, emit in declaration order.
    references = _partition(batch["reference"], bounds, manual=True)
    collectors = _partition(batch["collector"], bounds, manual=False)
    for period, (reference, official), (collector, captured) in zip(periods, references, collectors, strict=True):
        result = _window(dict(period, source=batch["source"], stratum=batch["stratum"],
                              reference=reference, collector=collector))
        yield dict(result, reference_publications=official, collector_publications=captured)


def _life_snapshot(snapshot, start, end, *, manual):
    """Separate a population of invitations from its status and event evidence."""
    if snapshot is None:
        return None, None, None
    fields(snapshot, "origin citation invitations events" if manual else "citation invitations events",
           "zero_confirmed" if manual else "")
    invitations, statuses, closures = [], {}, {}
    for item in rows(snapshot["invitations"], "invitations"):
        fields(item, "id status", "closed_at lots" if manual else "closed_at")
        key = _identifier(item["id"], "invitation ID")
        state = item["status"]
        require(state in ("open", "closed", "unknown"), "Expected an explicit status")
        if "closed_at" in item:
            require(state == "closed" and _local_time(item["closed_at"]).date() <= end,
                    "Closure must be evidenced by the end of the sample")
            closures[key] = item["closed_at"]
        status = state, item.get("closed_at")
        require(statuses.setdefault(key, status) == status, "Conflicting invitation status")
        invitations.append(dict(id=key, lots=item.get("lots", [])) if manual else key)

    population = dict(snapshot, invitations=invitations)
    del population["events"]
    if manual and not invitations and not population.get("zero_confirmed"):
        require(snapshot["events"] in (None, []), "Cannot attach events without invitations")
        return population, None, None

    side = {name: sorted(k for k, (state, _) in statuses.items() if state == name)
            for name in ("open", "closed", "unknown")}
    side.update(closed_at=closures, observations=None, updates=None, cancellations=None, outcomes=None)
    if snapshot["events"] is None:
        return population, side, None

    observations = rows(snapshot["events"], "events")
    events = _index_events(observations, statuses, start, end)
    side.update(observations=[dict(event) for event in observations], updates=[], cancellations=[], outcomes=[])
    for identity in sorted(events):
        event = events[identity]
        side[_EVENT_GROUPS[event["kind"]]].append(dict(event))
    return population, side, events


_EVENT_GROUPS = {"boq_revision": "updates", "cancellation": "cancellations", "award": "outcomes"}


def _index_events(observations, statuses, start, end):
    """Reject conflicting versions within a side. Require all details to match across sides."""
    events, versions = {}, {}
    for event in observations:
        fields(event, "invitation id kind published_at raw")
        key = _identifier(event["invitation"], "parent invitation ID")
        version = _identifier(event["id"], "event ID")
        kind = _identifier(event["kind"], "event kind")
        require(key in statuses and kind in _EVENT_GROUPS, "Unknown invitation or event kind")
        state, closed_at = statuses[key]
        stamp = _local_time(event["published_at"])
        require(start <= stamp.date() <= end, "Event outside the declared window")
        raw = event["raw"]
        require(isinstance(raw, str) and raw.strip() and raw.isprintable(), "Expected event evidence")
        if kind in ("cancellation", "award"):
            require(state == "closed", "Terminal event requires a closed invitation")
        if kind == "award":
            require(closed_at and stamp > _local_time(closed_at), "Award must follow closure")
        identity = key, version, kind, stamp, raw
        require(versions.setdefault((key, version), identity) == identity, "Conflicting event ID")
        events.setdefault(identity, dict(event))
    return events


def _lifecycle(row):
    fields(row, "source stratum label start end reference collector")
    start, end = _date(row["start"]), _date(row["end"])
    register, reference, official = _life_snapshot(row["reference"], start, end, manual=True)
    export, collector, observed = _life_snapshot(row["collector"], start, end, manual=False)
    window = _window(dict(row, reference=register, collector=export))
    open_ids = dict(matched=None, missing=None, collector_only=None, unresolved=None)
    if reference is not None and collector is not None:
        left, right = set(reference["open"]), set(collector["open"])
        unknown = set(reference["unknown"]) | set(collector["unknown"])
        open_ids = dict(matched=sorted(left & right), missing=sorted(left - right - unknown),
                        collector_only=sorted(right - left - unknown), unresolved=sorted((left | right) & unknown))
    events = dict(matched=None, missing=None, collector_only=None)
    if official is not None and observed is not None:
        events = dict(matched=[official[k] for k in sorted(official.keys() & observed.keys())],
                      missing=[official[k] for k in sorted(official.keys() - observed.keys())],
                      collector_only=[observed[k] for k in sorted(observed.keys() - official.keys())])
    return dict(window, lifecycle=dict(reference=reference, collector=collector, open=open_ids, events=events))


def baseline(panel):
    """Keep every named window. Missing evidence leaves comparisons indeterminate."""
    if isinstance(panel, dict) and ("batches" in panel or "lifecycles" in panel):
        if "lifecycles" in panel:
            fields(panel, "lifecycles")
            windows = [_lifecycle(w) for w in rows(panel["lifecycles"], "lifecycles")]
        else:
            fields(panel, "batches")
            windows = [w for batch in rows(panel["batches"], "batches") for w in _batch(batch)]
        periods = sorted((w["source"], w["start"], w["end"]) for w in windows)
        for (source, _, end), (other, start, _) in pairwise(periods):
            require(source != other or end < start, "Overlapping windows for one source")
    else:
        fields(panel, "windows")
        windows = [_window(row) for row in rows(panel["windows"], "windows")]
        keys = {(w["source"], w["start"], w["end"]) for w in windows}
        require(len(keys) == len(windows), "Duplicate window for this source and period")
    require(windows, "Supply at least one window")
    citations = {w["reference_citation"] for w in windows if w["reference_citation"]}
    require(all(w["collector_citation"] not in citations for w in windows),
            "A collector snapshot cannot serve as the independent reference")
    return dict(unit="invitation", coverage="unknown", windows=windows)
